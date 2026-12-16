"""Review R4-1: the runtime egress guard blocks and reports network access and process spawns made by the
pipeline under test, including the routes the static guards cannot see; the harness's own LLM transport is
exempt. No packet leaves the machine: every attempt is refused before the underlying call runs."""
import asyncio
import importlib
import json
import os
import socket
import subprocess
from pathlib import Path

import pytest

from prewise_contracts.case import Case
from prewise_eval.analysis import evaluate_case
from prewise_eval.netguard import EgressBlocked, NetworkGuard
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


ATTEMPTS = {"socket": (_socket, "NETWORK_ACCESS"), "dns": (_dns, "NETWORK_ACCESS"),
            "asyncio": (_asyncio, "NETWORK_ACCESS"), "computed_import": (_computed_import, "NETWORK_ACCESS"),
            "curl": (_curl, "PROCESS_SPAWN"), "os_system": (_system, "PROCESS_SPAWN")}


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
    assert all(v["code"] in ("NETWORK_ACCESS", "PROCESS_SPAWN") for v in r["violations"]), codes


def test_guard_restores_the_process_after_the_run():
    orig = (socket.socket.connect, socket.getaddrinfo, subprocess.Popen.__init__, os.system)
    run_case(CASES["D901"], LeakyOracle(CASES["D901"], _socket), transport=oracle_transport)
    assert (socket.socket.connect, socket.getaddrinfo, subprocess.Popen.__init__, os.system) == orig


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


def test_guard_is_inactive_outside_a_run():
    g = NetworkGuard()
    with g.active():
        with pytest.raises(EgressBlocked):
            socket.getaddrinfo("api.example.invalid", 443)
    assert len(g.attempts) == 1 and g.attempts[0].kind == "network"
