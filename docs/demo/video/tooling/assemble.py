"""Assemble clips + caption bars + narration into the final MP4 (with an embedded subtitle track and a sidecar SRT)."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from script import SHOTS  # noqa: E402

CLIPS, SEG = HERE / "clips", HERE / "segments"
SEG.mkdir(exist_ok=True)
import os
TIMING = os.environ.get("VIDEO_TIMING", "timing.json")
AUDIO = os.environ.get("VIDEO_AUDIO", "audio")
timing = json.loads((HERE / TIMING).read_text())
FADE = 0.25


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def main(out: Path) -> None:
    segs, subs, t_global = [], [], 0.0
    for sh in SHOTS:
        tm = timing[sh["id"]]
        dur = tm["dur"]
        audio = HERE / AUDIO / f"{sh['id']}.wav"
        seg = SEG / f"{sh['id']}.mp4"
        vf_fade = f"fade=t=in:st=0:d={FADE},fade=t=out:st={dur - FADE:.3f}:d={FADE}"
        if sh["kind"] == "card":
            inputs = ["-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", str(CLIPS / f"{sh['id']}.png")]
            fc = f"[0:v]format=yuv420p,{vf_fade}[v]"
        else:
            meta = json.loads((CLIPS / f"{sh['id']}.mp4.json").read_text())
            off = max(0.0, meta["t0"] - meta["start"])
            inputs = ["-ss", f"{off:.3f}", "-t", f"{dur:.3f}", "-i", str(CLIPS / f"{sh['id']}.mp4"),
                      "-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", str(CLIPS / f"chip_{sh['id']}.png")]
            fc = (f"[0:v]tpad=stop_mode=clone:stop_duration=2,trim=duration={dur:.3f},setpts=PTS-STARTPTS[a];"
                  f"[1:v]format=rgb24[b];[a][b]vstack=inputs=2,format=yuv420p,{vf_fade}[v]")
        run(["ffmpeg", "-loglevel", "error", "-y", *inputs, "-i", str(audio), "-filter_complex", fc,
             "-map", "[v]", "-map", f"{2 if sh['kind'] != 'card' else 1}:a", "-t", f"{dur:.3f}",
             "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-r", "30", "-pix_fmt", "yuv420p",
             "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(seg.with_suffix(".mkv"))])
        segs.append(seg.with_suffix(".mkv"))
        for ln in tm["lines"]:
            subs.append((t_global + ln["start"], t_global + ln["end"] + 0.15, ln["text"]))
        t_global += dur
    lst = SEG / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    srt = out.with_suffix(".srt")
    srt.write_text("".join(f"{i}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n" for i, (a, b, t) in enumerate(subs, 1)))
    joined = SEG / "joined.mkv"
    run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)])
    run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(joined), "-i", str(srt),
         "-map", "0:v", "-map", "0:a", "-map", "1:s",
         "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-tune", "stillimage", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-r", "30",
         "-af", "highpass=f=70,loudnorm=I=-16:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
         "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-metadata:s:a:0", "language=eng",
         "-metadata", "title=Prewise Lead Agent: demo (AI-generated narration; model answers replayed from a recorded live run)",
         "-metadata", "comment=Narration: AI-generated voice (Piper TTS). Recorded and edited automatically by an AI coding agent. "
                      "Model answers are a deterministic replay of a recorded live run; all other code executed live.",
         "-movflags", "+faststart", str(out)])
    print(f"wrote {out} ({t_global:.1f} s) and {srt}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "final.mp4")
