"""Offline storyboard planning. No provider credentials or media inputs."""
import json
import re

from collections.abc import Callable
from pathlib import Path

from jsonschema import Draft202012Validator

from .safety import check_fields, check_text

_SCHEMA = json.loads(Path(__file__).with_name("schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(_SCHEMA)
_BOARD = Draft202012Validator(_SCHEMA)
_REQUEST = Draft202012Validator({
    "$defs": _SCHEMA["$defs"],
    "type": "object",
    "properties": {k: _SCHEMA["properties"][k] for k in ("idea", "style", "seconds")},
})


def _check(validator, value):
    error = next(validator.iter_errors(value), None)
    if error:
        raise ValueError(f"{error.json_path} violates {error.validator}")


def validate(board: dict) -> None:
    """Check structure and cross-field constraints, including edited storyboards."""
    _check(_BOARD, board)
    if board["version"] == 2:
        check_fields(board)
        names = {c["name"] for c in board["characters"]}
        if len({n.strip().casefold() for n in names}) != len(board["characters"]):
            raise ValueError("Duplicate character name")
        for shot in board["shots"]:
            if not names.issuperset(shot["subject"]) or shot["speaker"] not in names | {None}:
                raise ValueError("Unknown subject or speaker")
            if re.search(r"[.!?。！？]+[\s]*[^.!?。！？\s]", shot["action"]):
                raise ValueError("Use one sentence for the action")
    seen = set()
    total = 0
    for shot in board["shots"]:
        key = shot["id"]
        if key in seen:
            raise ValueError(f"Duplicate shot ID {key}")
        seen.add(key)
        frame = shot["contact_frame"]
        if frame is not None and frame >= shot["seconds"] * board["fps"]:
            raise ValueError(f"{key} contact_frame outside the shot")
        if (shot["speaker"] is None) != (shot["voice_line"] is None):
            raise ValueError(f"{key} needs both speaker and voice_line or neither")
        total += shot["seconds"]
    if total != board["seconds"]:
        raise ValueError("Shot durations must sum to the requested length")


def fake_generator(idea: str, style: str, durations: tuple[int, ...]) -> list[dict]:
    """Deterministic timing fixture. Uses a fixed action motif for every idea."""
    pose = f"{idea} — the lead crouches at screen left."
    shots = []
    for i, seconds in enumerate(durations):
        last = i == len(durations) - 1
        impact = i == len(durations) // 2
        end = ("The lead lands and steadies at screen right." if last else
               f"The lead moves right, clearing marker {i + 1}.")
        shots.append(dict(
            subject=["Tavi"], setting="A wind farm above a sea of clouds",
            action=("Tavi strikes the landing pad with a boot." if impact else
                    "Tavi slows to a stop." if last else "Tavi leaps between turbines."),
            start_pose=pose, end_pose=end,
            camera_move="Ease to a stop" if last else "Track right",
            lighting=f"{style} with amber rim light",
            effects=["Dust ring"] if impact else [],
            speaker="Tavi" if i == 0 else None,
            voice_line="Here goes!" if i == 0 else None,
            contact_frame=seconds * 12 if impact else None,
        ))
        pose = end
    return shots


Generator = Callable[[str, str, tuple[int, ...]], list[dict] | dict]


def generate(idea: str, seconds: int, style: str, *, generator: Generator = fake_generator) -> dict:
    """Assign identity and timing locally. A generator supplies creative fields only."""
    request = dict(idea=idea, seconds=seconds, style=style)
    _check(_REQUEST, request)
    check_text(idea)
    check_text(style)
    # JSON Schema also accepts integer-valued floats. Keep the schedule integral.
    seconds = int(seconds)
    count = (seconds + 2) // 4
    base, extra = divmod(seconds, count)
    durations = tuple(base + (i < extra) for i in range(count))
    scenes = generator(idea, style, durations)
    return _assemble(request, durations, scenes)


def _assemble(request, durations, scenes):
    count = len(durations)
    cast = {}
    if isinstance(scenes, dict):
        if set(scenes) != {"characters", "shots"}:
            raise ValueError("Expected only characters and shots")
        cast = {"characters": scenes["characters"]}
        scenes = scenes["shots"]
    elif isinstance(scenes, list) and scenes and isinstance(scenes[0], dict) and "subject" in scenes[0]:
        # The offline fixture keeps the original list-returning callback signature.
        cast = {"characters": [dict(name="Tavi", look="copper curls and a crescent birthmark",
                                    outfit="indigo flight jacket", weapon_or_power="wind boots")]}
    if not isinstance(scenes, list) or len(scenes) != count:
        raise ValueError(f"Expected {count} shots")
    shots = []
    for i, (scene, length) in enumerate(zip(scenes, durations), 1):
        if not isinstance(scene, dict) or {"id", "seconds"}.intersection(scene):
            raise ValueError(f"Invalid creative fields for shot {i}")
        shots.append({**scene, "id": f"s{i:02d}", "seconds": length})
    board = dict(version=2 if cast else 1, fps=24, shots=shots, **request, **cast)
    validate(board)
    if not cast:
        check_fields(shots)
    return board
