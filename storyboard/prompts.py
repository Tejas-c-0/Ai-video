"""Prompt builders for validated, editable v2 shots."""
from . import validate
from .safety import check_text


def _build(board, shot, video):
    validate(board)
    if board["version"] != 2 or shot not in board["shots"]:
        raise ValueError("Select a shot from this v2 board")
    cast = {c["name"]: c for c in board["characters"]}
    subjects = []
    for name in shot["subject"]:
        c = cast[name]
        subjects.append(f"{name} ({c['look']}, {c['outfit']}, {c['weapon_or_power']})")
    action = shot["action"]
    frame = shot["contact_frame"]
    if frame is not None:
        action += f" Contact at local frame {frame} ({frame / board['fps']:.3f}s)."
    if video:
        action += f" Over {shot['seconds']}s move from {shot['start_pose']} to {shot['end_pose']}"
    else:
        action += f" Draw only the starting pose for this action — {shot['start_pose']}"
    fields = [
        ("Subject", " and ".join(subjects) + " in " + shot["setting"]),
        ("Action", action),
        ("Camera", shot["camera_move"]),
        ("Lighting", shot["lighting"]),
        ("Style", board["style"]),
        ("Effects", ", ".join(shot["effects"]) or "none"),
    ]
    result = "\n".join(f"{key}: {value}" for key, value in fields)
    check_text(result)
    return result


def keyframe_prompt(board, shot):
    return _build(board, shot, False)


def video_prompt(board, shot):
    return _build(board, shot, True)
