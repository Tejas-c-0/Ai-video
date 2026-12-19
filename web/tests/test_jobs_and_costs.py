import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from web.backend.config import Settings
from web.backend.jobs import JobManager
from web.backend.limits import LimitError, UserContext
from web.backend.media_providers import ProviderAttemptError, VideoResult, fake_keyframe_provider
from storyboard import fake_generator


class JobsAndCostsTests(unittest.TestCase):
    def _make_manager(self, tmp: str, **overrides) -> JobManager:
        cfg = Settings.from_env(
            {
                "live": False,
                "data_dir": Path(tmp),
                "max_credits_per_user_usd": Decimal("1.00"),
                "free_videos_per_user_per_day": 1,
                "global_free_videos_per_day": 2,
                "free_video_max_seconds": 10,
                **overrides,
            }
        )
        return JobManager(cfg)

    def test_job_states_and_per_shot_retry_keeps_siblings(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = self._make_manager(tmp)
            try:
                user = UserContext(user_id="dev-a", verified=True, tier="paid")
                job = mgr.create_job(
                    user=user,
                    idea="A messenger blocks a wind blade on a misty pier",
                    seconds=12,
                    style="storm-cel",
                    provider="fake",
                )
                self.assertEqual(job["status"], "planned")
                self.assertTrue(all(s["status"] == "planned" for s in job["shots"]))

                done = mgr.run_job(job["id"])
                self.assertEqual(done["status"], "done")
                self.assertEqual(done["progress"], 1.0)
                s02_before = done["shots"][1]["video_path"]
                s02_attempts = done["shots"][1]["attempts"]

                mgr.edit_shot(job["id"], "s01", {"camera_move": "Aggressive dolly zoom"})
                after_edit = mgr.get_job(job["id"])
                self.assertEqual(after_edit["shots"][0]["status"], "planned")
                self.assertEqual(after_edit["shots"][1]["status"], "done")

                retried = mgr.run_shot(job["id"], "s01", seed=137)
                self.assertEqual(retried["status"], "done")
                self.assertEqual(retried["shots"][0]["attempts"], 2)
                self.assertEqual(retried["shots"][1]["video_path"], s02_before)
                self.assertEqual(retried["shots"][1]["attempts"], s02_attempts)
            finally:
                mgr.close()

    def test_failed_attempt_still_counts_real_cost(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = self._make_manager(tmp, live=True, max_credits_per_user_usd=Decimal("0.90"))
            try:
                user = UserContext(user_id="dev-b", verified=True, tier="paid")
                job = mgr.create_job(
                    user=user,
                    idea="Twin spears clash above glowing tram rails",
                    seconds=10,
                    style="ink-flash",
                    provider="h3",
                    generator=fake_generator,
                )

                def failing_video(**_kw):
                    raise ProviderAttemptError("Provider timeout after billing", cost_usd=Decimal("0.30"))

                def ok_video(*, shot, output_path: Path, **_kw):
                    output_path.write_bytes(b"fake-mp4")
                    return VideoResult(
                        path=output_path,
                        provider="h3",
                        model="minimax/h3/image-to-video",
                        mode="live",
                        estimated_usd=Decimal("0.30"),
                        cost_usd=Decimal("0.30"),
                        elapsed_s=0.1,
                        duration_s=float(shot["seconds"]),
                        fps=24,
                        stems={},
                    )

                with patch("web.backend.jobs.get_keyframe_provider", return_value=fake_keyframe_provider), \
                     patch("web.backend.jobs.get_video_provider", return_value=failing_video):
                    failed = mgr.run_shot(job["id"], "s01")
                self.assertEqual(failed["status"], "failed")
                self.assertEqual(Decimal(failed["cost_usd"]), Decimal("0.3000"))
                self.assertEqual(mgr.user_spent_usd("dev-b"), Decimal("0.3000"))

                # Retry succeeds and total cost accumulates BOTH failed + successful takes.
                with patch("web.backend.jobs.get_keyframe_provider", return_value=fake_keyframe_provider), \
                     patch("web.backend.jobs.get_video_provider", return_value=ok_video):
                    retried = mgr.run_shot(job["id"], "s01", seed=99)
                self.assertEqual(retried["shots"][0]["status"], "done")
                self.assertEqual(Decimal(retried["shots"][0]["cost_usd"]), Decimal("0.6000"))
                self.assertEqual(Decimal(retried["cost_usd"]), Decimal("0.6000"))
                self.assertEqual(len(retried["attempts"]), 2)

                # Another 4 s shot at $0.06/s = $0.24 fits ($0.84 <= $0.90), next fails credit cap.
                with patch("web.backend.jobs.get_keyframe_provider", return_value=fake_keyframe_provider), \
                     patch("web.backend.jobs.get_video_provider", return_value=ok_video):
                    mgr.run_shot(job["id"], "s02")
                self.assertEqual(mgr.user_spent_usd("dev-b"), Decimal("0.9000"))
                with self.assertRaises(LimitError):
                    mgr.run_shot(job["id"], "s03")
            finally:
                mgr.close()

    def test_free_tier_daily_and_global_caps_in_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = self._make_manager(tmp, free_videos_per_user_per_day=1, global_free_videos_per_day=2)
            try:
                u1 = UserContext(user_id="free1", verified=True, tier="free")
                u2 = UserContext(user_id="free2", verified=True, tier="free")
                u3 = UserContext(user_id="free3", verified=True, tier="free")
                j1 = mgr.create_job(user=u1, idea="Sky runner dashes", seconds=10, style="storm-cel", provider="fake")
                self.assertTrue(j1["is_free"])
                self.assertTrue(j1["watermark"])
                with self.assertRaises(LimitError):
                    mgr.create_job(user=u1, idea="Second try today", seconds=10, style="storm-cel", provider="fake")
                mgr.create_job(user=u2, idea="River leap duel", seconds=10, style="storm-cel", provider="fake")
                with self.assertRaises(LimitError) as ctx:
                    mgr.create_job(user=u3, idea="Third global free", seconds=10, style="storm-cel", provider="fake")
                self.assertEqual(ctx.exception.code, "free_daily_global_limit")
            finally:
                mgr.close()
