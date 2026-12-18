"""Terminal recording: a real xterm attached to tmux on Xvfb, commands typed key by key, captured with ffmpeg x11grab."""
import json
import random
import re
import subprocess
import sys
import time
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("VIDEO_WORKDIR", HERE.parent))  # holds voices/, ttsenv/, appenv/
REPO = os.environ.get("PREWISE_REPO", str(Path(__file__).resolve().parents[4]))
DISPLAY = ":91"
TM = ["tmux", "-L", "demo"]


def tmux(*a: str) -> None:
    subprocess.run(TM + list(a), check=True)


def setup() -> None:
    subprocess.run(TM + ["kill-server"], capture_output=True)
    if subprocess.run(["pgrep", "-f", f"Xvfb {DISPLAY}"], capture_output=True).returncode:
        subprocess.Popen(["Xvfb", DISPLAY, "-screen", "0", "1920x1010x24", "-dpi", "96", "-nolisten", "tcp"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)
    rc = HERE / "term_rc.sh"
    rc.write_text(f"""cd {REPO}
export PATH={WORK}/appenv/bin:$PATH PYTHONPATH=src:scripts
mask_pii() {{ python {HERE}/mask_pii.py; }}
PS1='\\[\\e[1;38;5;114m\\]prewise\\[\\e[0m\\] \\[\\e[38;5;245m\\]~/prewise-digital-hackathon\\[\\e[0m\\] $ '
""")
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "rec", "-x", "196", "-y", "50", f"bash --rcfile {rc} -i")
    tmux("set", "-g", "status", "off")
    subprocess.Popen(["xterm", "-display", DISPLAY, "-geometry", "196x50+0+0", "-fa", "DejaVu Sans Mono", "-fs", "12",
                      "-bg", "#0f141b", "-fg", "#e4e7eb", "-b", "18", "-bw", "0", "+sb", "-cr", "#9ad",
                      "-xrm", "XTerm*cursorBlink: false", "-e", *TM, "attach", "-t", "rec"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2)


def send(text: str) -> None:
    tmux("send-keys", "-t", "rec", text, "Enter")


def wait_prompt(timeout: float = 20) -> None:
    end = time.time() + timeout
    while time.time() < end:
        out = subprocess.run(TM + ["capture-pane", "-p", "-t", "rec"], capture_output=True, text=True).stdout
        lines = [x for x in out.splitlines() if x.strip()]
        if lines and lines[-1].rstrip().endswith("$"):
            return
        time.sleep(0.05)


def type_cmd(cmd: str) -> None:
    wait_prompt()
    for ch in cmd:
        tmux("send-keys", "-t", "rec", "-l", "\\;" if ch == ";" else ch)
        time.sleep(random.uniform(0.008, 0.026))
    time.sleep(0.35)
    tmux("send-keys", "-t", "rec", "Enter")


def record(shot: dict) -> None:
    for c in shot.get("before", []):
        send(c)
        time.sleep(0.6)
    send("clear")
    time.sleep(0.8)
    out = shot["out"]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "info", "-f", "x11grab", "-draw_mouse", "0", "-framerate", "30",
                           "-video_size", "1920x1010", "-i", DISPLAY, "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "10", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True)
    err = ""
    while True:
        line = ff.stderr.readline()
        err += line
        m = re.search(r"start: ([0-9.]+)", line)
        if m:
            start = float(m.group(1))
            break
    t0 = time.time()
    for group in shot["cues"]:
        wait = t0 + group["t"] - time.time()
        if wait > 0:
            time.sleep(wait)
        for i, cmd in enumerate(group["cmds"]):
            if i:
                time.sleep(0.9)
            type_cmd(cmd)
    wait = t0 + shot["dur"] + 0.5 - time.time()
    if wait > 0:
        time.sleep(wait)
    ff.communicate("q")
    Path(out + ".json").write_text(json.dumps({"start": start, "t0": t0}))
    for c in shot.get("after", []):
        send(c)
        time.sleep(0.5)


if __name__ == "__main__":
    setup()
    for p in sys.argv[1:]:
        record(json.loads(Path(p).read_text()))
