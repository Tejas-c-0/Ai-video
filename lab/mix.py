"""Offline rough mix for the benchmark. Frame numbers start at zero."""
import argparse
import json
import math
import wave
from pathlib import Path

RATE = 48000


def mix(sheet, folder, output):
    fps, frames = sheet["fps"], sheet["frames"]
    if type(fps) is not int or fps <= 0 or RATE % fps or type(frames) is not int or frames <= 0:
        raise ValueError("Use positive integer frames and an fps dividing 48000")
    step = RATE // fps
    bus = [0.0] * (frames * step)
    for cue in sheet["cues"]:
        a, b, name, gain = (cue[k] for k in ("start", "end", "file", "gain"))
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= frames:
            raise ValueError(f"Invalid time range for {name}")
        if Path(name).name != name or not name.endswith(".wav") or not 0 <= gain <= 1:
            raise ValueError(f"Invalid file or gain for {name}")
        with wave.open(str(folder / name), "rb") as src:
            if (src.getnchannels(), src.getsampwidth(), src.getframerate()) != (1, 2, RATE):
                raise ValueError(f"{name} must be mono 16-bit PCM at 48 kHz")
            if not src.getnframes() or src.getnframes() > (b - a) * step:
                raise ValueError(f"{name} is empty or too long for its window")
            raw = src.readframes(src.getnframes())
        for i in range(0, len(raw), 2):
            bus[a * step + i // 2] += gain * int.from_bytes(raw[i:i+2], "little", signed=True)
    peak = max(map(abs, bus))
    if not peak or not math.isfinite(peak):
        raise ValueError("Invalid or silent mix")
    scale = min(1, 31000 / peak)
    data = bytearray()
    for sample in bus:
        data.extend(round(sample * scale).to_bytes(2, "little", signed=True))
    with output.open("xb") as stream, wave.open(stream, "wb") as dest:
        dest.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        dest.writeframes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    mix(json.loads(args.sheet.read_text(encoding="utf-8")), args.folder, args.output)
