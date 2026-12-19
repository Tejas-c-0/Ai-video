"""FastAPI app for the ASTRA web MVP backend (dry-run by default).

MVP NOTICE: Uses SQLite, an in-process queue, and a dev default user.
Real authentication, Postgres, and a durable worker queue are required before
any public launch.
"""
from __future__ import annotations

import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from .assembly import TransitionMode
from .config import Settings
from .jobs import JobManager
from .limits import LimitError, RateLimiter, UserContext
from .media_providers import list_video_providers
from .planner import STYLES, SafetyViolationError
from .safety import check_text

_SAFE_ID = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")


class CreateJobRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    idea: str = Field(min_length=1, max_length=500)
    seconds: int = Field(default=12, ge=10, le=30)
    style: str = Field(default="storm-cel", min_length=1, max_length=80)
    provider: str | None = None
    seed: int = Field(default=42, ge=0, le=2147483647)
    run_sync: bool = Field(
        default=False,
        description="Execute shots immediately before returning (useful for tests/CLI).",
    )


class EditShotRequest(BaseModel):
    """Tolerant of future v2 fields while validating v1 edits via storyboard.validate()."""

    model_config = ConfigDict(extra="allow")
    start_pose: str | None = None
    end_pose: str | None = None
    camera_move: str | None = None
    lighting: str | None = None
    effects: list[str] | None = None
    speaker: str | None = None
    voice_line: str | None = None
    contact_frame: int | None = None


class RegenerateShotRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    seed: int | None = Field(default=None, ge=0, le=2147483647)
    provider: str | None = None
    prompt_override: str | None = Field(default=None, max_length=1000)
    run_sync: bool = False


class AssembleRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")
    transition: TransitionMode = "cut"


def _validate_id(value: str, label: str = "id") -> str:
    if not _SAFE_ID.fullmatch(value):
        raise HTTPException(status_code=400, detail=f"Invalid {label}.")
    return value


def create_app(settings: Settings | None = None, *, enable_worker: bool = True) -> FastAPI:
    cfg = settings or Settings.from_env()
    manager = JobManager(cfg)
    limiter = RateLimiter(cfg.rate_limit_per_min)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if enable_worker:
            await manager.start_worker()
        try:
            yield
        finally:
            if enable_worker:
                await manager.stop_worker()
            manager.close()

    app = FastAPI(
        title="ASTRA Web MVP API",
        version="0.1.0",
        description="AI anime action video studio backend (dry-run by default).",
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.manager = manager
    app.state.limiter = limiter

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_user(
        x_astra_user: str | None = Header(default=None),
        x_astra_tier: Literal["free", "paid"] | None = Header(default=None),
        x_astra_verified: str | None = Header(default=None),
    ) -> UserContext:
        # DEV ONLY: Real authentication is required before any public launch.
        uid = (x_astra_user or cfg.dev_default_user_id).strip()
        if not _SAFE_ID.fullmatch(uid):
            raise HTTPException(status_code=400, detail="Invalid user id header.")
        tier: Literal["free", "paid"] = x_astra_tier or "paid"
        verified = True
        if x_astra_verified is not None:
            verified = x_astra_verified.strip().lower() in ("1", "true", "yes")
        return UserContext(user_id=uid, verified=verified, tier=tier)

    def _serialize_job(job: dict[str, Any]) -> dict[str, Any]:
        # Expose URLs instead of leaking internal filesystem paths in API responses.
        jid = job["id"]
        shots = []
        for s in job["shots"]:
            sid = s["shot_id"]
            shots.append(
                {
                    **{k: v for k, v in s.items() if k not in ("keyframe_path", "video_path", "stems")},
                    "keyframe_url": f"/api/jobs/{jid}/shots/{sid}/keyframe" if s.get("keyframe_path") else None,
                    "video_url": f"/api/jobs/{jid}/shots/{sid}/video" if s.get("video_path") else None,
                }
            )
        return {
            **{k: v for k, v in job.items() if k != "final_video_path"},
            "final_video_url": f"/api/jobs/{jid}/final.mp4" if job.get("final_video_path") else None,
            "shots": shots,
        }

    def _check_rate(user: UserContext) -> None:
        try:
            limiter.check_and_record(user.user_id)
        except LimitError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "mode": "live" if cfg.live else "dry_run",
            "live": cfg.live,
            "ffmpeg_available": bool(cfg.ffmpeg_bin),
            "default_video_provider": cfg.default_video_provider,
            "default_keyframe_provider": cfg.default_keyframe_provider,
            "mvp_notice": "SQLite + in-process queue + dev auth; MVP-only.",
        }

    @app.get("/api/styles")
    def styles() -> dict[str, Any]:
        return {"styles": list(STYLES)}

    @app.get("/api/providers")
    def providers() -> dict[str, Any]:
        return {
            "video": list_video_providers(cfg.live),
            "keyframe": [{"id": "fake", "label": "Fake Placeholder (locked for MVP)", "mode": "dry_run"}],
        }

    @app.get("/api/credits")
    def credits(user: UserContext = Depends(get_user)) -> dict[str, Any]:
        return manager.credit_summary(user)

    @app.get("/api/jobs")
    def list_jobs(user: UserContext = Depends(get_user)) -> dict[str, Any]:
        return {"jobs": [_serialize_job(j) for j in manager.list_jobs(user.user_id)]}

    @app.post("/api/jobs", status_code=201)
    async def create_job(payload: CreateJobRequest, user: UserContext = Depends(get_user)) -> dict[str, Any]:
        _check_rate(user)
        chosen_provider = payload.provider or ("fake" if not cfg.live else cfg.default_video_provider)
        try:
            job = manager.create_job(
                user=user,
                idea=payload.idea,
                seconds=payload.seconds,
                style=payload.style,
                provider=chosen_provider,
                seed_base=payload.seed,
            )
        except SafetyViolationError as exc:
            raise HTTPException(status_code=400, detail={"code": "safety_blocked", **exc.result.to_dict()})
        except LimitError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_request", "message": str(exc)})

        if payload.run_sync:
            job = manager.run_job(job["id"])
        else:
            await manager.enqueue_job(job["id"])
        return _serialize_job(job)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        _validate_id(job_id, "job_id")
        try:
            return _serialize_job(manager.get_job(job_id))
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found.")

    @app.patch("/api/jobs/{job_id}/shots/{shot_id}")
    def edit_shot(
        job_id: str,
        shot_id: str,
        payload: EditShotRequest,
        user: UserContext = Depends(get_user),
    ) -> dict[str, Any]:
        _validate_id(job_id, "job_id")
        _validate_id(shot_id, "shot_id")
        _check_rate(user)
        updates = payload.model_dump(exclude_unset=True)
        try:
            job = manager.edit_shot(job_id, shot_id, updates)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job or shot not found.")
        except SafetyViolationError as exc:
            raise HTTPException(status_code=400, detail={"code": "safety_blocked", **exc.result.to_dict()})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_edit", "message": str(exc)})
        return _serialize_job(job)

    @app.post("/api/jobs/{job_id}/shots/{shot_id}/regenerate")
    async def regenerate_shot(
        job_id: str,
        shot_id: str,
        payload: RegenerateShotRequest,
        user: UserContext = Depends(get_user),
    ) -> dict[str, Any]:
        _validate_id(job_id, "job_id")
        _validate_id(shot_id, "shot_id")
        _check_rate(user)
        if payload.prompt_override is not None:
            safety = check_text(payload.prompt_override)
            if not safety.ok:
                raise HTTPException(status_code=400, detail={"code": "safety_blocked", **safety.to_dict()})
            with manager._lock:  # MVP direct update before regenerating
                manager._conn.execute(
                    "UPDATE shots SET prompt = ? WHERE job_id = ? AND shot_id = ?",
                    (payload.prompt_override.strip(), job_id, shot_id),
                )
                manager._conn.commit()
        try:
            if payload.run_sync:
                job = manager.run_shot(job_id, shot_id, seed=payload.seed, provider_override=payload.provider)
            else:
                await manager.enqueue_shot(job_id, shot_id, seed=payload.seed)
                job = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job or shot not found.")
        except LimitError as exc:
            raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail={"code": "invalid_request", "message": str(exc)})
        return _serialize_job(job)

    @app.post("/api/jobs/{job_id}/assemble")
    def assemble(job_id: str, payload: AssembleRequest, user: UserContext = Depends(get_user)) -> dict[str, Any]:
        _validate_id(job_id, "job_id")
        _check_rate(user)
        try:
            res = manager.assemble_job(job_id, transition=payload.transition)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found.")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail={"code": "assemble_error", "message": str(exc)})
        return {"job": _serialize_job(res["job"]), "assembly": {k: v for k, v in res["assembly"].items() if k != "output_path"}}

    @app.get("/api/jobs/{job_id}/shots/{shot_id}/keyframe")
    def shot_keyframe(job_id: str, shot_id: str):
        _validate_id(job_id, "job_id")
        _validate_id(shot_id, "shot_id")
        try:
            job = manager.get_job(job_id)
            shot = next(s for s in job["shots"] if s["shot_id"] == shot_id)
        except (KeyError, StopIteration):
            raise HTTPException(status_code=404, detail="Shot not found.")
        p = shot.get("keyframe_path")
        if not p or not Path(p).is_file():
            raise HTTPException(status_code=404, detail="Keyframe not generated yet.")
        return FileResponse(p, media_type="image/png")

    @app.get("/api/jobs/{job_id}/shots/{shot_id}/video")
    def shot_video(job_id: str, shot_id: str):
        _validate_id(job_id, "job_id")
        _validate_id(shot_id, "shot_id")
        try:
            job = manager.get_job(job_id)
            shot = next(s for s in job["shots"] if s["shot_id"] == shot_id)
        except (KeyError, StopIteration):
            raise HTTPException(status_code=404, detail="Shot not found.")
        p = shot.get("video_path")
        if not p or not Path(p).is_file():
            raise HTTPException(status_code=404, detail="Shot video not generated yet.")
        return FileResponse(p, media_type="video/mp4")

    @app.get("/api/jobs/{job_id}/final.mp4")
    def final_video(job_id: str):
        _validate_id(job_id, "job_id")
        try:
            job = manager.get_job(job_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Job not found.")
        p = job.get("final_video_path")
        if not p or not Path(p).is_file():
            raise HTTPException(status_code=404, detail="Final video not assembled yet.")
        return FileResponse(p, media_type="video/mp4", filename=f"astra-{job_id}.mp4")

    return app


app = create_app()
