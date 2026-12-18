"""Synthesise narration per line with Piper and lay out each shot's audio track. Writes audio/<shot>.wav + timing.json."""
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

VOICE = WORK / "voices" / "en_US-lessac-high.onnx"  # first cut only; the published narration is from revoice.py (ljspeech)
PIPER = WORK / "ttsenv" / "bin" / "piper"
LEAD, GAP, TAIL = 0.4, 0.35, 0.8
SR = 22050


def synth(text: str, out: Path) -> np.ndarray:
    if not out.exists():
        subprocess.run([str(PIPER), "-m", str(VOICE), "-f", str(out), "--length-scale", "0.97"],
                       input=text.encode(), check=True, capture_output=True)
    with wave.open(str(out)) as w:
        assert w.getframerate() == SR
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
    # trim leading/trailing near-silence so gaps are controlled here
    nz = np.where(np.abs(a) > 300)[0]
    return a[max(0, nz[0] - 400): nz[-1] + 800] if len(nz) else a


def main() -> None:
    (HERE / "audio" / "lines").mkdir(parents=True, exist_ok=True)
    timing = {}
    for sh in SHOTS:
        parts, t, lines = [np.zeros(int(LEAD * SR), np.float32)], LEAD, []
        for i, ln in enumerate(sh["lines"]):
            a = synth(ln.get("say", ln["text"]), HERE / "audio" / "lines" / f"{sh['id']}_{i}.wav")
            d = len(a) / SR
            lines.append({"start": round(t, 3), "end": round(t + d, 3), "text": ln["text"]})
            parts.append(a)
            t += d
            if i < len(sh["lines"]) - 1:
                parts.append(np.zeros(int(GAP * SR), np.float32))
                t += GAP
        hold = TAIL + sh.get("hold", 0.0)
        parts.append(np.zeros(int(hold * SR), np.float32))
        t += hold
        audio = np.concatenate(parts).clip(-32768, 32767).astype(np.int16)
        with wave.open(str(HERE / "audio" / f"{sh['id']}.wav"), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR), w.writeframes(audio.tobytes())
        timing[sh["id"]] = {"dur": round(len(audio) / SR, 3), "lines": lines}
        print(f"{sh['id']:<14} {len(audio) / SR:6.1f} s")
    (HERE / "timing.json").write_text(json.dumps(timing, indent=1))
    print(f"total {sum(v['dur'] for v in timing.values()):.1f} s")


if __name__ == "__main__":
    main()
