"""SQLite-backed job store, in-process async queue, and cost ledger (MVP-only).

MVP NOTICE: SQLite plus an in-process asyncio.Queue is intended only for single-
process local development and early testing. Production deployments should move
to Postgres (or similar) and a durable external worker queue.
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import threading
import time
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import uuid4

from .assembly import TransitionMode, assemble_job_video
from .config import Settings
from .limits import UserContext, enforce_credit_limit, enforce_free_tier_rules, utc_day
from .media_providers import (
    ProviderAttemptError,
    estimate_video_cost,
    get_keyframe_provider,
    get_video_provider,
)
from .planner import (
    SafetyViolationError,
    apply_shot_edit,
    format_shot_prompt,
    plan_storyboard,
    resolve_style_label,
)

JOB_STATES = ("planned", "running", "failed", "done")
SHOT_STATES = ("planned", "running", "failed", "done")


def _now() -> float:
    return time.time()


def _dec_str(val: Decimal | str | float | int) -> str:
    return str(Decimal(str(val)).quantize(Decimal("0.0001")))


class JobManager:
    """Persistent SQLite job store with per-shot retries and real cost tracking."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        self.settings.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.settings.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._init_schema()
        self._queue: asyncio.Queue[tuple[str, str, str | None, int | None]] | None = None
        self._worker_task: asyncio.Task[None] | None = None

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    user_tier TEXT NOT NULL,
                    is_free INTEGER NOT NULL DEFAULT 0,
                    watermark INTEGER NOT NULL DEFAULT 0,
                    day_utc TEXT NOT NULL,
                    idea TEXT NOT NULL,
                    style TEXT NOT NULL,
                    seconds INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    board_json TEXT NOT NULL,
                    final_video_path TEXT,
                    transition TEXT NOT NULL DEFAULT 'cut',
                    error TEXT,
                    estimated_usd TEXT NOT NULL DEFAULT '0.0000',
                    cost_usd TEXT NOT NULL DEFAULT '0.0000',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS shots (
                    job_id TEXT NOT NULL,
                    shot_id TEXT NOT NULL,
                    idx INTEGER NOT NULL,
                    seconds INTEGER NOT NULL,
                    contact_frame INTEGER,
                    status TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    keyframe_path TEXT,
                    video_path TEXT,
                    stems_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT,
                    estimated_usd TEXT NOT NULL DEFAULT '0.0000',
                    cost_usd TEXT NOT NULL DEFAULT '0.0000',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    updated_at REAL NOT NULL,
                    PRIMARY KEY (job_id, shot_id),
                    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS attempts (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    shot_id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    seed INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    estimated_usd TEXT NOT NULL,
                    cost_usd TEXT NOT NULL,
                    elapsed_s REAL,
                    error TEXT,
                    created_at REAL NOT NULL,
                    FOREIGN KEY (job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );
                """
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Usage & credit accounting
    # ------------------------------------------------------------------

    def user_spent_usd(self, user_id: str) -> Decimal:
        """Sum real measured USD across ALL attempts (including failed takes)."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT cost_usd FROM attempts WHERE user_id = ?", (user_id,)
            ).fetchall()
        return sum((Decimal(r["cost_usd"]) for r in rows), Decimal("0.0000"))

    def free_counts_today(self, user_id: str, day: str | None = None) -> tuple[int, int]:
        today = day or utc_day()
        with self._lock:
            u = self._conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE user_id = ? AND is_free = 1 AND day_utc = ?",
                (user_id, today),
            ).fetchone()[0]
            g = self._conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE is_free = 1 AND day_utc = ?",
                (today,),
            ).fetchone()[0]
        return int(u), int(g)

    def credit_summary(self, user: UserContext) -> dict[str, Any]:
        spent = self.user_spent_usd(user.user_id)
        remaining = max(Decimal("0.0000"), self.settings.max_credits_per_user_usd - spent)
        user_free, global_free = self.free_counts_today(user.user_id)
        return {
            "user_id": user.user_id,
            "verified": user.verified,
            "tier": user.tier,
            "max_credits_usd": _dec_str(self.settings.max_credits_per_user_usd),
            "spent_usd": _dec_str(spent),
            "remaining_usd": _dec_str(remaining),
            "free_videos_today": user_free,
            "free_videos_per_user_per_day": self.settings.free_videos_per_user_per_day,
            "global_free_videos_today": global_free,
            "global_free_videos_per_day": self.settings.global_free_videos_per_day,
            "free_video_max_seconds": self.settings.free_video_max_seconds,
        }

    # ------------------------------------------------------------------
    # Job creation & shot editing
    # ------------------------------------------------------------------

    def create_job(
        self,
        *,
        user: UserContext,
        idea: str,
        seconds: int,
        style: str,
        provider: str,
        seed_base: int = 42,
        generator=None,
    ) -> dict[str, Any]:
        # Validate provider early (zero cost if invalid)
        get_video_provider(provider)
        if seconds < 10 or seconds > 30:
            raise ValueError("Length must be between 10 and 30 seconds.")

        user_free, global_free = self.free_counts_today(user.user_id)
        is_free = enforce_free_tier_rules(
            user=user,
            seconds=seconds,
            max_free_seconds=self.settings.free_video_max_seconds,
            user_free_today=user_free,
            global_free_today=global_free,
            free_per_user_per_day=self.settings.free_videos_per_user_per_day,
            global_free_per_day=self.settings.global_free_videos_per_day,
        )

        # Estimate cost (in dry-run mode we still check against limit using estimate only if live;
        # in free tier cost check applies to paid credits only when live).
        est_total = estimate_video_cost(provider, seconds)
        if self.settings.live and not is_free:
            enforce_credit_limit(
                spent_usd=self.user_spent_usd(user.user_id),
                estimated_usd=est_total,
                max_credits_usd=self.settings.max_credits_per_user_usd,
            )

        board = plan_storyboard(
            idea=idea,
            seconds=seconds,
            style=style,
            settings=self.settings,
            generator=generator,
        )

        job_id = uuid4().hex[:16]
        now = _now()
        today = utc_day(now)
        style_label = resolve_style_label(style)

        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (
                    id, user_id, user_tier, is_free, watermark, day_utc,
                    idea, style, seconds, provider, status, board_json,
                    transition, estimated_usd, cost_usd, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', ?, 'cut', ?, '0.0000', ?, ?)
                """,
                (
                    job_id, user.user_id, user.tier, int(is_free), int(is_free), today,
                    board["idea"], style_label, int(board["seconds"]), provider,
                    json.dumps(board), _dec_str(est_total), now, now,
                ),
            )
            for idx, shot in enumerate(board["shots"]):
                shot_est = estimate_video_cost(provider, int(shot["seconds"]))
                prompt_text = format_shot_prompt(shot, board)
                self._conn.execute(
                    """
                    INSERT INTO shots (
                        job_id, shot_id, idx, seconds, contact_frame, status,
                        prompt, seed, stems_json, estimated_usd, cost_usd, attempts, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 'planned', ?, ?, '{}', ?, '0.0000', 0, ?)
                    """,
                    (
                        job_id, shot["id"], idx, int(shot["seconds"]), shot.get("contact_frame"),
                        prompt_text, seed_base + idx * 95, _dec_str(shot_est), now,
                    ),
                )
            self._conn.commit()
        return self.get_job(job_id)

    def edit_shot(self, job_id: str, shot_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """Edit one shot with safety filter + storyboard validation; siblings stay untouched."""
        with self._lock:
            job_row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job_row:
                raise KeyError(f"Job {job_id} not found")
            board = json.loads(job_row["board_json"])
            updated_board = apply_shot_edit(board, shot_id, updates)
            shot = next(s for s in updated_board["shots"] if s["id"] == shot_id)
            prompt_text = format_shot_prompt(shot, updated_board)
            now = _now()
            self._conn.execute(
                "UPDATE jobs SET board_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(updated_board), now, job_id),
            )
            self._conn.execute(
                "UPDATE shots SET prompt = ?, contact_frame = ?, status = 'planned', error = NULL, updated_at = ? "
                "WHERE job_id = ? AND shot_id = ?",
                (prompt_text, shot.get("contact_frame"), now, job_id, shot_id),
            )
            self._conn.commit()
        return self.get_job(job_id)

    # ------------------------------------------------------------------
    # Execution & cost recording
    # ------------------------------------------------------------------

    def _recompute_job_totals(self, job_id: str, *, force_status: str | None = None) -> None:
        with self._lock:
            shot_rows = self._conn.execute(
                "SELECT status, cost_usd, estimated_usd FROM shots WHERE job_id = ?", (job_id,)
            ).fetchall()
            attempt_rows = self._conn.execute(
                "SELECT cost_usd FROM attempts WHERE job_id = ?", (job_id,)
            ).fetchall()
            total_cost = sum((Decimal(r["cost_usd"]) for r in attempt_rows), Decimal("0.0000"))
            total_est = sum((Decimal(r["estimated_usd"]) for r in shot_rows), Decimal("0.0000"))
            statuses = [r["status"] for r in shot_rows]
            if force_status:
                status = force_status
            elif any(s == "running" for s in statuses):
                status = "running"
            elif any(s == "failed" for s in statuses):
                status = "failed"
            elif statuses and all(s == "done" for s in statuses):
                status = "done"
            else:
                status = "planned"
            self._conn.execute(
                "UPDATE jobs SET status = ?, cost_usd = ?, estimated_usd = ?, updated_at = ? WHERE id = ?",
                (status, _dec_str(total_cost), _dec_str(total_est), _now(), job_id),
            )
            self._conn.commit()

    def _record_attempt(
        self,
        *,
        job_id: str,
        shot_id: str,
        user_id: str,
        provider: str,
        model: str,
        mode: str,
        seed: int,
        status: str,
        estimated_usd: Decimal,
        cost_usd: Decimal,
        elapsed_s: float | None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO attempts (
                    id, job_id, shot_id, user_id, provider, model, mode,
                    seed, status, estimated_usd, cost_usd, elapsed_s, error, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid4().hex, job_id, shot_id, user_id, provider, model, mode,
                    seed, status, _dec_str(estimated_usd), _dec_str(cost_usd),
                    elapsed_s, error, _now(),
                ),
            )
            # Recompute shot's cumulative cost including failed attempts.
            rows = self._conn.execute(
                "SELECT cost_usd FROM attempts WHERE job_id = ? AND shot_id = ?",
                (job_id, shot_id),
            ).fetchall()
            shot_cost = sum((Decimal(r["cost_usd"]) for r in rows), Decimal("0.0000"))
            self._conn.execute(
                "UPDATE shots SET cost_usd = ?, attempts = ?, updated_at = ? WHERE job_id = ? AND shot_id = ?",
                (_dec_str(shot_cost), len(rows), _now(), job_id, shot_id),
            )
            self._conn.commit()

    def run_shot(
        self,
        job_id: str,
        shot_id: str,
        *,
        seed: int | None = None,
        provider_override: str | None = None,
    ) -> dict[str, Any]:
        """Synchronously execute one shot (keyframe + video) and track costs."""
        with self._lock:
            job = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            shot_row = self._conn.execute(
                "SELECT * FROM shots WHERE job_id = ? AND shot_id = ?", (job_id, shot_id)
            ).fetchone()
            if not job or not shot_row:
                raise KeyError(f"Shot {job_id}/{shot_id} not found")
            board = json.loads(job["board_json"])
            shot_spec = next(s for s in board["shots"] if s["id"] == shot_id)
            provider_name = provider_override or job["provider"]
            run_seed = int(seed if seed is not None else shot_row["seed"])
            prompt_text = shot_row["prompt"]
            user_id = job["user_id"]
            is_free = bool(job["is_free"])
            est_cost = estimate_video_cost(provider_name, int(shot_spec["seconds"]))

            if self.settings.live and not is_free:
                enforce_credit_limit(
                    spent_usd=self.user_spent_usd(user_id),
                    estimated_usd=est_cost,
                    max_credits_usd=self.settings.max_credits_per_user_usd,
                )

            self._conn.execute(
                "UPDATE shots SET status = 'running', error = NULL, seed = ?, updated_at = ? "
                "WHERE job_id = ? AND shot_id = ?",
                (run_seed, _now(), job_id, shot_id),
            )
            self._conn.execute(
                "UPDATE jobs SET status = 'running', error = NULL, updated_at = ? WHERE id = ?",
                (_now(), job_id),
            )
            self._conn.commit()

        shot_dir = self.settings.jobs_dir / job_id / shot_id
        shot_dir.mkdir(parents=True, exist_ok=True)
        kf_path = shot_dir / "keyframe.png"
        clip_path = shot_dir / f"take_s{run_seed}_{uuid4().hex[:6]}.mp4"
        started = time.monotonic()

        try:
            kf_fn = get_keyframe_provider(self.settings.default_keyframe_provider)
            kf_res = kf_fn(shot_spec, board, kf_path, self.settings)

            vid_fn = get_video_provider(provider_name)
            vid_res = vid_fn(
                shot=shot_spec,
                prompt=prompt_text,
                keyframe_path=kf_res.path,
                output_path=clip_path,
                seed=run_seed,
                settings=self.settings,
                fps=int(board.get("fps", 24)),
            )

            self._record_attempt(
                job_id=job_id,
                shot_id=shot_id,
                user_id=user_id,
                provider=vid_res.provider,
                model=vid_res.model,
                mode=vid_res.mode,
                seed=run_seed,
                status="done",
                estimated_usd=vid_res.estimated_usd,
                cost_usd=vid_res.cost_usd + kf_res.cost_usd,
                elapsed_s=round(time.monotonic() - started, 4),
            )
            stems_map = {k: str(v) for k, v in vid_res.stems.items()}
            with self._lock:
                self._conn.execute(
                    "UPDATE shots SET status = 'done', keyframe_path = ?, video_path = ?, "
                    "stems_json = ?, error = NULL, updated_at = ? WHERE job_id = ? AND shot_id = ?",
                    (str(kf_res.path), str(vid_res.path), json.dumps(stems_map), _now(), job_id, shot_id),
                )
                self._conn.commit()
        except Exception as exc:
            # Failed takes still count their real cost!
            billed = exc.cost_usd if isinstance(exc, ProviderAttemptError) else Decimal("0.0000")
            self._record_attempt(
                job_id=job_id,
                shot_id=shot_id,
                user_id=user_id,
                provider=provider_name,
                model=provider_name,
                mode="live" if self.settings.live else "dry_run",
                seed=run_seed,
                status="failed",
                estimated_usd=est_cost,
                cost_usd=billed,
                elapsed_s=round(time.monotonic() - started, 4),
                error=str(exc),
            )
            with self._lock:
                self._conn.execute(
                    "UPDATE shots SET status = 'failed', error = ?, updated_at = ? "
                    "WHERE job_id = ? AND shot_id = ?",
                    (str(exc), _now(), job_id, shot_id),
                )
                self._conn.execute(
                    "UPDATE jobs SET error = ?, updated_at = ? WHERE id = ?",
                    (f"Shot {shot_id} failed: {exc}", _now(), job_id),
                )
                self._conn.commit()

        self._recompute_job_totals(job_id)
        return self.get_job(job_id)

    def run_job(self, job_id: str) -> dict[str, Any]:
        """Run all pending shots in a job sequentially."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT shot_id FROM shots WHERE job_id = ? ORDER BY idx ASC", (job_id,)
            ).fetchall()
        for row in rows:
            self.run_shot(job_id, row["shot_id"])
        return self.get_job(job_id)

    def assemble_job(self, job_id: str, transition: TransitionMode = "cut") -> dict[str, Any]:
        """Mix stems via lab/mix.py and assemble final MP4 for a completed job."""
        job = self.get_job(job_id)
        if any(s["status"] != "done" for s in job["shots"]):
            raise ValueError("All shots must be in 'done' state before assembling.")
        out_path = self.settings.jobs_dir / job_id / "final.mp4"
        result = assemble_job_video(
            board=job["board"],
            shot_records=job["shots"],
            output_path=out_path,
            settings=self.settings,
            transition=transition,
            watermark=bool(job["watermark"]),
        )
        with self._lock:
            self._conn.execute(
                "UPDATE jobs SET final_video_path = ?, transition = ?, updated_at = ? WHERE id = ?",
                (str(out_path), transition, _now(), job_id),
            )
            self._conn.commit()
        return {"job": self.get_job(job_id), "assembly": result}

    # ------------------------------------------------------------------
    # In-process async queue (MVP-only)
    # ------------------------------------------------------------------

    async def start_worker(self) -> None:
        if self._worker_task is not None and not self._worker_task.done():
            return
        self._queue = asyncio.Queue()
        self._worker_task = asyncio.create_task(self._worker_loop())

    async def stop_worker(self) -> None:
        if self._worker_task is None:
            return
        self._worker_task.cancel()
        try:
            await self._worker_task
        except asyncio.CancelledError:
            pass
        self._worker_task = None
        self._queue = None

    async def _worker_loop(self) -> None:
        assert self._queue is not None
        while True:
            kind, job_id, shot_id, seed = await self._queue.get()
            try:
                if kind == "job":
                    await asyncio.to_thread(self.run_job, job_id)
                elif kind == "shot" and shot_id is not None:
                    await asyncio.to_thread(self.run_shot, job_id, shot_id, seed=seed)
            except Exception as exc:
                with self._lock:
                    self._conn.execute(
                        "UPDATE jobs SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
                        (str(exc), _now(), job_id),
                    )
                    self._conn.commit()
            finally:
                self._queue.task_done()

    async def enqueue_job(self, job_id: str) -> None:
        if self._queue is None:
            await asyncio.to_thread(self.run_job, job_id)
            return
        await self._queue.put(("job", job_id, None, None))

    async def enqueue_shot(self, job_id: str, shot_id: str, seed: int | None = None) -> None:
        if self._queue is None:
            await asyncio.to_thread(self.run_shot, job_id, shot_id, seed=seed)
            return
        await self._queue.put(("shot", job_id, shot_id, seed))

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                raise KeyError(f"Job {job_id} not found")
            shot_rows = self._conn.execute(
                "SELECT * FROM shots WHERE job_id = ? ORDER BY idx ASC", (job_id,)
            ).fetchall()
            attempt_rows = self._conn.execute(
                "SELECT * FROM attempts WHERE job_id = ? ORDER BY created_at ASC", (job_id,)
            ).fetchall()

        board = json.loads(row["board_json"])
        shots_by_id = {s["id"]: s for s in board.get("shots", [])}
        shots: list[dict[str, Any]] = []
        done_count = 0
        for s in shot_rows:
            if s["status"] == "done":
                done_count += 1
            spec = shots_by_id.get(s["shot_id"], {})
            shots.append(
                {
                    "shot_id": s["shot_id"],
                    "idx": s["idx"],
                    "seconds": s["seconds"],
                    "contact_frame": s["contact_frame"],
                    "status": s["status"],
                    "prompt": s["prompt"],
                    "seed": s["seed"],
                    "spec": spec,  # Preserves v1 and any future v2 extra fields verbatim.
                    "keyframe_path": s["keyframe_path"],
                    "video_path": s["video_path"],
                    "stems": json.loads(s["stems_json"] or "{}"),
                    "error": s["error"],
                    "estimated_usd": s["estimated_usd"],
                    "cost_usd": s["cost_usd"],
                    "attempts": s["attempts"],
                    "updated_at": s["updated_at"],
                }
            )
        total = max(1, len(shots))
        return {
            "id": row["id"],
            "user_id": row["user_id"],
            "user_tier": row["user_tier"],
            "is_free": bool(row["is_free"]),
            "watermark": bool(row["watermark"]),
            "day_utc": row["day_utc"],
            "idea": row["idea"],
            "style": row["style"],
            "seconds": row["seconds"],
            "provider": row["provider"],
            "status": row["status"],
            "progress": round(done_count / total, 4),
            "shots_done": done_count,
            "shots_total": len(shots),
            "board": board,
            "shots": shots,
            "attempts": [dict(a) for a in attempt_rows],
            "final_video_path": row["final_video_path"],
            "transition": row["transition"],
            "error": row["error"],
            "estimated_usd": row["estimated_usd"],
            "cost_usd": row["cost_usd"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_jobs(self, user_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if user_id:
                rows = self._conn.execute(
                    "SELECT id FROM jobs WHERE user_id = ? ORDER BY created_at DESC", (user_id,)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT id FROM jobs ORDER BY created_at DESC"
                ).fetchall()
        return [self.get_job(r["id"]) for r in rows]
