import unittest
from decimal import Decimal

from web.backend.limits import (
    LimitError,
    RateLimiter,
    UserContext,
    enforce_credit_limit,
    enforce_free_tier_rules,
)
from web.backend.safety import check_board, check_shot_fields, check_text


class SafetyAndLimitsTests(unittest.TestCase):
    def test_original_idea_allowed(self):
        res = check_text("Two sky-couriers clash swords across a rain-soaked suspension bridge at dawn.")
        self.assertTrue(res.ok)
        self.assertIsNone(res.reason)

    def test_copyrighted_ip_blocked_with_rewrite(self):
        res = check_text("Naruto fights Gojo on a rooftop")
        self.assertFalse(res.ok)
        self.assertIn("copyrighted_ip", res.categories)
        self.assertTrue(res.suggested_rewrite)
        self.assertNotIn("naruto", res.suggested_rewrite.lower())
        self.assertNotIn("gojo", res.suggested_rewrite.lower())

    def test_real_person_blocked(self):
        res = check_text("Keanu Reeves jumps over a neon freeway")
        self.assertFalse(res.ok)
        self.assertIn("real_person", res.categories)
        self.assertTrue(res.suggested_rewrite)

    def test_model_output_and_v2_fields_scanned(self):
        board = {
            "version": 2,
            "idea": "Original duel",
            "style": "Ink Flash",
            "seconds": 10,
            "fps": 24,
            "characters": ["Original hero", "Sung Jinwoo"],
            "shots": [{"id": "s01", "seconds": 5, "start_pose": "Ready", "action": "Slash"}],
        }
        res = check_board(board)
        self.assertFalse(res.ok)
        self.assertIn("characters", res.reason)

    def test_shot_edit_scanned(self):
        res = check_shot_fields({"voice_line": "Time for Kamehameha!"})
        self.assertFalse(res.ok)
        self.assertTrue(check_shot_fields({"voice_line": "Hold your ground!"}).ok)

    def test_free_tier_rules(self):
        unverified = UserContext(user_id="u1", verified=False, tier="free")
        with self.assertRaises(LimitError) as ctx:
            enforce_free_tier_rules(
                user=unverified, seconds=10, max_free_seconds=10,
                user_free_today=0, global_free_today=0,
                free_per_user_per_day=1, global_free_per_day=5,
            )
        self.assertEqual(ctx.exception.code, "account_unverified")

        verified = UserContext(user_id="u1", verified=True, tier="free")
        self.assertTrue(
            enforce_free_tier_rules(
                user=verified, seconds=10, max_free_seconds=10,
                user_free_today=0, global_free_today=0,
                free_per_user_per_day=1, global_free_per_day=5,
            )
        )
        with self.assertRaises(LimitError) as ctx:
            enforce_free_tier_rules(
                user=verified, seconds=15, max_free_seconds=10,
                user_free_today=0, global_free_today=0,
                free_per_user_per_day=1, global_free_per_day=5,
            )
        self.assertEqual(ctx.exception.code, "free_duration_exceeded")

        with self.assertRaises(LimitError) as ctx:
            enforce_free_tier_rules(
                user=verified, seconds=10, max_free_seconds=10,
                user_free_today=1, global_free_today=1,
                free_per_user_per_day=1, global_free_per_day=5,
            )
        self.assertEqual(ctx.exception.code, "free_daily_user_limit")

        with self.assertRaises(LimitError) as ctx:
            enforce_free_tier_rules(
                user=verified, seconds=10, max_free_seconds=10,
                user_free_today=0, global_free_today=5,
                free_per_user_per_day=1, global_free_per_day=5,
            )
        self.assertEqual(ctx.exception.code, "free_daily_global_limit")

    def test_credit_limit_and_rate_limiter(self):
        with self.assertRaises(LimitError) as ctx:
            enforce_credit_limit(
                spent_usd=Decimal("4.80"),
                estimated_usd=Decimal("0.30"),
                max_credits_usd=Decimal("5.00"),
            )
        self.assertEqual(ctx.exception.code, "credit_limit_exceeded")

        now = [100.0]
        limiter = RateLimiter(max_per_minute=2, clock=lambda: now[0])
        limiter.check_and_record("dev")
        limiter.check_and_record("dev")
        with self.assertRaises(LimitError) as ctx:
            limiter.check_and_record("dev")
        self.assertEqual(ctx.exception.code, "rate_limited")
        now[0] += 61.0
        limiter.check_and_record("dev")
