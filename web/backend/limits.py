"""Rate limiting, credit caps, and free-tier quotas (MVP-only local store).

SECURITY NOTE: Real authentication and verified account identity are REQUIRED
before any public launch. For local development, requests fall back to a
single dev user configured via DEV_DEFAULT_USER_ID.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

Tier = Literal["free", "paid"]


@dataclass(frozen=True)
class UserContext:
    user_id: str
    verified: bool = True
    tier: Tier = "paid"


class LimitError(Exception):
    """Raised when a rate limit, credit cap, or free-tier quota is exceeded."""

    def __init__(self, code: str, message: str, status_code: int = 429) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class RateLimiter:
    """Thread-safe in-process sliding-window rate limiter (per user, 60 s window).

    MVP-only: move to Redis or an API gateway before running multiple workers.
    """

    def __init__(self, max_per_minute: int, clock=time.monotonic) -> None:
        self.max_per_minute = max_per_minute
        self._clock = clock
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = {}

    def check_and_record(self, user_id: str) -> None:
        if self.max_per_minute <= 0:
            return
        now = self._clock()
        cutoff = now - 60.0
        with self._lock:
            bucket = self._events.setdefault(user_id, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_per_minute:
                raise LimitError(
                    "rate_limited",
                    f"Rate limit exceeded ({self.max_per_minute} requests per minute).",
                    status_code=429,
                )
            bucket.append(now)


def utc_day(ts: float | None = None) -> str:
    dt = datetime.fromtimestamp(time.time() if ts is None else ts, tz=timezone.utc)
    return dt.strftime("%Y-%m-%d")


def enforce_free_tier_rules(
    *,
    user: UserContext,
    seconds: int,
    max_free_seconds: int,
    user_free_today: int,
    global_free_today: int,
    free_per_user_per_day: int,
    global_free_per_day: int,
) -> bool:
    """Return True if the job is a watermarked free-tier video, else False.

    Raises LimitError when a free-tier request violates account verification,
    maximum duration, per-user daily cap, or global daily cap.
    """
    if user.tier != "free":
        return False
    if not user.verified:
        raise LimitError(
            "account_unverified",
            "Free tier requires a verified account before generating video.",
            status_code=403,
        )
    if seconds > max_free_seconds:
        raise LimitError(
            "free_duration_exceeded",
            f"Free tier videos are limited to {max_free_seconds} seconds (requested {seconds}s).",
            status_code=400,
        )
    if user_free_today >= free_per_user_per_day:
        raise LimitError(
            "free_daily_user_limit",
            f"Free tier limit reached ({free_per_user_per_day} video per day per verified account).",
            status_code=429,
        )
    if global_free_today >= global_free_per_day:
        raise LimitError(
            "free_daily_global_limit",
            f"Global daily free-tier cap reached ({global_free_per_day} videos/day). Try again tomorrow.",
            status_code=429,
        )
    return True


def enforce_credit_limit(
    *,
    spent_usd: Decimal,
    estimated_usd: Decimal,
    max_credits_usd: Decimal,
) -> None:
    """Block spending that would push a user above MAX_CREDITS_PER_USER_USD."""
    if spent_usd + estimated_usd > max_credits_usd:
        remaining = max(Decimal("0.00"), max_credits_usd - spent_usd)
        raise LimitError(
            "credit_limit_exceeded",
            f"Insufficient credits: estimated ${estimated_usd} exceeds remaining ${remaining} "
            f"(limit ${max_credits_usd}).",
            status_code=402,
        )
