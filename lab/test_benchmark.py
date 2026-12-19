import unittest
from unittest.mock import patch
from benchmark import CRITERIA, finish, summary
from build_review import render
from lab import ROOT, prompt
from providers import Fal, MODELS


def plan(model="h3"):
    return Fal(model).generate("clash", ROOT / "bridge.png", 42)


def review(score=5):
    return dict(shot="clash", prompt=prompt("clash"), takes=[
        dict(file="test.mp4", reject=False, scores=dict.fromkeys(CRITERIA, score))])


class Benchmark(unittest.TestCase):
    def test_offline(self):
        with patch("socket.socket", side_effect=AssertionError):
            for model in MODELS:
                p = plan(model)
                self.assertEqual(p["status"], "planned")
                self.assertEqual(p["seed"], 42 if model in ("wan3", "h3", "h3-max") else None)
                self.assertIsNone(p["cost_usd"])
                self.assertEqual(len(p["input_sha256"]), 64)
                with self.assertRaises(ValueError):
                    summary([p])

    def test_cost(self):
        failed = finish(plan(), ".30", "timeout")
        rejected = finish(plan(), ".30", "anatomy", review(3), fps=24, duration=5)
        accepted = finish(plan(), ".30", review=review(), fps=24, duration=5)
        self.assertIsNone(summary([failed, rejected])[0]["usd_per_usable_s"])
        self.assertEqual(str(summary([failed, rejected, accepted])[0]["usd_per_usable_s"]), "0.18")
        with self.assertRaises(ValueError):
            summary([failed, failed])

    def test_invalid(self):
        for cost in ("NaN", "-1", "inf"):
            with self.assertRaises(ValueError):
                finish(plan(), cost, "failed")
        for r in [review(3), review(6), dict(review(), shot="hold")]:
            with self.assertRaises(ValueError):
                finish(plan(), "0", review=r, fps=24, duration=5)

    def test_page(self):
        page = (ROOT / "Review.html").read_text(encoding="utf-8")
        self.assertEqual(page, render(page))
        self.assertTrue(all(k in page for k in CRITERIA))
