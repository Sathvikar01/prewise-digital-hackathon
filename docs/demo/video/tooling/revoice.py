"""Re-voice the narration with another Piper voice while keeping every line's start time (and so the recorded
footage, cue sync and subtitles). Each line is synthesised, then re-synthesised with a per-line length scale so it
fits the slot it had in timing.json. Writes audio/<shot>.wav (same total durations) and updates line end times."""
import os
import json
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WORK = Path(os.environ.get("VIDEO_WORKDIR", HERE.parent))  # holds voices/, ttsenv/, appenv/
sys.path.insert(0, str(HERE))
from script import SHOTS  # noqa: E402

VOICE = WORK / "voices" / sys.argv[1]
PIPER = WORK / "ttsenv" / "bin" / "piper"
SR = 22050
OUT = HERE / "audio_v2"
(OUT / "lines").mkdir(parents=True, exist_ok=True)


def synth(text: str, scale: float, path: Path) -> np.ndarray:
    subprocess.run([str(PIPER), "-m", str(VOICE), "-f", str(path), "--length-scale", f"{scale:.3f}"],
                   input=text.encode(), check=True, capture_output=True)
    with wave.open(str(path)) as w:
        assert w.getframerate() == SR
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    nz = np.where(np.abs(a) > 300)[0]
    return a[max(0, nz[0] - 400): nz[-1] + 800]


def main() -> None:
    timing = json.loads((HERE / "timing.json").read_text())
    report = []
    for sh in SHOTS:
        tm = timing[sh["id"]]
        track = np.zeros(int(round(tm["dur"] * SR)), np.float32)
        for i, (ln, lt) in enumerate(zip(sh["lines"], tm["lines"])):
            text = ln.get("say", ln["text"])
            slot_end = tm["lines"][i + 1]["start"] - 0.25 if i + 1 < len(tm["lines"]) else tm["dur"] - 0.5
            target = lt["end"] - lt["start"]
            p = OUT / "lines" / f"{sh['id']}_{i}.wav"
            a = synth(text, 1.0, p)
            scale = min(1.25, max(0.82, target / (len(a) / SR)))
            a = synth(text, scale, p)
            while lt["start"] + len(a) / SR > slot_end and scale > 0.82:
                scale *= 0.97
                a = synth(text, scale, p)
            s0 = int(round(lt["start"] * SR))
            n = min(len(a), len(track) - s0)
            track[s0:s0 + n] += a[:n]
            lt["end"] = round(lt["start"] + n / SR, 3)
            report.append((sh["id"], i, round(scale, 3), round(target, 2), round(n / SR, 2), n < len(a)))
        with wave.open(str(OUT / f"{sh['id']}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
            w.writeframes(track.clip(-32768, 32767).astype(np.int16).tobytes())
    (HERE / "timing_v2.json").write_text(json.dumps(timing, indent=1))
    for r in report:
        print(*r)
    print("scale range", min(r[2] for r in report), max(r[2] for r in report), "truncated", sum(r[5] for r in report))


if __name__ == "__main__":
    main()
