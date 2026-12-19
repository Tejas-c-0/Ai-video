"""Swappable keyframe and image-to-video providers reusing lab/providers/.

- Dry run (LIVE=0): strictly offline placeholder PNG/MP4/WAV generation.
- Live keyframe provider stays "fake" for now (no live image model selected).
- Live video providers (fal.ai H3 and Wan 3.0) are gated behind LIVE=1 + FAL_KEY.
"""
from __future__ import annotations

import math
import struct
import subprocess
import time
import wave
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable

import httpx

from .config import Settings, ensure_repo_imports

ensure_repo_imports()
from providers import MODELS as LAB_FAL_MODELS  # noqa: E402

SAMPLE_RATE = 48000
VIDEO_WIDTH = 640
VIDEO_HEIGHT = 360
DEFAULT_FPS = 24


@dataclass(frozen=True)
class KeyframeResult:
    path: Path
    provider: str
    cost_usd: Decimal
    elapsed_s: float


class ProviderAttemptError(RuntimeError):
    """Raised when a provider fails after potentially incurring cost."""

    def __init__(self, message: str, cost_usd: Decimal = Decimal("0.00")) -> None:
        super().__init__(message)
        self.cost_usd = cost_usd


@dataclass(frozen=True)
class VideoResult:
    path: Path
    provider: str
    model: str
    mode: str  # "dry_run" | "live"
    estimated_usd: Decimal
    cost_usd: Decimal
    elapsed_s: float
    duration_s: float
    fps: int
    stems: dict[str, Path]


def estimate_video_cost(provider: str, seconds: int) -> Decimal:
    """Estimate USD cost using lab/providers.MODELS pricing (fake costs $0.00)."""
    if provider == "fake":
        return Decimal("0.00")
    if provider not in LAB_FAL_MODELS:
        raise ValueError(f"Unknown video provider: {provider}")
    _, _, rate = LAB_FAL_MODELS[provider]
    return (Decimal(seconds) * Decimal(rate)).quantize(Decimal("0.0001"))


def list_video_providers(live: bool) -> list[dict[str, Any]]:
    """Return UI-safe provider choices grounded in lab/providers.MODELS."""
    items: list[dict[str, Any]] = [
        {
            "id": "fake",
            "label": "Fake Placeholder (Offline)",
            "resolution": f"{VIDEO_WIDTH}x{VIDEO_HEIGHT}",
            "usd_per_s": "0.00",
            "available": True,
            "mode": "dry_run",
        }
    ]
    for key in ("h3", "wan3"):
        path, resolution, rate = LAB_FAL_MODELS[key]
        items.append(
            {
                "id": key,
                "label": f"fal.ai · {path}",
                "endpoint": path + "/image-to-video",
                "resolution": resolution,
                "usd_per_s": rate,
                "available": True,  # Runs as dry-run estimate when LIVE=0
                "mode": "live" if live else "dry_run",
            }
        )
    return items


def _palette_for_shot(shot_id: str) -> tuple[str, str]:
    """Deterministic dark cinematic cyan/ochre palette per shot."""
    digest = sha256(shot_id.encode("utf-8")).digest()
    bg_choices = ("0x0b1220", "0x11131f", "0x0e1821", "0x18131d", "0x0c1618")
    accent_choices = ("0x38bdf8", "0xeab308", "0x2dd4bf", "0xf59e0b", "0x60a5fa")
    return bg_choices[digest[0] % len(bg_choices)], accent_choices[digest[1] % len(accent_choices)]


def _write_wav(path: Path, samples: list[int]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "NONE"))
        raw = bytearray()
        for s in samples:
            clamped = max(-32767, min(32767, s))
            raw.extend(struct.pack("<h", clamped))
        wf.writeframes(raw)
    return path


def _generate_fake_stems(shot: dict[str, Any], shot_dir: Path, fps: int) -> dict[str, Path]:
    """Generate short mono 48 kHz 16-bit PCM WAV stems for lab/mix.py."""
    seconds = int(shot["seconds"])
    stems_dir = shot_dir / "stems"
    stems_dir.mkdir(parents=True, exist_ok=True)
    stems: dict[str, Path] = {}

    # Ambient wind bed (gentle filtered-ish low noise using deterministic trig)
    amb_n = seconds * SAMPLE_RATE
    amb_samples = [
        int(1800 * math.sin(2 * math.pi * 62 * i / SAMPLE_RATE) * (0.6 + 0.4 * math.sin(2 * math.pi * 0.4 * i / SAMPLE_RATE)))
        for i in range(amb_n)
    ]
    stems["ambience"] = _write_wav(stems_dir / "ambience.wav", amb_samples)

    # Impact transient aligned cleanly to contact_frame when present
    contact = shot.get("contact_frame")
    if contact is not None:
        imp_len = min(SAMPLE_RATE // 3, (seconds * fps - int(contact)) * (SAMPLE_RATE // fps))
        imp_samples = [
            int(22000 * math.exp(-i / (SAMPLE_RATE * 0.045)) * math.sin(2 * math.pi * (240 - 120 * i / max(1, imp_len)) * i / SAMPLE_RATE))
            for i in range(max(1, imp_len))
        ]
        stems["contact"] = _write_wav(stems_dir / "contact.wav", imp_samples)

    # Short soft tone cue when voice_line exists
    if shot.get("voice_line"):
        voice_frames = min(int(fps * 0.8), seconds * fps - 2)
        v_len = max(1, voice_frames * (SAMPLE_RATE // fps))
        v_samples = [
            int(12000 * math.sin(2 * math.pi * 310 * i / SAMPLE_RATE) * math.sin(math.pi * i / v_len))
            for i in range(v_len)
        ]
        stems["voice"] = _write_wav(stems_dir / "voice.wav", v_samples)

    return stems


def _require_ffmpeg(settings: Settings) -> str:
    if not settings.ffmpeg_bin:
        raise RuntimeError(
            "ffmpeg is not available. Install imageio-ffmpeg in .venv or set FFMPEG_BIN."
        )
    return settings.ffmpeg_bin


def fake_keyframe_provider(
    shot: dict[str, Any],
    board: dict[str, Any],
    output_path: Path,
    settings: Settings,
) -> KeyframeResult:
    """Create a dark cinematic placeholder PNG keyframe via ffmpeg."""
    start = time.monotonic()
    ffmpeg = _require_ffmpeg(settings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bg, accent = _palette_for_shot(str(shot.get("id", "s01")))
    vf = (
        f"drawbox=x=0:y={VIDEO_HEIGHT - 14}:w={VIDEO_WIDTH}:h=14:color={accent}@0.85:t=fill,"
        f"drawbox=x=24:y=24:w={VIDEO_WIDTH - 48}:h={VIDEO_HEIGHT - 48}:color={accent}@0.35:t=2,"
        f"drawbox=x=60:y={VIDEO_HEIGHT // 2 - 4}:w={VIDEO_WIDTH - 120}:h=8:color=white@0.12:t=fill"
    )
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={bg}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:d=1",
        "-vf", vf, "-frames:v", "1", str(output_path),
    ]
    subprocess.run(cmd, check=True)
    return KeyframeResult(
        path=output_path,
        provider="fake",
        cost_usd=Decimal("0.00"),
        elapsed_s=round(time.monotonic() - start, 4),
    )


def _render_fake_video(
    shot: dict[str, Any],
    output_path: Path,
    settings: Settings,
    *,
    fps: int,
    provider_id: str,
    model_name: str,
    estimated_usd: Decimal,
    cost_usd: Decimal,
) -> VideoResult:
    start = time.monotonic()
    ffmpeg = _require_ffmpeg(settings)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    seconds = int(shot["seconds"])
    bg, accent = _palette_for_shot(str(shot.get("id", "s01")))
    contact = shot.get("contact_frame")

    # Moving horizontal bar + subtle border + impact flash on contact_frame
    filters = [
        f"drawbox=x=18:y=18:w={VIDEO_WIDTH - 36}:h={VIDEO_HEIGHT - 36}:color={accent}@0.45:t=2",
        f"drawbox=x=0:y={VIDEO_HEIGHT - 16}:w='min({VIDEO_WIDTH}\\,{VIDEO_WIDTH}*t/{seconds})':h=16:color={accent}@0.95:t=fill",
        f"drawbox=x='40+({VIDEO_WIDTH - 120})*t/{seconds}':y={VIDEO_HEIGHT // 2 - 28}:w=40:h=56:color={accent}@0.85:t=fill",
    ]
    if contact is not None:
        t_hit = float(contact) / float(fps)
        t_end = t_hit + (3.0 / float(fps))
        filters.append(
            f"drawbox=x=0:y=0:w={VIDEO_WIDTH}:h={VIDEO_HEIGHT}:color=white@0.55:t=fill:enable='between(t\\,{t_hit:.4f}\\,{t_end:.4f})'"
        )
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c={bg}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:r={fps}:d={seconds}",
        "-vf", ",".join(filters),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-r", str(fps), "-t", str(seconds),
        str(output_path),
    ]
    subprocess.run(cmd, check=True)
    stems = _generate_fake_stems(shot, output_path.parent, fps)
    return VideoResult(
        path=output_path,
        provider=provider_id,
        model=model_name,
        mode="dry_run",
        estimated_usd=estimated_usd,
        cost_usd=cost_usd,
        elapsed_s=round(time.monotonic() - start, 4),
        duration_s=float(seconds),
        fps=fps,
        stems=stems,
    )


def fake_video_provider(
    *,
    shot: dict[str, Any],
    prompt: str,
    keyframe_path: Path,
    output_path: Path,
    seed: int,
    settings: Settings,
    fps: int = DEFAULT_FPS,
) -> VideoResult:
    """Offline fake video provider returning a valid H.264 MP4 and WAV stems."""
    return _render_fake_video(
        shot,
        output_path,
        settings,
        fps=fps,
        provider_id="fake",
        model_name="fake/placeholder-v1",
        estimated_usd=Decimal("0.00"),
        cost_usd=Decimal("0.00"),
    )


def _fal_live_video(
    *,
    model_key: str,
    shot: dict[str, Any],
    prompt: str,
    keyframe_path: Path,
    output_path: Path,
    seed: int,
    settings: Settings,
    fps: int = DEFAULT_FPS,
) -> VideoResult:
    """Single swappable fal.ai image-to-video call, strictly gated behind LIVE=1."""
    path, resolution, _ = LAB_FAL_MODELS[model_key]
    endpoint = f"{path}/image-to-video"
    seconds = int(shot["seconds"])
    estimated = estimate_video_cost(model_key, seconds)

    if not settings.live:
        # In dry run, NEVER perform network calls. Record estimate and return fake clip.
        return _render_fake_video(
            shot,
            output_path,
            settings,
            fps=fps,
            provider_id=model_key,
            model_name=endpoint,
            estimated_usd=estimated,
            cost_usd=Decimal("0.00"),
        )

    if not settings.fal_key:
        raise RuntimeError("FAL_KEY is required for live fal.ai generation (LIVE=1).")

    start = time.monotonic()
    image_bytes = keyframe_path.read_bytes()
    import base64

    data_uri = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
    field = "start_image_url" if model_key in ("wan3", "kling4") else "image_url"
    payload: dict[str, Any] = {
        "prompt": prompt,
        "duration": seconds,
        "resolution": resolution,
        "seed": seed,
        field: data_uri,
    }
    if path.startswith("minimax/"):
        payload["prompt_expansion_mode"] = "disabled"
    elif model_key == "wan3":
        payload["audio"] = False
        payload["enable_prompt_expansion"] = False

    with httpx.Client(timeout=300.0) as client:
        resp = client.post(
            f"https://fal.run/{endpoint}",
            headers={"Authorization": f"Key {settings.fal_key}", "Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        video_url = (data.get("video") or {}).get("url")
        if not video_url:
            raise RuntimeError(f"fal.ai response for {endpoint} did not include video.url")
        media = client.get(video_url)
        media.raise_for_status()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(media.content)

    return VideoResult(
        path=output_path,
        provider=model_key,
        model=endpoint,
        mode="live",
        estimated_usd=estimated,
        cost_usd=estimated,  # Replace with billed invoice amount when fal returns usage
        elapsed_s=round(time.monotonic() - start, 4),
        duration_s=float(seconds),
        fps=fps,
        stems=_generate_fake_stems(shot, output_path.parent, fps),
    )


def fal_h3_video_provider(**kwargs: Any) -> VideoResult:
    """Swappable fal.ai MiniMax H3 image-to-video provider."""
    return _fal_live_video(model_key="h3", **kwargs)


def fal_wan3_video_provider(**kwargs: Any) -> VideoResult:
    """Swappable fal.ai Alibaba Wan 3.0 image-to-video provider."""
    return _fal_live_video(model_key="wan3", **kwargs)


KeyframeFn = Callable[..., KeyframeResult]
VideoFn = Callable[..., VideoResult]

KEYFRAME_PROVIDERS: dict[str, KeyframeFn] = {
    "fake": fake_keyframe_provider,
}

VIDEO_PROVIDERS: dict[str, VideoFn] = {
    "fake": fake_video_provider,
    "h3": fal_h3_video_provider,
    "wan3": fal_wan3_video_provider,
}


def get_keyframe_provider(name: str = "fake") -> KeyframeFn:
    # Locked to fake for now per project decision.
    return KEYFRAME_PROVIDERS["fake"]


def get_video_provider(name: str) -> VideoFn:
    if name not in VIDEO_PROVIDERS:
        raise ValueError(f"Unsupported video provider '{name}'. Choose from: {sorted(VIDEO_PROVIDERS)}")
    return VIDEO_PROVIDERS[name]
