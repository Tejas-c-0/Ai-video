"""Audio stem mixing (reusing lab/mix.py) and ffmpeg shot assembly."""
from __future__ import annotations

import shutil
import struct
import subprocess
import wave
import zlib
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from .config import Settings, ensure_repo_imports

ensure_repo_imports()
from mix import RATE as MIX_RATE, mix as lab_mix  # noqa: E402

TransitionMode = Literal["cut", "fade"]

# Minimal 5x7 bitmap glyphs for reliable, dependency-free watermark rendering.
_FONT_5X7: dict[str, tuple[str, ...]] = {
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_watermark_png(output_path: Path, text: str = "ASTRA FREE", scale: int = 3) -> Path:
    """Write a crisp translucent RGBA PNG badge without needing libfreetype."""
    pad_x, pad_y, gap = 8, 6, 1
    glyph_w, glyph_h = 5, 7
    chars = text.upper()
    inner_w = (len(chars) * (glyph_w + gap) - gap) * scale
    inner_h = glyph_h * scale
    w = inner_w + pad_x * 2
    h = inner_h + pad_y * 2

    rows: list[bytes] = []
    # Semi-transparent dark pill background with crisp light lettering
    for y in range(h):
        row = bytearray([0])  # PNG filter type 0
        for x in range(w):
            px, py = x - pad_x, y - pad_y
            is_text = False
            if 0 <= px < inner_w and 0 <= py < inner_h:
                gx = px // scale
                gy = py // scale
                stride = glyph_w + gap
                ci = gx // stride
                lx = gx % stride
                if ci < len(chars) and lx < glyph_w:
                    glyph = _FONT_5X7.get(chars[ci], _FONT_5X7[" "])
                    if glyph[gy][lx] == "#":
                        is_text = True
            if is_text:
                row.extend((248, 250, 252, 235))
            else:
                row.extend((15, 23, 42, 165))
        rows.append(bytes(row))

    raw = b"".join(rows)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(raw, level=6))
        + _png_chunk(b"IEND", b"")
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(png)
    return output_path


def _wav_frames(path: Path) -> int:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes()


def build_mixed_audio(
    *,
    board: dict[str, Any],
    shot_records: list[dict[str, Any]],
    work_dir: Path,
) -> tuple[Path, dict[str, Any]]:
    """Stage shot stems into a flat folder and mix them via lab/mix.py."""
    fps = int(board.get("fps", 24))
    step = MIX_RATE // fps
    stems_dir = work_dir / f"mix_stems_{uuid4().hex[:8]}"
    stems_dir.mkdir(parents=True, exist_ok=True)

    cues: list[dict[str, Any]] = []
    offset_frames = 0
    for shot in shot_records:
        shot_id = shot["shot_id"]
        seconds = int(shot["seconds"])
        shot_frames = seconds * fps
        stems = shot.get("stems") or {}

        amb = stems.get("ambience")
        if amb and Path(amb).is_file():
            dst = f"{shot_id}_amb.wav"
            shutil.copy2(amb, stems_dir / dst)
            max_end = min(offset_frames + shot_frames, offset_frames + (_wav_frames(stems_dir / dst) + step - 1) // step)
            if max_end > offset_frames:
                cues.append({"track": "ambience", "start": offset_frames, "end": max_end, "file": dst, "gain": 0.25})

        voice = stems.get("voice")
        if voice and Path(voice).is_file():
            dst = f"{shot_id}_voice.wav"
            shutil.copy2(voice, stems_dir / dst)
            v_start = offset_frames + min(fps // 2, max(0, shot_frames - 2))
            v_needed = (_wav_frames(stems_dir / dst) + step - 1) // step
            v_end = min(offset_frames + shot_frames, v_start + v_needed)
            if v_end > v_start and _wav_frames(stems_dir / dst) <= (v_end - v_start) * step:
                cues.append({"track": "voice", "start": v_start, "end": v_end, "file": dst, "gain": 0.80})

        contact = stems.get("contact")
        c_frame = shot.get("contact_frame")
        if contact and Path(contact).is_file() and c_frame is not None:
            dst = f"{shot_id}_contact.wav"
            shutil.copy2(contact, stems_dir / dst)
            c_start = offset_frames + max(0, min(int(c_frame), shot_frames - 1))
            c_needed = (_wav_frames(stems_dir / dst) + step - 1) // step
            c_end = min(offset_frames + shot_frames, c_start + c_needed)
            if c_end > c_start and _wav_frames(stems_dir / dst) <= (c_end - c_start) * step:
                cues.append({"track": "fx", "start": c_start, "end": c_end, "file": dst, "gain": 0.75})

        offset_frames += shot_frames

    total_frames = max(1, offset_frames)
    # Fallback subtle tone if no stems were supplied so mix.py always has audio.
    if not cues:
        fallback = stems_dir / "silence_bed.wav"
        with wave.open(str(fallback), "wb") as wf:
            wf.setparams((1, 2, MIX_RATE, 0, "NONE", "NONE"))
            wf.writeframes(struct.pack("<h", 8) * (total_frames * step))
        cues.append({"track": "ambience", "start": 0, "end": total_frames, "file": fallback.name, "gain": 0.05})

    sheet = {"shot": board.get("idea", "sequence"), "fps": fps, "frames": total_frames, "cues": cues}
    out_wav = work_dir / f"mixed_{uuid4().hex[:8]}.wav"
    lab_mix(sheet, stems_dir, out_wav)
    shutil.rmtree(stems_dir, ignore_errors=True)
    return out_wav, sheet


def assemble_job_video(
    *,
    board: dict[str, Any],
    shot_records: list[dict[str, Any]],
    output_path: Path,
    settings: Settings,
    transition: TransitionMode = "cut",
    watermark: bool = False,
    transition_s: float = 0.25,
) -> dict[str, Any]:
    """Mix stems via lab/mix.py and join clips with ffmpeg into one H.264/AAC MP4."""
    if not settings.ffmpeg_bin:
        raise RuntimeError("ffmpeg is not available. Install imageio-ffmpeg in .venv or set FFMPEG_BIN.")
    if not shot_records:
        raise ValueError("Cannot assemble a job with no shots.")
    clips = [Path(s["video_path"]) for s in shot_records if s.get("video_path")]
    if len(clips) != len(shot_records) or any(not p.is_file() for p in clips):
        raise ValueError("All shots must be completed with valid video files before assembling.")

    fps = int(board.get("fps", 24))
    durations = [float(s["seconds"]) for s in shot_records]
    work_dir = output_path.parent
    work_dir.mkdir(parents=True, exist_ok=True)

    mixed_wav, cue_sheet = build_mixed_audio(board=board, shot_records=shot_records, work_dir=work_dir)
    watermark_png: Path | None = None
    temp_out = work_dir / f".assembling_{uuid4().hex[:8]}.mp4"

    try:
        cmd: list[str] = [settings.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
        for clip in clips:
            cmd.extend(["-i", str(clip)])
        audio_idx = len(clips)
        cmd.extend(["-i", str(mixed_wav)])

        wm_idx: int | None = None
        if watermark:
            watermark_png = write_watermark_png(work_dir / f".wm_{uuid4().hex[:8]}.png")
            wm_idx = audio_idx + 1
            cmd.extend(["-i", str(watermark_png)])

        filter_parts: list[str] = []
        # Normalize every clip to matching resolution, frame rate, SAR and pixel format.
        norm_labels: list[str] = []
        for i in range(len(clips)):
            lbl = f"v{i}"
            filter_parts.append(
                f"[{i}:v]scale=640:360:force_original_aspect_ratio=decrease,"
                f"pad=640:360:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p[{lbl}]"
            )
            norm_labels.append(lbl)

        if len(norm_labels) == 1:
            joined = norm_labels[0]
            expected_duration = durations[0]
        elif transition == "fade":
            d = min(transition_s, min(durations) / 3.0)
            current = norm_labels[0]
            running = durations[0]
            for idx in range(1, len(norm_labels)):
                nxt = norm_labels[idx]
                out_lbl = f"xf{idx}"
                offset = max(0.0, running - d)
                filter_parts.append(
                    f"[{current}][{nxt}]xfade=transition=fade:duration={d:.3f}:offset={offset:.3f}[{out_lbl}]"
                )
                current = out_lbl
                running = running + durations[idx] - d
            joined = current
            expected_duration = running
        else:
            joined = "vcat"
            inputs = "".join(f"[{lbl}]" for lbl in norm_labels)
            filter_parts.append(f"{inputs}concat=n={len(norm_labels)}:v=1:a=0[{joined}]")
            expected_duration = sum(durations)

        final_v = joined
        if wm_idx is not None:
            final_v = "vwm"
            filter_parts.append(f"[{joined}][{wm_idx}:v]overlay=W-w-16:16[{final_v}]")

        cmd.extend(
            [
                "-filter_complex", ";".join(filter_parts),
                "-map", f"[{final_v}]",
                "-map", f"{audio_idx}:a",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-c:a", "aac", "-ar", str(MIX_RATE), "-ac", "2", "-b:a", "128k",
                "-t", f"{expected_duration:.3f}",
                str(temp_out),
            ]
        )
        subprocess.run(cmd, check=True)
        temp_out.replace(output_path)
    finally:
        if mixed_wav.exists():
            mixed_wav.unlink(missing_ok=True)
        if watermark_png and watermark_png.exists():
            watermark_png.unlink(missing_ok=True)
        if temp_out.exists():
            temp_out.unlink(missing_ok=True)

    return {
        "output_path": str(output_path),
        "transition": transition,
        "watermark": watermark,
        "duration_s": round(expected_duration, 3),
        "cue_count": len(cue_sheet["cues"]),
        "size_bytes": output_path.stat().st_size,
    }
