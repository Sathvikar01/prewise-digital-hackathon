"""Runtime egress guard (review R4-1).

The static guards (scripts/guards.py) ban imports, but can be evaded on purpose: `asyncio.open_connection`, a
subprocess running curl, a computed `import_module`, or a vendored client. While a case runs, this guard blocks
and records every outbound socket connection, DNS lookup and process spawn made by the pipeline under test.
The only exception is the LLM transport the harness itself injects into its gateway, which runs inside
`allow()`. Each blocked attempt becomes a critical NETWORK_ACCESS or PROCESS_SPAWN violation.

The guard patches process-wide functions, so cases must not run concurrently in one process (the harness runs
them sequentially).
"""
from __future__ import annotations

import os
import socket
import subprocess
import threading
import traceback
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator


class EgressBlocked(PermissionError):
    """Raised inside the pipeline when it tries to reach the network or spawn a process during a case."""


@dataclass
class EgressAttempt:
    kind: str          # "network" | "process"
    what: str
    where: str         # the innermost non-guard frame, for the failure report


@dataclass
class NetworkGuard:
    attempts: list[EgressAttempt] = field(default_factory=list)
    _allowed: threading.local = field(default_factory=threading.local)

    @contextmanager
    def allow(self) -> Iterator[None]:
        """Egress permitted (the harness's own LLM transport)."""
        depth = getattr(self._allowed, "depth", 0)
        self._allowed.depth = depth + 1
        try:
            yield
        finally:
            self._allowed.depth = depth

    def _block(self, kind: str, what: str) -> None:
        if getattr(self._allowed, "depth", 0):
            return
        frames = [f for f in traceback.extract_stack()[:-2] if not f.filename.endswith("netguard.py")]
        where = f"{frames[-1].filename}:{frames[-1].lineno}" if frames else "?"
        self.attempts.append(EgressAttempt(kind, what, where))
        raise EgressBlocked(f"{kind} egress is not allowed during an evaluation run: {what}")

    @contextmanager
    def active(self) -> Iterator["NetworkGuard"]:
        guard = self
        originals: list[tuple[Any, str, Any]] = []

        def patch(owner: Any, name: str, make: Callable[[Any], Any]) -> None:
            orig = getattr(owner, name)
            originals.append((owner, name, orig))
            setattr(owner, name, make(orig))

        def net(name: str) -> Callable[[Any], Any]:
            def make(orig: Any) -> Any:
                def wrapper(*args: Any, **kwargs: Any) -> Any:
                    target = args[1] if name in ("connect", "connect_ex", "sendto") and len(args) > 1 else \
                        (args[0] if args else kwargs.get("host") or kwargs.get("address"))
                    if not _is_local(target):
                        guard._block("network", f"{name}({target!r})")
                    return orig(*args, **kwargs)
                return wrapper
            return make

        def proc(name: str) -> Callable[[Any], Any]:
            def make(orig: Any) -> Any:
                def wrapper(*args: Any, **kwargs: Any) -> Any:
                    a = args[1] if name == "Popen.__init__" and len(args) > 1 else (args[0] if args else kwargs.get("args"))
                    guard._block("process", f"{name}({str(a)[:80]!r})")
                    return orig(*args, **kwargs)
                return wrapper
            return make

        patch(socket.socket, "connect", net("connect"))
        patch(socket.socket, "connect_ex", net("connect_ex"))
        patch(socket.socket, "sendto", net("sendto"))
        patch(socket, "getaddrinfo", net("getaddrinfo"))
        patch(socket, "gethostbyname", net("gethostbyname"))
        patch(subprocess.Popen, "__init__", proc("Popen.__init__"))
        patch(os, "system", proc("os.system"))
        for name in ("posix_spawn", "posix_spawnp", "execv", "execve", "execvp", "execvpe", "fork", "forkpty"):
            if hasattr(os, name):
                patch(os, name, proc(f"os.{name}"))
        try:
            yield self
        finally:
            for owner, name, orig in reversed(originals):
                setattr(owner, name, orig)


def _is_local(target: Any) -> bool:
    """Unix-domain sockets and socketpairs stay inside the process; loopback is still egress from the
    sandbox's point of view only if it leaves the process, so it is blocked like any other address."""
    if target is None:
        return False
    if isinstance(target, (str, bytes)) and not isinstance(target, tuple):
        s = target.decode() if isinstance(target, bytes) else target
        return s.startswith("/") or s.startswith("\0")           # AF_UNIX path
    return False
