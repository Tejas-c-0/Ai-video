"""Synthetic FFmpeg control for timing only. No external tools beyond FFmpeg."""
from array import array
from pathlib import Path
from subprocess import check_output
from tempfile import TemporaryDirectory
import wave

from lab.assembly import timeline
from lab.mix import mix
from storyboard import generate


def check(root):
    def ff(*args):
        return check_output(["ffmpeg", "-loglevel", "error", *args], cwd=root)

    rows = timeline(generate("A courier races the dawn", 10, "Ink"))
    with (root / "list.txt").open("w") as listing:
        for row, color in zip(rows, ("red", "green", "blue")):
            filename = row["id"] + ".mp4"
            ff("-f", "lavfi", "-i", f"color={color}:s=1024x576:r=24",
               "-frames:v", str(row["frames"]), "-c:v", "libx264", "-preset", "ultrafast", filename)
            print("file", filename, file=listing)

    with wave.open(str(root / "ping.wav"), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", "NONE"))
        w.writeframes(b"\x00\x70")
    cue = dict(start=rows[1]["contact"], end=133, file="ping.wav", gain=1)
    mix(dict(fps=24, frames=240, cues=[cue]), root, root / "mix.wav")
    ff("-f", "concat", "-i", "list.txt", "-i", "mix.wav", "-c:v", "copy", "-c:a", "aac", "check.mp4")
    pcm = array("h", ff("-i", "check.mp4", "-map", "0:a", "-f", "s16le", "-"))
    peak = max(range(len(pcm)), key=lambda i: abs(pcm[i])) / 2000
    pixels = ff("-i", "check.mp4", "-vf", "scale=1:1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
    frames = [pixels[i:i+3] for i in range(0, len(pixels), 3)]
    cuts = [i for i in range(1, len(frames)) if frames[i] != frames[i-1]]
    print(f"{len(frames)} frames, cuts {cuts}, audio peak at frame {peak}")
    if len(frames) != 240 or cuts != [96, 168] or abs(peak - 132) > 1:
        raise RuntimeError("Timing mismatch")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp))
