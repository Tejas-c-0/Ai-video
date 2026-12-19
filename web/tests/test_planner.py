import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from web.backend.config import Settings
from web.backend.planner import (
    SafetyViolationError,
    apply_shot_edit,
    format_shot_prompt,
    plan_storyboard,
)


def _settings(tmp: str) -> Settings:
    return Settings.from_env({"live": False, "data_dir": Path(tmp)})


class PlannerTests(unittest.TestCase):
    def test_dry_run_reuses_storyboard_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("socket.socket", side_effect=AssertionError("Network access")):
                board = plan_storyboard(
                    idea="A lantern courier vaults across wet rooftops",
                    seconds=15,
                    style="storm-cel",
                    settings=_settings(tmp),
                )
        self.assertEqual(board["version"], 1)
        self.assertEqual(board["fps"], 24)
        self.assertEqual(sum(s["seconds"] for s in board["shots"]), 15)
        self.assertEqual([s["id"] for s in board["shots"]], ["s01", "s02", "s03", "s04"])

    def test_model_returning_ip_is_blocked(self):
        def bad_gen(_idea, _style, durations):
            return [
                dict(
                    start_pose="Goku charges forward",
                    end_pose="Stops",
                    camera_move="Pan",
                    lighting="Dawn",
                    effects=[],
                    speaker=None,
                    voice_line=None,
                    contact_frame=None,
                )
                for _ in durations
            ]

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SafetyViolationError):
                plan_storyboard(
                    idea="Original sky duel",
                    seconds=10,
                    style="ink-flash",
                    settings=_settings(tmp),
                    generator=bad_gen,
                )

    def test_malformed_model_output_rejected_by_storyboard_validator(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                plan_storyboard(
                    idea="Original duel",
                    seconds=12,
                    style="ink-flash",
                    settings=_settings(tmp),
                    generator=lambda *_: [{"start_pose": "Missing fields"}] * 3,
                )

    def test_shot_edit_validation_and_safety(self):
        with tempfile.TemporaryDirectory() as tmp:
            board = plan_storyboard(
                idea="Original duel", seconds=12, style="storm-cel", settings=_settings(tmp)
            )
        edited = apply_shot_edit(board, "s01", {"camera_move": "Low whip pan left"})
        self.assertEqual(edited["shots"][0]["camera_move"], "Low whip pan left")

        with self.assertRaises(ValueError):
            apply_shot_edit(board, "s01", {"contact_frame": 999})
        with self.assertRaises(ValueError):
            apply_shot_edit(board, "s01", {"seconds": 5})
        with self.assertRaises(SafetyViolationError):
            apply_shot_edit(board, "s01", {"voice_line": "Stop Batman!"})

    def test_prompt_formatting_tolerates_future_v2_fields(self):
        board = {
            "version": 2,
            "style": "Storm Cel",
            "setting": "Flooded clocktower plaza",
            "characters": "Red-scarf sprinter vs brass-halberd warden",
            "shots": [],
        }
        shot = {
            "id": "s01",
            "seconds": 4,
            "subject": "Red-scarf sprinter",
            "action": "Slides beneath horizontal sweep",
            "start_pose": "Low crouch left",
            "end_pose": "Rising slash right",
            "camera_move": "Fast track right",
            "lighting": "Cyan lightning rim",
            "effects": ["Rain spray"],
            "contact_frame": 48,
        }
        prompt = format_shot_prompt(shot, board)
        self.assertIn("Flooded clocktower plaza", prompt)
        self.assertIn("Red-scarf sprinter", prompt)
        self.assertIn("Slides beneath horizontal sweep", prompt)
        self.assertIn("frame 48", prompt)
