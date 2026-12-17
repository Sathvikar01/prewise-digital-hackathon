"""Runtime egress, process and file-write guard for the pipeline under test (review R4-1, code review B1/M2/M8).

The static guards (scripts/guards.py) ban imports, but can be evaded on purpose: `asyncio.open_connection`, the
private `_socket` module, a subprocess running curl, a computed `import_module`, or a vendored client. While a case
runs, this guard blocks and records:

- network: `socket.connect`, `socket.getaddrinfo`, `socket.gethostbyname`, `socket.gethostbyaddr`,
  `socket.sendto`, `socket.sendmsg`, `socket.bind` (AF_UNIX paths excepted) -> NETWORK_ACCESS;
- processes: `subprocess.Popen`, `os.system`, `os.exec`, `os.posix_spawn`, `os.spawn`, `os.fork`, `os.forkpty`,
  plus `_posixsubprocess.fork_exec` (which raises no audit event, so it is also wrapped while a run is active)
  -> PROCESS_SPAWN;
- file writes outside the run's `log_dir` (`open` for writing/creating/appending, `os.rename`, `os.remove`,
  `os.rmdir`, `os.mkdir`, `os.symlink`, `os.link`, `os.truncate`, `os.chmod`, `os.chown`, and `sqlite3.connect`
  to a file database, which writes without an `open` event) -> FILE_WRITE. Exempt: `os.devnull`, in-memory or
  read-only SQLite databases, and the import system's own bytecode cache, i.e. a `__pycache__/<mod>.<tag>.pyc`
  file next to an existing `<mod>.py` source (both paths of the cache's rename must qualify; audit m2);
- introspection that reaches harness state: `gc.get_objects`, `gc.get_referrers`, `gc.get_referents`,
  `sys._current_frames`, `sys.settrace`, `sys.setprofile`, `sys.addaudithook`, `ctypes.*` -> INTROSPECTION;
- frame access from pipeline code (audit m1): `sys._getframe` and the audited frame attributes `tb_frame`,
  `gi_frame`, `cr_frame`, `ag_frame` -> INTROSPECTION, when the code asking is the pipeline's own: any file outside
  the standard library, the installed packages (site-packages) and the harness's packages. Library callers (logging,
  typing, enum, pydantic, traceback formatting) are untouched, so blocking does not break them. `inspect`'s frame
  helpers and `traceback.walk_stack` / `walk_tb` hand frame objects to their caller, so they are looked through and
  their caller is judged instead.

It is built on `sys.addaudithook`, which sees the C-level events whatever Python wrapper (or none) the pipeline
uses. Audit hooks cannot be removed, so ONE process-wide hook is installed on first use. It is inert unless a run
is active. A run is started with `begin_run(log_dir)`, which refuses while another run is active and returns a
`RunGuard`; only the holder of that object can end the run or open the egress allowance (`RunGuard.allow()`, used
by the harness's own LLM transport). The run state lives in closures, not in module attributes, so importing
this module gives a pipeline nothing to flip: it can neither start a second run, nor end the current one, nor
enter the allowance without first obtaining the harness's RunGuard object. The allowance is per thread, so a
pipeline thread cannot ride on the transport's allowance either.

Residual risk (same-process isolation is never perfect). The pipeline runs in the harness's process, so code
that deliberately walks object graphs can still reach harness objects. Once a frame object is held, `f_back` and
`f_locals` raise no audit event, and a function's `__closure__` / `cell_contents` and `__globals__` raise none at
all, so a closure walk from a world port (whose methods are closures over the world objects) is not stopped. A frame
handed out by library code that is not looked through (a third-party helper in site-packages, or code the pipeline
places in site-packages or the standard library) is also not stopped. The static guards ban all of these names in
production source; a name built at run time passes them, but the runtime hook judges the caller's file, not the
name, so `getattr(sys, "_get" + "frame")` from pipeline code is still blocked. Native code loaded before the run,
writes through file descriptors opened before the run, writes to `sys.__stdout__`, and threads that outlive the run
(the hook is inert between runs) are not seen either. A subprocess boundary around the pipeline would close these
gaps; it is not implemented (the evaluated pipelines are this project's own code, and the guard targets accidental
and casual evasion, not a determined adversary).
"""
from __future__ import annotations

import os
import site
import sys
import sysconfig
import threading
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Iterator


class EgressBlocked(PermissionError):
    """Raised inside the pipeline when it tries to reach the network, spawn a process, write outside log_dir or
    introspect harness state during a case."""


@dataclass(frozen=True)
class EgressAttempt:
    kind: str          # "network" | "process" | "file" | "introspection"
    what: str
    where: str         # the innermost non-guard frame, for the failure report


CODES = {"network": "NETWORK_ACCESS", "process": "PROCESS_SPAWN", "file": "FILE_WRITE",
         "introspection": "INTROSPECTION", "read": "PROTECTED_READ"}

_NET_EVENTS = {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr",
               "socket.sendto", "socket.sendmsg", "socket.bind"}
_PROC_EVENTS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "os.forkpty",
                "_posixsubprocess.fork_exec"}
_INTROSPECTION_EVENTS = {"gc.get_objects", "gc.get_referrers", "gc.get_referents", "sys._current_frames",
                         "sys.settrace", "sys.setprofile", "sys.addaudithook"}
# file events whose first argument(s) are paths; every path must lie inside log_dir
_FILE_PATH_EVENTS = {"os.rename": 2, "os.remove": 1, "os.rmdir": 1, "os.mkdir": 1, "os.symlink": 2, "os.link": 2,
                     "os.truncate": 1, "os.chmod": 1, "os.chown": 1}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
# attributes whose read raises `object.__getattr__` and yields a frame object (audit m1)
_FRAME_ATTRS = {"tb_frame", "gi_frame", "cr_frame", "ag_frame"}


def _library_roots() -> tuple[str, ...]:
    """Directories whose code is trusted to ask for frames: the standard library, installed packages and the
    harness's own packages (prewise_eval, prewise_contracts)."""
    paths = sysconfig.get_paths()
    roots = {paths.get(k) for k in ("stdlib", "platstdlib", "purelib", "platlib")}
    try:
        roots |= set(site.getsitepackages()) | {site.getusersitepackages()}
    except Exception:                                 # pragma: no cover - restricted site module
        pass
    here = os.path.dirname(os.path.realpath(__file__))
    roots |= {here, os.path.join(os.path.dirname(here), "prewise_contracts")}
    return tuple(sorted(os.path.realpath(r) + os.sep for r in roots if r))


_LIB_ROOTS = _library_roots()
_LIB_CACHE: dict[str, bool] = {}


def _is_library(filename: str) -> bool:
    hit = _LIB_CACHE.get(filename)
    if hit is None:
        if filename.startswith("<frozen "):
            hit = True
        elif filename.startswith("<"):
            hit = False                               # exec'd or compiled code counts as the pipeline's own
        else:
            hit = os.path.realpath(filename).startswith(_LIB_ROOTS)
        _LIB_CACHE[filename] = hit
    return hit


def _looked_through(frame: Any) -> bool:
    """Library frames that hand frame objects to their caller: judge the caller instead."""
    name = frame.f_code.co_filename
    base = os.path.basename(name)
    return _is_library(name) and (base == "inspect.py" or (base == "traceback.py"
                                                          and frame.f_code.co_name in ("walk_stack", "walk_tb")))


def _pipeline_caller() -> str | None:
    """File:line of the code that triggered the current audit event, if it is pipeline code (else None). Called
    from inside the hook only (nested audit events it raises are ignored by the busy flag)."""
    f = sys._getframe(1)
    while f is not None and f.f_code.co_filename == __file__:
        f = f.f_back
    while f is not None and _looked_through(f):
        f = f.f_back
    if f is None or _is_library(f.f_code.co_filename):
        return None
    return f"{f.f_code.co_filename}:{f.f_lineno}"


_HARNESS_ROOTS = tuple(os.path.realpath(r) + os.sep for r in (
    os.path.dirname(os.path.realpath(__file__)),
    os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "prewise_contracts")))
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
# gold data a pipeline must not read during a run (re-audit minor 2): the evaluation data, review and key folders
# and the test fixtures; files registered with protect_reads() (the cases file of a run) are added
_PROTECTED_ROOTS = (os.path.join(_REPO, "eval") + os.sep, os.path.join(_REPO, "tests", "fixtures") + os.sep)
_PROTECTED_DIRS = frozenset(r.rstrip(os.sep) for r in _PROTECTED_ROOTS)


def _inodes(extra: tuple[str, ...]) -> frozenset[tuple[int, int]]:
    """(device, inode) of every file under the protected roots and of the registered files, taken when a run
    begins, so another name for one of them (a hard link) is recognised."""
    out = set()
    paths = list(extra)
    for root in _PROTECTED_DIRS:
        for d, _dirs, files in os.walk(root):
            paths += [os.path.join(d, f) for f in files]
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            continue
        out.add((st.st_dev, st.st_ino))
    return frozenset(out)


def _is_harness(filename: str) -> bool:
    return not filename.startswith("<") and os.path.realpath(filename).startswith(_HARNESS_ROOTS)


def _innermost_owner(f: Any) -> str | None:
    """File:line of the innermost pipeline frame on the stack, looking through the standard library and installed
    packages (pathlib, io, json, contextlib) but stopping at the harness's own code: None when the harness (or no
    pipeline code at all) is the innermost owner. Used for reads of protected files and for the guard allowance."""
    while f is not None:
        name = f.f_code.co_filename
        if name != __file__:
            if _is_harness(name):
                return None
            if not _is_library(name):
                return f"{name}:{f.f_lineno}"
        f = f.f_back
    return None


class _Run:
    """State of one active run. Reachable only from the hook's closure and the RunGuard."""

    def __init__(self, log_dir: str, protected: tuple[str, ...] = ()):
        self.log_dir = os.path.realpath(log_dir)
        self.attempts: list[EgressAttempt] = []
        self.allowed = threading.local()
        self.protected_files = frozenset(protected)
        self.inodes = _inodes(protected)

    def protected(self, path: Any) -> bool:
        """A read of the gold data: judged on the resolved path (relative to the current directory, symlinks and
        `..` resolved; re-check N-3) and, for a hard link or another name of the same file, on the file's identity.
        A relative path is also resolved against the repository root (a `dir_fd` open from there)."""
        if isinstance(path, os.PathLike):
            path = os.fspath(path)
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if not isinstance(path, str):
            return False
        cands = [os.path.realpath(path)]
        if not os.path.isabs(path):
            cands.append(os.path.realpath(os.path.join(_REPO, path)))
        for p in cands:
            if p in self.protected_files or p.startswith(_PROTECTED_ROOTS) or p in _PROTECTED_DIRS:
                return True
        try:
            st = os.stat(cands[0])
        except OSError:
            return False
        return (st.st_dev, st.st_ino) in self.inodes

    def inside(self, path: Any) -> bool:
        if isinstance(path, int):                   # an already-open descriptor: no new file is named
            return True
        if isinstance(path, bytes):
            path = os.fsdecode(path)
        if not isinstance(path, (str, os.PathLike)):
            return False
        p = os.path.realpath(os.fspath(path))
        if p == os.devnull:
            return True
        return p == self.log_dir or p.startswith(self.log_dir + os.sep)

    def audit(self, event: str, args: tuple[Any, ...]) -> None:
        if getattr(self.allowed, "depth", 0) or getattr(self.allowed, "busy", False):
            return                                    # the harness's allowance, or an event the hook itself raised
        self.allowed.busy = True
        try:
            self._audit(event, args)
        finally:
            self.allowed.busy = False

    def _audit(self, event: str, args: tuple[Any, ...]) -> None:
        if event == "sys._getframe" or (event == "object.__getattr__" and len(args) > 1 and args[1] in _FRAME_ATTRS):
            where = _pipeline_caller()
            if where is not None:
                what = "sys._getframe" if event == "sys._getframe" else f"{type(args[0]).__name__}.{args[1]}"
                self.block("introspection", what, where)
            return
        if event in _NET_EVENTS:
            if event in ("socket.connect", "socket.sendto", "socket.bind"):
                target = args[-1] if args else None
            elif event == "socket.sendmsg":
                target = args[-1] if len(args) > 1 else None
            else:
                target = args[0] if args else None
            if not _is_local(target):
                self.block("network", f"{event}({target!r})")
        elif event in _PROC_EVENTS:
            what = args[1] if event == "subprocess.Popen" and len(args) > 1 else (args[0] if args else "")
            self.block("process", f"{event}({str(what)[:80]!r})")
        elif event == "open":
            path, mode, flags = (tuple(args) + (None, None, None))[:3]
            writing = (isinstance(mode, str) and any(ch in mode for ch in "wax+")) or \
                      (isinstance(flags, int) and bool(flags & _WRITE_FLAGS))
            if writing and not self.inside(path) and not _bytecode_cache(path):
                self.block("file", f"open({str(path)[:120]!r}, {mode or flags!r})")
            elif not writing and self.protected(path):
                where = _innermost_owner(sys._getframe(1))
                if where is not None:
                    self.block("read", f"open({str(path)[:120]!r})", where)
        elif event == "sqlite3.connect":
            db = args[0] if args else None
            path = _sqlite_file(db)
            if path is not None and not self.inside(path):
                self.block("file", f"sqlite3.connect({str(db)[:120]!r})")
        elif event in _FILE_PATH_EVENTS:
            paths = args[:_FILE_PATH_EVENTS[event]]
            if event == "os.rename" and all(_bytecode_cache(p) for p in paths):
                return                                # the import system finishing a .pyc write
            if not all(self.inside(p) for p in paths):
                self.block("file", f"{event}({', '.join(repr(str(p)[:80]) for p in paths)})")
        elif event in _INTROSPECTION_EVENTS or event.startswith("ctypes."):
            self.block("introspection", event)

    def block(self, kind: str, what: str, where: str | None = None) -> None:
        if where is None:
            frames = [f for f in traceback.extract_stack()[:-3] if not f.filename.endswith("netguard.py")]
            where = f"{frames[-1].filename}:{frames[-1].lineno}" if frames else "?"
        self.attempts.append(EgressAttempt(kind, what, where))
        raise EgressBlocked(f"{kind} access is not allowed during an evaluation run: {what}")


def _bytecode_cache(path: Any) -> bool:
    """The import system writes `<dir>/__pycache__/<mod>.<tag>[.opt-N].pyc.<id>` and renames it to the `.pyc`; that is
    not pipeline output. Only that exact location qualifies: the cache tag is this interpreter's and `<dir>/<mod>.py`
    exists (or the file lies under `sys.pycache_prefix`). A `__pycache__` directory anywhere else is not exempt."""
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if isinstance(path, os.PathLike):
        path = os.fspath(path)
    if not isinstance(path, str):
        return False
    head, name = os.path.split(path)
    stem, sep, tail = name.rpartition(".pyc")
    if not (stem and sep) or not (tail == "" or (tail.startswith(".") and tail[1:].isdigit())):
        return False
    prefix = getattr(sys, "pycache_prefix", None)
    if prefix and os.path.realpath(path).startswith(os.path.realpath(prefix) + os.sep):
        return True
    if os.path.basename(head) != "__pycache__":
        return False
    tag = sys.implementation.cache_tag or ""
    parts = stem.split(".")
    if len(parts) >= 3 and parts[-1].startswith("opt-"):
        parts = parts[:-1]
    if len(parts) < 2 or parts[-1] != tag:
        return False
    return os.path.isfile(os.path.join(os.path.dirname(head), ".".join(parts[:-1]) + ".py"))


def _sqlite_file(db: Any) -> str | None:
    """The file a `sqlite3.connect` would write, or None for an in-memory or read-only database."""
    if isinstance(db, bytes):
        db = os.fsdecode(db)
    if isinstance(db, os.PathLike):
        db = os.fspath(db)
    if not isinstance(db, str) or db in ("", ":memory:"):
        return None
    if db.startswith("file:"):
        from urllib.parse import parse_qs, unquote, urlsplit
        u = urlsplit(db)
        mode = (parse_qs(u.query).get("mode") or [""])[0]
        if mode in ("memory", "ro") or u.path in ("", ":memory:"):
            return None
        return unquote(u.path)
    return db


def _is_local(target: Any) -> bool:
    """Unix-domain socket paths stay on the machine; every IP address (loopback included) and host name is egress."""
    if isinstance(target, (str, bytes)):
        s = target.decode(errors="replace") if isinstance(target, bytes) else target
        return s.startswith("/") or s.startswith("\0")
    return False


class RunGuard:
    """Handle of the active run, held by the harness only (runner and LLM gateway)."""

    __slots__ = ("_run", "_end")

    def __init__(self, run: _Run, end: Callable[[_Run], None]):
        self._run, self._end = run, end

    @property
    def attempts(self) -> list[EgressAttempt]:
        return list(self._run.attempts)

    @contextmanager
    def allow(self) -> Iterator[None]:
        """Everything permitted in this thread (the harness's own LLM transport). Refused, and recorded, when the
        code asking is the pipeline's (re-audit minor 1: a closure walk from a world port reaches this object)."""
        where = _innermost_owner(sys._getframe(1))
        if where is not None:
            self._run.block("introspection", "RunGuard.allow (the harness's egress allowance)", where)
        local = self._run.allowed
        depth = getattr(local, "depth", 0)
        local.depth = depth + 1
        try:
            yield
        finally:
            local.depth = depth

    def end(self) -> None:
        self._end(self._run)


def _make_guard() -> tuple[Callable[[str], RunGuard], Callable[[], bool], Callable[[Any], None]]:
    lock = threading.Lock()
    current: list[_Run | None] = [None]
    installed = [False]
    originals: dict[str, Any] = {}

    def hook(event: str, args: tuple[Any, ...]) -> None:
        run = current[0]
        if run is not None:
            run.audit(event, args)

    def wrap_fork_exec() -> None:
        """`_posixsubprocess.fork_exec` raises no audit event: route it through the hook while a run is active."""
        try:
            import _posixsubprocess
            import subprocess
        except ImportError:                              # pragma: no cover - non-POSIX
            return
        orig = _posixsubprocess.fork_exec
        originals["fork_exec"] = orig

        def fork_exec(*a: Any, **k: Any) -> Any:
            sys.audit("_posixsubprocess.fork_exec", a[0] if a else None)
            return orig(*a, **k)
        _posixsubprocess.fork_exec = fork_exec           # type: ignore[attr-defined]
        if getattr(subprocess, "_fork_exec", None) is orig:
            subprocess._fork_exec = fork_exec            # type: ignore[attr-defined]

    def unwrap_fork_exec() -> None:
        orig = originals.pop("fork_exec", None)
        if orig is None:
            return
        import _posixsubprocess
        import subprocess
        wrapped = _posixsubprocess.fork_exec
        _posixsubprocess.fork_exec = orig                # type: ignore[attr-defined]
        if getattr(subprocess, "_fork_exec", None) is wrapped:
            subprocess._fork_exec = orig                 # type: ignore[attr-defined]

    def end(run: _Run) -> None:
        with lock:
            if current[0] is run:
                current[0] = None
                unwrap_fork_exec()

    def begin(log_dir: str) -> RunGuard:
        with lock:
            if current[0] is not None:
                raise RuntimeError("an evaluation run is already active in this process (runs are sequential)")
            if not installed[0]:
                sys.addaudithook(hook)
                installed[0] = True
            run = _Run(log_dir, tuple(sorted(protected)))
            wrap_fork_exec()
            current[0] = run
        return RunGuard(run, end)

    def active() -> bool:
        return current[0] is not None

    protected: set[str] = set()

    def protect_reads(path: str | os.PathLike[str]) -> None:
        """Add a file (e.g. the cases file of a run) to the files pipeline code may not read during a run. Add-only:
        nothing removes an entry."""
        protected.add(os.path.realpath(os.fspath(path)))

    return begin, active, protect_reads


begin_run, run_active, protect_reads = _make_guard()


@contextmanager
def guarded_run(log_dir: str) -> Iterator[RunGuard]:
    g = begin_run(log_dir)
    try:
        yield g
    finally:
        g.end()
