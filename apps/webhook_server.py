"""Webhook entry point (step 1 "Capture"): a small stdlib HTTP server around the pipeline.

    python apps/webhook_server.py --port 8080 [--transport cli|sdk|replay:<cassette>] [--db runs/server/crm.sqlite]

Endpoints
- POST /webhooks/<source>   source ∈ instagram_dm, instagram_comment, instagram_lead_form, website_form, email_reply;
                            body = the provider payload (see prewise_contracts.payloads). Returns the IngestAck JSON.
                            A repeated delivery returns duplicate=true and changes nothing (idempotency, L0).
- POST /tick                fire due timers (clarification 24 h, booking 48 h) at the current time.
- GET  /leads               the CRM snapshot as JSON (contact identifiers masked).
- GET  /                    the HTML dashboard.
Outbound messages are simulated: they are appended to <out>/outbox.jsonl. One lock serialises pipeline calls, so two
concurrent deliveries of the same webhook are processed once. The clock is real time (not simulated).
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dashboard import _mask, render_dashboard  # noqa: E402
from local_world import LocalWorld  # noqa: E402

from prewise.driver import make_pipeline  # noqa: E402
from prewise_contracts.enums import Source  # noqa: E402


def build(args: argparse.Namespace):
    world = LocalWorld(Path(args.out), transport=args.transport, simulated_clock=False)
    pipe = make_pipeline()
    pipe.reset(world.ports())
    store = None
    if args.db:
        try:
            from prewise.store import SQLiteStore
            store = SQLiteStore(Path(args.db))
        except ImportError:
            print("prewise.store not available; running without SQLite persistence", file=sys.stderr)
    return world, pipe, store


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--transport", default="cli")
    ap.add_argument("--out", default="runs/server")
    ap.add_argument("--db")
    a = ap.parse_args()
    world, pipe, store = build(a)
    lock = threading.Lock()

    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, body: str, ctype: str = "application/json") -> None:
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, fmt: str, *args) -> None:       # no request lines with PII in the console
            return

        def do_POST(self) -> None:
            n = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(n) if n else b"{}"
            if self.path == "/tick":
                with lock:
                    pipe.advance_to(world.clock.now())
                    pipe.run_until_idle()
                return self._send(200, '{"ok": true}')
            if not self.path.startswith("/webhooks/"):
                return self._send(404, '{"error": "not found"}')
            try:
                source = Source(self.path.split("/", 2)[2])
                payload = json.loads(raw)
            except (ValueError, json.JSONDecodeError):
                return self._send(400, '{"error": "unknown source or invalid JSON"}')
            try:
                with lock:
                    ack = pipe.ingest(source, payload)
                    pipe.run_until_idle()
                    if store is not None:
                        store.save_snapshot(pipe.snapshot())
            except Exception as exc:                            # a malformed payload is the caller's error
                return self._send(422, json.dumps({"error": type(exc).__name__}))
            self._send(ack.http_status, ack.model_dump_json())

        def do_GET(self) -> None:
            with lock:
                snap = pipe.snapshot()
            if self.path == "/leads":
                d = json.loads(snap.model_dump_json())
                for c in d["contacts"]:
                    for i in c["identifiers"]:
                        i["value"] = _mask(i["value"])
                return self._send(200, json.dumps(d, ensure_ascii=False))
            if self.path in ("/", "/dashboard"):
                return self._send(200, render_dashboard(snap, world.gateway.calls), "text/html")
            self._send(404, '{"error": "not found"}')

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), H)
    print(f"listening on http://127.0.0.1:{a.port}  (POST /webhooks/<source>, GET /leads, GET /)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
