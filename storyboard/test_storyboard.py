import json
import unittest
from unittest.mock import Mock, patch

from storyboard import fake_generator, generate, validate


class StoryboardTests(unittest.TestCase):
    def test_all_lengths_offline(self):
        with patch("socket.socket", side_effect=AssertionError("Network access")):
            for seconds in range(10, 31):
                with self.subTest(seconds=seconds):
                    board = generate("A courier outruns dawn", seconds, "Ink anime")
                    validate(json.loads(json.dumps(board)))
                    self.assertEqual(sum(s["seconds"] for s in board["shots"]), seconds)
                    self.assertTrue(all(3 <= s["seconds"] <= 5 for s in board["shots"]))
                    self.assertEqual(board["fps"], 24)
                    self.assertEqual(board, generate(board["idea"], seconds, board["style"]))

    def test_injection(self):
        provider = Mock(wraps=fake_generator)
        board = generate("風を追う", 15, "Ink", generator=provider)
        provider.assert_called_once_with("風を追う", "Ink", (4, 4, 4, 3))
        self.assertEqual([s["id"] for s in board["shots"]], ["s01", "s02", "s03", "s04"])

    def test_invalid_requests_never_reach_generator(self):
        provider = Mock()
        for request in [(" ", 15, "ink"), ("a\nb", 15, "ink"), ("a", 9, "ink"),
                        ("a", 31, "ink"), ("a", 12.5, "ink"), ("a", 15, "")]:
            with self.assertRaises(ValueError):
                generate(*request, generator=provider)
        provider.assert_not_called()

    def test_malformed_generator_output(self):
        for result in [None, [], [{}] * 3, [{"seconds": 5}] * 3, [{"id": "s01"}] * 3]:
            with self.assertRaises(ValueError):
                generate("Race", 12, "Ink", generator=Mock(return_value=result))

    def test_contact_boundaries(self):
        board = generate("Race", 10, "Ink")
        shot = board["shots"][-1]
        for frame in (None, 0, 71):
            shot["contact_frame"] = frame
            validate(board)
        for frame in (72, -1, True, 1.1):
            shot["contact_frame"] = frame
            with self.assertRaises(ValueError):
                validate(board)

    def test_invalid_edits(self):
        for edit in [dict(id="s02"), dict(seconds=3), dict(voice_line=None),
                     dict(speaker=None), dict(camera_move=" "), dict(effects="fog"),
                     dict(extra=True), dict(end_pose=None)]:
            board = generate("Race", 12, "Ink")
            board["shots"][0].update(edit)
            with self.assertRaises(ValueError):
                validate(board)
