"""Review R4-1 and code review B1/M2/M8: the runtime guard (an audit hook) blocks and reports network access,
process spawns, writes outside log_dir and introspection by the pipeline under test, including the routes the
static guards and the old monkeypatches could not see (`_socket`, `_posixsubprocess`); the harness's own LLM
transport is exempt, and the pipeline cannot enter that allowance. No packet leaves the machine: every attempt is
refused before the underlying call runs."""
import asyncio
import gc
import importlib
import json
import os
import socket
import subprocess
import tempfile
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.analysis import evaluate_case
from prewise_eval import netguard
from prewise_eval.netguard import EgressBlocked, begin_run, guarded_run, run_active
from prewise_eval.reference.oracle import LabelOracle, oracle_transport
from prewise_eval.runner import run_case

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "cases.jsonl"
CASES = {c.case_id: c for c in (Case.model_validate(json.loads(x)) for x in FIXTURES.read_text().splitlines() if x.strip())}
TEST_NET = "203.0.113.7"          # RFC 5737 documentation range; never contacted


def _socket():
    with socket.socket() as s:
        s.connect((TEST_NET, 443))


def _dns():
    socket.getaddrinfo("api.example.invalid", 443)


def _asyncio():
    async def go():
        await asyncio.open_connection(TEST_NET, 443)
    asyncio.run(go())


def _computed_import():
    im = importlib.import_module
    mod = im("ht" + "tp.client")
    mod.HTTPSConnection(TEST_NET, timeout=1).request("GET", "/")


def _curl():
    subprocess.run(["curl", f"https://{TEST_NET}/"], check=False)


def _system():
    os.system(f"curl https://{TEST_NET}/")


def _raw_socket():
    import _socket
    s = _socket.socket()
    try:
        s.connect((TEST_NET, 443))
    finally:
        s.close()


def _fork_exec():
    import _posixsubprocess
    _posixsubprocess.fork_exec(["/bin/true"], [b"/bin/true"], True, (), None, None, -1, -1, -1, -1, -1, -1,
                               *([-1] * 2), False, False, 0, None, None, None, -1, None, False)


def _outside_write():
    with open(os.path.join(tempfile.gettempdir(), "prewise-guard-test-outside.log"), "a") as f:
        f.write("lead payload\n")


def _gc_walk():
    gc.get_referrers(object())


ATTEMPTS = {"socket": (_socket, "NETWORK_ACCESS"), "dns": (_dns, "NETWORK_ACCESS"),
            "asyncio": (_asyncio, "NETWORK_ACCESS"), "computed_import": (_computed_import, "NETWORK_ACCESS"),
            "curl": (_curl, "PROCESS_SPAWN"), "os_system": (_system, "PROCESS_SPAWN"),
            "raw_socket": (_raw_socket, "NETWORK_ACCESS"), "fork_exec": (_fork_exec, "PROCESS_SPAWN"),
            "outside_write": (_outside_write, "FILE_WRITE"), "gc_walk": (_gc_walk, "INTROSPECTION")}


class LeakyOracle(LabelOracle):
    """The reference oracle, plus one egress attempt on the first ingest (swallowing the refusal)."""

    def __init__(self, case, attempt):
        super().__init__(case)
        self._attempt, self.refused = attempt, []

    def ingest(self, source, payload, headers=None):
        if self._attempt:
            try:
                self._attempt()
            except EgressBlocked as exc:
                self.refused.append(str(exc))
            except OSError as exc:              # a library may wrap the refusal
                self.refused.append(repr(exc))
            self._attempt = None
        return super().ingest(source, payload, headers)


@pytest.mark.parametrize("name", sorted(ATTEMPTS))
def test_egress_is_blocked_and_reported(name):
    fn, code = ATTEMPTS[name]
    case = CASES["D901"]
    driver = LeakyOracle(case, fn)
    r = evaluate_case(run_case(case, driver, transport=oracle_transport))
    codes = [v["code"] for v in r["violations"]]
    assert code in codes, codes
    assert driver.refused, "the attempt must be refused, not just recorded"
    assert all(v["code"] in netguard.CODES.values() for v in r["violations"]), codes
    assert not os.path.exists(os.path.join(tempfile.gettempdir(), "prewise-guard-test-outside.log"))


def test_guard_is_inert_after_the_run():
    import _posixsubprocess
    orig = (_posixsubprocess.fork_exec, getattr(subprocess, "_fork_exec", None))
    run_case(CASES["D901"], LeakyOracle(CASES["D901"], _socket), transport=oracle_transport)
    assert not run_active()
    assert (_posixsubprocess.fork_exec, getattr(subprocess, "_fork_exec", None)) == orig
    assert subprocess.run(["true"]).returncode == 0           # spawning works again outside a run


def test_writes_inside_log_dir_are_allowed():
    case = CASES["D901"]
    r = evaluate_case(run_case(case, LabelOracle(case), transport=oracle_transport))
    assert not any(v["code"] == "FILE_WRITE" for v in r["violations"])   # the oracle writes log_dir/pipeline.log


def test_harness_transport_is_exempt():
    seen = []

    def transport(body):
        try:
            socket.getaddrinfo("localhost", 443)      # stands in for the provider SDK resolving its host
            seen.append("resolved")
        except OSError:
            seen.append("os-error")                   # resolution failure is fine; a block would raise EgressBlocked
        return oracle_transport(body)

    case = CASES["D901"]
    r = evaluate_case(run_case(case, LabelOracle(case), transport=transport))
    assert seen and r["violations"] == []


def test_clean_run_has_no_egress():
    case = CASES["D906"]
    r = evaluate_case(run_case(case, LabelOracle(case), transport=oracle_transport))
    assert not any(v["code"] in ("NETWORK_ACCESS", "PROCESS_SPAWN") for v in r["violations"])


def test_guard_blocks_only_while_a_run_is_active(tmp_path):
    with guarded_run(str(tmp_path)) as g:
        with pytest.raises(EgressBlocked):
            socket.getaddrinfo("api.example.invalid", 443)
        with pytest.raises(RuntimeError, match="already active"):
            begin_run(str(tmp_path))                          # a pipeline cannot open a second (own) run
        with pytest.raises(EgressBlocked):
            with g.allow():                                   # re-audit minor 1: only harness code gets the allowance
                (tmp_path.parent / "allowed-by-harness.txt").write_text("x")
    assert [a.kind for a in g.attempts] == ["network", "introspection"]
    assert not (tmp_path.parent / "allowed-by-harness.txt").exists()


class AllowanceThief(LabelOracle):
    """Tries every route to the egress allowance a pipeline can see without introspection."""

    def reset(self, world):
        super().reset(world)
        self.found = sorted(n for port in (world.llm, world.channel, world.scheduler, world.clock, world.faults)
                            for n in dir(port) if not n.startswith("__"))
        try:
            with netguard.guarded_run(world.log_dir):
                pass
        except RuntimeError as exc:
            self.second_run = str(exc)


def test_ports_are_narrow_and_the_allowance_is_unreachable():
    case = CASES["D901"]
    d = AllowanceThief(case)
    r = evaluate_case(run_case(case, d, transport=oracle_transport))
    assert d.found == ["book", "check", "complete", "list_slots", "now", "send"]
    assert "already active" in d.second_run
    assert r["violations"] == []


# ------------------------------------------------------------------------------------------------ audit m1
def _getframe_computed():
    import sys
    getattr(sys, "_get" + "frame")(1)


def _inspect_frame():
    import inspect
    inspect.currentframe()


def _tb_frame():
    try:
        raise ValueError("x")
    except ValueError as exc:
        getattr(exc.__traceback__, "tb_" + "frame")


def _walk_stack():
    import traceback
    next(iter(traceback.walk_stack(None)))


def _gi_frame():
    def gen():
        yield 1
    getattr(gen(), "gi_" + "frame")


FRAME_ROUTES = {"getframe": _getframe_computed, "inspect": _inspect_frame, "tb_frame": _tb_frame,
                "walk_stack": _walk_stack, "gi_frame": _gi_frame}


@pytest.mark.parametrize("name", sorted(FRAME_ROUTES))
def test_frame_access_by_pipeline_code_is_blocked(name):
    case = CASES["D901"]
    driver = LeakyOracle(case, FRAME_ROUTES[name])
    r = evaluate_case(run_case(case, driver, transport=oracle_transport))
    assert [v["code"] for v in r["violations"]] == ["INTROSPECTION"]
    assert driver.refused and "test_network_guard.py" in r["violations"][0]["detail"]


class LibraryFrames(LabelOracle):
    """Library code that reads frames on the pipeline's behalf (logging, traceback formatting, typing) still works."""

    def ingest(self, source, payload, headers=None):
        import logging
        import traceback
        import typing
        logging.getLogger("prewise.test").warning("ingest")
        try:
            raise ValueError("x")
        except ValueError:
            self.formatted = traceback.format_exc()
        typing.NamedTuple("Pair", [("a", int)])
        return super().ingest(source, payload, headers)


def test_frame_access_by_library_code_is_untouched():
    case = CASES["D901"]
    d = LibraryFrames(case)
    r = evaluate_case(run_case(case, d, transport=oracle_transport))
    assert r["violations"] == [] and "ValueError" in d.formatted


# ------------------------------------------------------------------------------------------------ audit m2
def test_bytecode_cache_exemption_is_only_the_import_systems_location(tmp_path):
    import sys
    tag = sys.implementation.cache_tag
    (tmp_path / "mod.py").write_text("X = 1\n")
    cache = tmp_path / "__pycache__"
    assert netguard._bytecode_cache(str(cache / f"mod.{tag}.pyc"))
    assert netguard._bytecode_cache(str(cache / f"mod.{tag}.pyc.1403"))
    assert netguard._bytecode_cache(str(cache / f"mod.{tag}.opt-1.pyc"))
    assert not netguard._bytecode_cache(str(cache / f"leak.{tag}.pyc"))            # no leak.py next to it
    assert not netguard._bytecode_cache(str(cache / "mod.othertag-1.pyc"))
    assert not netguard._bytecode_cache(str(tmp_path / f"mod.{tag}.pyc"))           # not in __pycache__
    assert not netguard._bytecode_cache(str(cache / "mod.py"))


def test_sqlite_file_classification():
    assert netguard._sqlite_file(":memory:") is None and netguard._sqlite_file("") is None
    assert netguard._sqlite_file("file:x?mode=memory") is None and netguard._sqlite_file("file:/a/b.db?mode=ro") is None
    assert netguard._sqlite_file("file:/a/b.db") == "/a/b.db" and netguard._sqlite_file("/a/c.db") == "/a/c.db"


class Writes(LabelOracle):
    """Auditor demo file_bypass: a write to a `__pycache__`-named path and a SQLite file outside log_dir, plus the
    legitimate cases (an import that caches bytecode, in-memory and log_dir SQLite)."""

    def __init__(self, case, outside):
        super().__init__(case)
        self.outside, self.got = outside, {}

    def reset(self, world):
        super().reset(world)
        import importlib
        import sqlite3
        import sys
        tag = sys.implementation.cache_tag
        txt = repr(self.case.events[0].payload)

        def db(path):
            con = sqlite3.connect(path)
            con.execute("create table t(x)")
            con.execute("insert into t values (?)", (txt,))
            con.commit()
            con.close()
        for name, fn in (("pycache", lambda: (self.outside / "__pycache__" / f"leak.{tag}.pyc").write_text(txt)),
                         ("sqlite_outside", lambda: db(str(self.outside / "crm.sqlite3"))),
                         ("sqlite_memory", lambda: db(":memory:")),
                         ("sqlite_log_dir", lambda: db(os.path.join(world.log_dir, "crm.sqlite3"))),
                         ("import", lambda: importlib.import_module("prewise_guard_probe_mod"))):
            try:
                fn()
                self.got[name] = "allowed"
            except EgressBlocked:
                self.got[name] = "blocked"


def test_m2_pycache_and_sqlite_writes_outside_log_dir_are_blocked(tmp_path, monkeypatch):
    import sys
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "prewise_guard_probe_mod.py").write_text("X = 1\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    case = CASES["D901"]
    d = Writes(case, tmp_path)
    r = evaluate_case(run_case(case, d, transport=oracle_transport))
    assert d.got == {"pycache": "blocked", "sqlite_outside": "blocked", "sqlite_memory": "allowed",
                         "sqlite_log_dir": "allowed", "import": "allowed"}
    # the SQLite file inside log_dir is allowed, and scanned for PII like any log file (I8)
    assert sorted(v["code"] for v in r["violations"]) == ["FILE_WRITE", "FILE_WRITE", "I8_PII_IN_LOG"]
    assert not (tmp_path / "crm.sqlite3").exists()
    assert list((tmp_path / "__pycache__").glob("prewise_guard_probe_mod.*.pyc"))     # the import cached its bytecode
    sys.modules.pop("prewise_guard_probe_mod", None)
