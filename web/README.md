# ASTRA Web MVP

This folder contains the local web backend (**PR 1**) for ASTRA. The frontend (**PR 2**) will be added on top of this API.

> **MVP-only architecture notice:** Job storage uses **SQLite** and execution uses an **in-process `asyncio.Queue`**. Both are MVP-only for single-process local development and testing. Before any public launch, replace them with Postgres (or equivalent) and a durable external worker queue, **and add real authentication / verified account identity** (currently a single dev default user is used).

## Ownership and reuse

- `storyboard/` and `lab/` are owned by ASTRA core and are **reused directly**, not duplicated:
  - `web/backend/planner.py` imports `storyboard.generate()`, `storyboard.validate()`, and `storyboard.fake_generator`. Code uses `.get()` lookups and preserves extra fields so it stays tolerant of upcoming storyboard v2 fields (`characters`, `subject`, `setting`, `action`).
  - `web/backend/media_providers.py` imports `lab/providers.MODELS` for pricing and endpoint metadata. Keyframe generation is locked to `fake` for now (no live image model selected).
  - `web/backend/assembly.py` imports `lab/mix.mix()` for 48 kHz mono 16-bit PCM WAV stem mixing before `ffmpeg` muxes and stitches clips.

## Setup (dry-run by default)

From the repository root (Python 3.10+):

```sh
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r web/backend/requirements.txt
```

`imageio-ffmpeg` is included in `web/backend/requirements.txt` so local placeholder rendering and `ffmpeg` assembly work without a system-wide `ffmpeg` install. You can override it with `FFMPEG_BIN` in `.env`.

Copy `.env.example` to `.env` if you want to customize limits. Real keys stay strictly local (`.env` is gitignored).

## Run the backend

```sh
uvicorn web.backend.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`.

By default `LIVE=0`:
- Zero external network calls are made.
- Storyboard planning uses `storyboard.fake_generator`.
- Keyframe and video providers render dark cinematic placeholder media locally.
- Live fal.ai adapters (`h3`, `wan3`) and the Anthropic storyboard adapter run **only** when `LIVE=1` and the required keys (`FAL_KEY`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`) are set in `.env`.

## Run tests

From the repository root with `.venv` active:

```sh
python -m unittest discover -s lab
python -m unittest storyboard.test_storyboard
python -m unittest discover -s web/tests -v
```

## Limits and safety

- **Safety filter (`web/backend/safety.py`)** runs on:
  1. Initial user ideas (`POST /api/jobs`)
  2. Edited shot prompts (`PATCH /api/jobs/{id}/shots/{shot_id}` and regenerate overrides)
  3. All fields returned by the storyboard generator/model
- **Free tier & credit limits (`web/backend/limits.py`)**:
  - `1` free video per day per **verified** account (`FREE_VIDEOS_PER_USER_PER_DAY`)
  - Configurable global daily cap on free videos (`GLOBAL_FREE_VIDEOS_PER_DAY`)
  - Free videos max `10 s` (`FREE_VIDEO_MAX_SECONDS`) and receive an `ASTRA FREE` watermark during assembly
  - Per-user credit cap (`MAX_CREDITS_PER_USER_USD`) and sliding-window rate limiter (`RATE_LIMIT_PER_MIN`)
  - Real measured cost is recorded per attempt in SQLite, **including failed takes**
