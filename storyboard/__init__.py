"""Offline storyboard planning. No provider credentials or media inputs."""
import json
from collections.abc import Callable
from pathlib import Path

from jsonschema import Draft202012Validator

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
            start_pose=pose, end_pose=end,
            camera_move="Ease to a stop" if last else "Track right",
            lighting=f"{style} with amber rim light",
            effects=["Dust ring"] if impact else [],
            speaker="Lead" if i == 0 else None,
            voice_line="Here goes!" if i == 0 else None,
            contact_frame=seconds * 12 if impact else None,
        ))
        pose = end
    return shots


Generator = Callable[[str, str, tuple[int, ...]], list[dict]]


def generate(idea: str, seconds: int, style: str, *, generator: Generator = fake_generator) -> dict:
    """Assign identity and timing locally. A generator supplies creative fields only."""
    request = dict(idea=idea, seconds=seconds, style=style)
    _check(_REQUEST, request)
    # JSON Schema also accepts integer-valued floats. Keep the schedule integral.
    seconds = int(seconds)
    count = (seconds + 2) // 4
    base, extra = divmod(seconds, count)
    durations = tuple(base + (i < extra) for i in range(count))
    scenes = generator(idea, style, durations)
    if not isinstance(scenes, list) or len(scenes) != count:
        raise ValueError(f"Expected {count} shots")
    shots = []
    for i, (scene, length) in enumerate(zip(scenes, durations), 1):
        if not isinstance(scene, dict) or {"id", "seconds"}.intersection(scene):
            raise ValueError(f"Invalid creative fields for shot {i}")
        shots.append({**scene, "id": f"s{i:02d}", "seconds": length})
    board = dict(version=1, fps=24, shots=shots, **request)
    validate(board)
    return board
