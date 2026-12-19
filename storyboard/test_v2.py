import json
import os
import unittest
from unittest.mock import patch

from storyboard import generate, validate
from storyboard.claude_generator import claude_generator
from storyboard.prompts import keyframe_prompt, video_prompt
from storyboard.safety import check_text


def fixture():
    return generate("A courier races the dawn", 12, "Ink anime")


def creative():
    board = fixture()
    for shot in board["shots"]:
        del shot["id"], shot["seconds"]
    return {"characters": board["characters"], "shots": board["shots"]}


class Boards(unittest.TestCase):
    def test_legacy(self):
        def legacy(*args):
            shots = creative()["shots"]
            for s in shots:
                for field in ("subject", "setting", "action"):
                    del s[field]
            return shots
        board = generate("Race", 12, "Ink", generator=legacy)
        self.assertEqual(board["version"], 1)
        validate(board)
        board["shots"][0]["subject"] = ["Tavi"]
        with self.assertRaises(ValueError):
            validate(board)

    def test_prompts(self):
        board = fixture()
        self.assertEqual(board["version"], 2)
        other = dict(board["characters"][0], name="Rell", look="silver freckles")
        board["characters"].append(other)
        board["shots"][1]["subject"].append("Rell")
        for shot in board["shots"]:
            for build in (keyframe_prompt, video_prompt):
                prompt = build(board, shot)
                self.assertEqual([line.split(":")[0] for line in prompt.splitlines()],
                                 ["Subject", "Action", "Camera", "Lighting", "Style", "Effects"])
                for c in board["characters"]:
                    self.assertEqual(c["look"] in prompt, c["name"] in shot["subject"])
                self.assertIn(shot["setting"], prompt)
                self.assertIn(shot["action"], prompt)
                if shot["contact_frame"] is not None:
                    self.assertIn("frame 48", prompt.splitlines()[1])
            self.assertNotEqual(keyframe_prompt(board, shot), video_prompt(board, shot))

    def test_edits(self):
        for edit in [dict(subject=[]), dict(subject=["Unknown"]), dict(setting=" "),
                     dict(action="Leap. Land."), dict(speaker="Unknown"), dict(action="Meet Goku.")]:
            b = fixture()
            b["shots"][0].update(edit)
            with self.assertRaises(ValueError):
                validate(b)
        b = fixture()
        b["characters"].append(dict(b["characters"][0], name="tavi"))
        with self.assertRaises(ValueError):
            validate(b)

    def test_names(self):
        for text in ["A fight with ＧＯＫＵ", "Spider-Man vs Batman", "Naruto's race",
                     "Taylor Swift!", "Solo_Leveling", "Elon\u200b Musk", "Sung Jin-Woo",
                     "One Piece", "STAR WARS", "Pikáchu", "Virat Kohli"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                check_text(text)
        for text in ["A swift runner", "A batmanor sign", "One piece of amber",
                     "The hero feels pain", "A star warsong", "Tavi jumps across the canyon"]:
            self.assertIsNone(check_text(text))


@patch("storyboard.claude_generator.HTTPSConnection")
class Claude(unittest.TestCase):
    env = dict(LIVE="1", ANTHROPIC_API_KEY="unit-test", ANTHROPIC_MODEL="fixture-model")

    def respond(self, http, text):
        response = http.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(dict(
            stop_reason="end_turn", content=[dict(type="text", text=text)]))
        with patch.dict(os.environ, self.env, clear=True):
            return generate("Race", 12, "Ink", generator=claude_generator)

    def test_no_live(self, http):
        for field in self.env:
            with patch.dict(os.environ, {**self.env, field: ""}, clear=True):
                with self.assertRaises(RuntimeError):
                    claude_generator("Race", "Ink", (4, 4, 4))
        with patch.dict(os.environ, self.env, clear=True):
            fixture()
            with self.assertRaises(ValueError):
                generate("Draw Naruto", 12, "Ink", generator=claude_generator)
        http.assert_not_called()

    def test_success(self, http):
        board = self.respond(http, json.dumps(creative()))
        self.assertEqual(board["shots"][1]["id"], "s02")
        method, path, body, headers = http.return_value.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/messages"))
        self.assertEqual(json.loads(body)["model"], self.env["ANTHROPIC_MODEL"])
        self.assertNotIn(self.env["ANTHROPIC_API_KEY"], body)
        self.assertEqual(headers["x-api-key"], self.env["ANTHROPIC_API_KEY"])

    def test_bad_responses(self, http):
        extra = creative()
        extra["shots"][0]["id"] = "s99"
        short = creative()
        short["shots"].pop()
        unsafe = creative()
        unsafe["characters"][0]["look"] = "like Tom Cruise"
        for raw in ["{bad", "[]", json.dumps(extra), json.dumps(short), json.dumps(unsafe)]:
            with self.subTest(response=raw[:20]), self.assertRaises(ValueError):
                self.respond(http, raw)
