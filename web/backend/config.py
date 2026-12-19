"""Environment-backed settings for the ASTRA web backend."""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
LAB_DIR = REPO_ROOT / "lab"

# Load .env only when present; never fail if missing.
load_dotenv(REPO_ROOT / ".env", override=False)


def ensure_repo_imports() -> None:
    """Expose repo root (for storyboard/) and lab/ (for mix.py and providers/)."""
    for entry in (str(REPO_ROOT), str(LAB_DIR)):
        if entry not in sys.path:
            sys.path.insert(0, entry)


def resolve_ffmpeg(explicit: str | None = None) -> str | None:
    """Find ffmpeg from explicit env var, PATH, or imageio-ffmpeg in venv."""
    if explicit:
        candidate = shutil.which(explicit) or explicit
        return candidate if Path(candidate).exists() else None
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _parse_int(value: str | None, default: int) -> int:
    if value is None or not value.strip():
        return default
    return int(value.strip())


def _parse_decimal(value: str | None, default: str) -> Decimal:
    raw = default if value is None or not value.strip() else value.strip()
    return Decimal(raw)


@dataclass(frozen=True)
class Settings:
    live: bool
    anthropic_api_key: str
    anthropic_model: str
    fal_key: str
    default_video_provider: str
    default_keyframe_provider: str
    max_credits_per_user_usd: Decimal
    rate_limit_per_min: int
    free_videos_per_user_per_day: int
    global_free_videos_per_day: int
    free_video_max_seconds: int
    ffmpeg_bin: str | None
    data_dir: Path
    dev_default_user_id: str
    cors_origins: tuple[str, ...]

    @property
    def db_path(self) -> Path:
        return self.data_dir / "astra.sqlite3"

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> "Settings":
        env = os.environ
        raw_data = env.get("DATA_DIR", "web/data").strip() or "web/data"
        data_dir = Path(raw_data)
        if not data_dir.is_absolute():
            data_dir = REPO_ROOT / data_dir
        origins = tuple(
            o.strip()
            for o in env.get(
                "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            ).split(",")
            if o.strip()
        )
        values = dict(
            live=_parse_bool(env.get("LIVE"), False),
            anthropic_api_key=env.get("ANTHROPIC_API_KEY", "").strip(),
            anthropic_model=env.get("ANTHROPIC_MODEL", "").strip(),
            fal_key=env.get("FAL_KEY", "").strip(),
            default_video_provider=env.get("DEFAULT_VIDEO_PROVIDER", "h3").strip() or "h3",
            default_keyframe_provider="fake",  # Intentionally locked to fake for now.
            max_credits_per_user_usd=_parse_decimal(env.get("MAX_CREDITS_PER_USER_USD"), "5.00"),
            rate_limit_per_min=_parse_int(env.get("RATE_LIMIT_PER_MIN"), 10),
            free_videos_per_user_per_day=_parse_int(env.get("FREE_VIDEOS_PER_USER_PER_DAY"), 1),
            global_free_videos_per_day=_parse_int(env.get("GLOBAL_FREE_VIDEOS_PER_DAY"), 50),
            free_video_max_seconds=_parse_int(env.get("FREE_VIDEO_MAX_SECONDS"), 10),
            ffmpeg_bin=resolve_ffmpeg(env.get("FFMPEG_BIN", "").strip() or None),
            data_dir=data_dir,
            dev_default_user_id=env.get("DEV_DEFAULT_USER_ID", "dev-local").strip() or "dev-local",
            cors_origins=origins,
        )
        if overrides:
            values.update(overrides)
        return cls(**values)
