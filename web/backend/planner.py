"""Storyboard planner wrapper that reuses ASTRA's storyboard/ contract directly.

Do NOT define a second storyboard schema here. Validation and shot timing live
in storyboard/. Code here is tolerant of optional future v2 fields (such as
characters, subject, setting, action) via .get() lookups.
"""
from __future__ import annotations

import copy
import json
import re
from typing import Any, Callable

import httpx

from .config import Settings, ensure_repo_imports
from .safety import SafetyResult, check_board, check_shot_fields, check_text

ensure_repo_imports()
from storyboard import fake_generator, generate, validate  # noqa: E402


class SafetyViolationError(ValueError):
    """Raised when user input, an edit, or model output fails safety filtering."""

    def __init__(self, result: SafetyResult) -> None:
        super().__init__(result.reason or "Safety filter blocked request.")
        self.result = result


STYLES: tuple[dict[str, str], ...] = (
    {
        "id": "storm-cel",
        "name": "Storm Cel",
        "prompt": "Hand-drawn twilight cel animation, wet reflections, cyan and ochre rim light",
    },
    {
        "id": "ink-flash",
        "name": "Ink Flash",
        "prompt": "High-contrast sumi ink action cuts, crisp impact frames, stark white flashes",
    },
    {
        "id": "midnight-neon",
        "name": "Midnight Neon",
        "prompt": "Deep indigo night city anime, sharp electric edge highlights, rain streaks",
    },
    {
        "id": "dawn-painted",
        "name": "Dawn Painted",
        "prompt": "Painterly wide anime backgrounds, warm horizon bloom, crisp character linework",
    },
)

STYLE_BY_ID = {s["id"]: s for s in STYLES}


def resolve_style_label(style: str) -> str:
    """Accept either a style preset ID or a custom single-line style name."""
    cleaned = (style or "").strip()
    if cleaned in STYLE_BY_ID:
        return STYLE_BY_ID[cleaned]["name"]
    return cleaned


def _extract_json_array(text: str) -> list[dict[str, Any]]:
    """Extract a JSON list of shot dicts from an Anthropic response."""
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(\[.*\])\s*```", stripped, re.DOTALL)
    if fence:
        stripped = fence.group(1)
    start = stripped.find("[")
    end = stripped.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Model response did not contain a JSON array of shots.")
    parsed = json.loads(stripped[start : end + 1])
    if not isinstance(parsed, list):
        raise ValueError("Model response JSON must be a list of shots.")
    return parsed


def make_anthropic_generator(settings: Settings) -> Callable[[str, str, tuple[int, ...]], list[dict[str, Any]]]:
    """Return a storyboard.generate() callback backed by the Anthropic Messages API."""
    if not settings.anthropic_api_key:
        raise ValueError("ANTHROPIC_API_KEY is required when LIVE=1.")
    if not settings.anthropic_model:
        raise ValueError("ANTHROPIC_MODEL is required when LIVE=1.")

    def _call(idea: str, style: str, durations: tuple[int, ...]) -> list[dict[str, Any]]:
        count = len(durations)
        system = (
            "You are an anime action storyboard planner for ASTRA. "
            "Create 100% ORIGINAL characters, settings, choreography, and dialogue. "
            "Never reference existing anime/game/movie characters, franchises, or real people. "
            f"Return ONLY a JSON array of exactly {count} shot objects. "
            "Each object must contain only these keys: "
            "start_pose, end_pose, camera_move, lighting, effects (list of short strings), "
            "speaker (string or null), voice_line (string or null; paired with speaker), "
            "contact_frame (integer 0..seconds*24-1 or null). "
            "Do NOT include id or seconds. All strings must be single-line (no newlines)."
        )
        user_msg = (
            f"Idea: {idea}\n"
            f"Style: {style}\n"
            f"Ordered shot durations in seconds (24 fps): {list(durations)}\n"
            "Make the action fast, readable, and continuous with clear screen direction."
        )
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.anthropic_model,
                    "max_tokens": 2048,
                    "system": system,
                    "messages": [{"role": "user", "content": user_msg}],
                },
            )
            resp.raise_for_status()
            payload = resp.json()
        blocks = payload.get("content") or []
        raw_text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        return _extract_json_array(raw_text)

    return _call


def plan_storyboard(
    *,
    idea: str,
    seconds: int,
    style: str,
    settings: Settings,
    generator: Callable[[str, str, tuple[int, ...]], list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Validate user inputs, plan via storyboard.generate(), and filter model output."""
    idea_check = check_text(idea)
    if not idea_check.ok:
        raise SafetyViolationError(idea_check)
    style_label = resolve_style_label(style)
    style_check = check_text(style_label)
    if not style_check.ok:
        raise SafetyViolationError(style_check)

    if generator is not None:
        chosen_gen = generator
    elif settings.live:
        chosen_gen = make_anthropic_generator(settings)
    else:
        chosen_gen = fake_generator

    board = generate(idea.strip(), seconds, style_label, generator=chosen_gen)

    # Always run safety filtering over everything the generator returned.
    board_check = check_board(board)
    if not board_check.ok:
        raise SafetyViolationError(board_check)

    return board


def apply_shot_edit(
    board: dict[str, Any],
    shot_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    """Safety-check and validate an edit to a single shot without altering IDs or durations."""
    if not updates:
        return copy.deepcopy(board)
    forbidden = {"id", "seconds"} & set(updates.keys())
    if forbidden:
        raise ValueError(f"Cannot modify fixed timing/identity fields: {sorted(forbidden)}")

    edit_check = check_shot_fields(updates)
    if not edit_check.ok:
        raise SafetyViolationError(edit_check)

    updated = copy.deepcopy(board)
    target = next((s for s in updated.get("shots", []) if s.get("id") == shot_id), None)
    if target is None:
        raise KeyError(f"Shot {shot_id} not found")
    target.update(updates)

    # Validate v1 boards strictly through storyboard.validate().
    # Tolerate future v2 boards if ASTRA bumps version > 1.
    if updated.get("version", 1) == 1:
        validate(updated)

    post_check = check_board(updated)
    if not post_check.ok:
        raise SafetyViolationError(post_check)
    return updated


def format_shot_prompt(shot: dict[str, Any], board: dict[str, Any]) -> str:
    """Build an image-to-video prompt from a shot dict (tolerant of future v2 fields)."""
    parts: list[str] = [f"Original anime action shot ({board.get('style', 'Anime')})."]
    # Optional v2 fields (ignored gracefully when absent in v1)
    if board.get("setting"):
        parts.append(f"Setting: {board['setting']}.")
    if shot.get("setting"):
        parts.append(f"Setting: {shot['setting']}.")
    if board.get("characters"):
        parts.append(f"Characters: {board['characters']}.")
    if shot.get("subject"):
        parts.append(f"Subject: {shot['subject']}.")
    if shot.get("action"):
        parts.append(f"Action: {shot['action']}.")
    # Core v1 fields
    if shot.get("start_pose"):
        parts.append(f"Start: {shot['start_pose']}")
    if shot.get("end_pose"):
        parts.append(f"End: {shot['end_pose']}")
    if shot.get("camera_move"):
        parts.append(f"Camera: {shot['camera_move']}.")
    if shot.get("lighting"):
        parts.append(f"Lighting: {shot['lighting']}.")
    effects = shot.get("effects") or []
    if effects:
        parts.append(f"Effects: {', '.join(str(e) for e in effects)}.")
    if shot.get("contact_frame") is not None:
        parts.append(f"Single clear contact around frame {shot['contact_frame']} (24 fps).")
    parts.append("No text, watermarks, extra limbs, or copyrighted characters.")
    return " ".join(parts)
