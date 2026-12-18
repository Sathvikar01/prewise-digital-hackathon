"""Record every shot (or the ones named on the command line), using timing.json from tts.py."""
import json
import subprocess
import sys
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from script import SHOTS  # noqa: E402

REPO = os.environ.get("PREWISE_REPO", str(Path(__file__).resolve().parents[4]))
PAGES = HERE / "pages"
CLIPS = HERE / "clips"
CLIPS.mkdir(exist_ok=True)
timing = json.loads((HERE / "timing.json").read_text())
import os
NODE_ENV = {**os.environ, "NODE_PATH": "/opt/node22/lib/node_modules", "PATH": "/opt/node22/bin:" + os.environ["PATH"]}

LEAD_JSON = {"submission_id": "video-web-901", "submitted_at": "2026-12-18T09:00:00+00:00",
             "fields": {"name": "Rohan Das", "email": "rohan@lumenclinics.example", "company": "Lumen Clinics",
                        "service": "Website",
                        "message": "We need a booking website for our two dental clinics in Kochi."}}


def node(spec: dict, name: str) -> None:
    p = CLIPS / f"{name}.spec.json"
    p.write_text(json.dumps(spec))
    subprocess.run(["node", str(HERE / "rec_browser.js"), str(p)], check=True, env=NODE_ENV)


def main(only: set[str]) -> None:
    import os
    os.environ.setdefault("DISPLAY", ":92")
    if subprocess.run(["pgrep", "-f", "Xvfb :92"], capture_output=True).returncode:
        subprocess.Popen(["Xvfb", ":92", "-screen", "0", "1920x1010x24", "-dpi", "96", "-nolisten", "tcp"])
    term_specs = []
    for sh in SHOTS:
        if only and sh["id"] not in only:
            continue
        tm = timing[sh["id"]]
        out = str(CLIPS / f"{sh['id']}.mp4")
        if sh["kind"] != "card":
            node({"mode": "chip", "url": f"file://{PAGES}/chip_{sh['id']}.html", "out": str(CLIPS / f"chip_{sh['id']}.png"), "h": 70},
                 f"chip_{sh['id']}")
        if sh["kind"] == "card":
            node({"mode": "shot", "url": f"file://{PAGES}/{sh['page']}", "out": str(CLIPS / f"{sh['id']}.png")}, sh["id"])
        elif sh["kind"] == "browser":
            url, inject = f"file://{PAGES}/{sh['page']}", None
            if sh["page"] == "dashboard_view.html":
                url, inject = f"file://{REPO}/runs/demo/dashboard.html", str(PAGES / "dash.js")
            cues = []
            for ln, lt in zip(sh["lines"], tm["lines"]):
                for kind, js in ln.get("cues", []):
                    cues.append({"t": max(0.0, lt["start"] + ln.get("cue_offset", -0.15)), "js": js})
            node({"mode": "record", "display": ":92", "url": url, "inject": inject, "pre": sh.get("pre"),
                  "cues": cues, "dur": tm["dur"], "out": out}, sh["id"])
        else:
            cues = []
            for ln, lt in zip(sh["lines"], tm["lines"]):
                cmds = [c for k, c in ln.get("cues", []) if k == "cmd"]
                if cmds:
                    cues.append({"t": max(0.0, lt["start"] + ln.get("cue_offset", -0.15)), "cmds": cmds})
            spec = {"out": out, "dur": tm["dur"], "cues": cues}
            if sh["id"] == "14_webhook":
                Path(REPO, "runs/video").mkdir(parents=True, exist_ok=True)
                Path(REPO, "runs/video/lead.json").write_text(json.dumps(LEAD_JSON, indent=1))
                spec["before"] = ["rm -rf runs/server"]
                spec["after"] = ["kill %1", "clear"]
            p = CLIPS / f"{sh['id']}.spec.json"
            p.write_text(json.dumps(spec))
            term_specs.append(str(p))
    if term_specs:
        subprocess.run([sys.executable, str(HERE / "rec_term.py"), *term_specs], check=True)


if __name__ == "__main__":
    main(set(sys.argv[1:]))
