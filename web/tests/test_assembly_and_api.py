import re
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from web.backend.config import Settings
from web.backend.main import create_app


def _probe_media(ffmpeg_bin: str, mp4_path: Path) -> dict:
    proc = subprocess.run(
        [ffmpeg_bin, "-hide_banner", "-i", str(mp4_path)],
        capture_output=True,
        text=True,
    )
    info = proc.stderr
    m_dur = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info)
    duration_s = (
        int(m_dur.group(1)) * 3600 + int(m_dur.group(2)) * 60 + float(m_dur.group(3))
        if m_dur
        else 0.0
    )
    return {
        "duration_s": duration_s,
        "has_video": "Video: h264" in info,
        "has_audio": "Audio: aac" in info,
        "raw": info,
    }


def _block_external_connect(self, address):
    # Allow only loopback sockets required internally by Windows asyncio self-pipe.
    host = address[0] if isinstance(address, tuple) and address else ""
    if host in ("127.0.0.1", "::1", "localhost"):
        return _ORIG_CONNECT(self, address)
    raise AssertionError(f"External network connection attempted to {address!r} while LIVE=0")


_ORIG_CONNECT = socket.socket.connect
_ORIG_HTTPX_SEND = httpx.Client.send


def _block_external_httpx(self, request, *args, **kwargs):
    # Allow FastAPI TestClient's in-memory ASGI host ("testserver"); block every real host.
    if request.url.host == "testserver":
        return _ORIG_HTTPX_SEND(self, request, *args, **kwargs)
    raise AssertionError(f"External HTTP request attempted to {request.url} while LIVE=0")


class AssemblyAndApiTests(unittest.TestCase):
    def test_zero_network_end_to_end_dry_run_and_assembly(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Settings.from_env({"live": False, "data_dir": Path(tmp)})
            self.assertIsNotNone(cfg.ffmpeg_bin, "ffmpeg (via imageio-ffmpeg) must be available")
            app = create_app(cfg, enable_worker=False)

            with patch.object(socket.socket, "connect", _block_external_connect), \
                 patch("socket.create_connection", side_effect=AssertionError("External socket.create_connection")), \
                 patch.object(httpx.Client, "send", _block_external_httpx), \
                 patch("httpx.AsyncClient.send", side_effect=AssertionError("httpx.AsyncClient.send called while LIVE=0")), \
                 patch("urllib.request.urlopen", side_effect=AssertionError("urllib called while LIVE=0")):
                with TestClient(app) as client:
                    # Health & catalogs
                    h = client.get("/api/health")
                    self.assertEqual(h.status_code, 200)
                    self.assertEqual(h.json()["mode"], "dry_run")
                    self.assertTrue(h.json()["ffmpeg_available"])

                    provs = client.get("/api/providers").json()
                    self.assertIn("h3", [p["id"] for p in provs["video"]])
                    self.assertIn("wan3", [p["id"] for p in provs["video"]])
                    self.assertEqual(provs["keyframe"][0]["id"], "fake")

                    # Safety filter blocks copyrighted request
                    bad = client.post(
                        "/api/jobs",
                        json={"idea": "Naruto vs Sasuke on a bridge", "seconds": 10, "style": "storm-cel"},
                    )
                    self.assertEqual(bad.status_code, 400)
                    self.assertEqual(bad.json()["detail"]["code"], "safety_blocked")

                    # Create & run 10 s free-tier job (watermarked) with h3 dry-run pricing
                    created = client.post(
                        "/api/jobs",
                        headers={"X-Astra-User": "tester1", "X-Astra-Tier": "free", "X-Astra-Verified": "true"},
                        json={
                            "idea": "Two couriers cross blades over glowing canal mist",
                            "seconds": 10,
                            "style": "storm-cel",
                            "provider": "h3",
                            "run_sync": True,
                        },
                    )
                    self.assertEqual(created.status_code, 201, created.text)
                    job = created.json()
                    jid = job["id"]
                    self.assertEqual(job["status"], "done")
                    self.assertTrue(job["is_free"])
                    self.assertTrue(job["watermark"])
                    self.assertEqual(job["cost_usd"], "0.0000")
                    self.assertEqual(job["estimated_usd"], "0.6000")

                    # PATCH safety check
                    bad_edit = client.patch(
                        f"/api/jobs/{jid}/shots/s01",
                        json={"voice_line": "Call Iron Man!"},
                    )
                    self.assertEqual(bad_edit.status_code, 400)

                    # Assemble with hard cuts (and watermark because free tier)
                    asm_cut = client.post(f"/api/jobs/{jid}/assemble", json={"transition": "cut"})
                    self.assertEqual(asm_cut.status_code, 200, asm_cut.text)
                    self.assertTrue(asm_cut.json()["assembly"]["watermark"])
                    dl = client.get(f"/api/jobs/{jid}/final.mp4")
                    self.assertEqual(dl.status_code, 200)
                    self.assertGreater(len(dl.content), 1000)

                    cut_file = Path(tmp) / "jobs" / jid / "final.mp4"
                    probe_cut = _probe_media(cfg.ffmpeg_bin, cut_file)
                    self.assertTrue(probe_cut["has_video"], probe_cut["raw"])
                    self.assertTrue(probe_cut["has_audio"], probe_cut["raw"])
                    self.assertAlmostEqual(probe_cut["duration_s"], 10.0, delta=0.35)

                    # Assemble with fade transitions
                    asm_fade = client.post(f"/api/jobs/{jid}/assemble", json={"transition": "fade"})
                    self.assertEqual(asm_fade.status_code, 200, asm_fade.text)
                    probe_fade = _probe_media(cfg.ffmpeg_bin, cut_file)
                    self.assertTrue(probe_fade["has_video"])
                    self.assertTrue(probe_fade["has_audio"])
                    self.assertGreater(probe_fade["duration_s"], 9.0)
                    self.assertLess(probe_fade["duration_s"], 10.0)

                    # Path traversal rejected
                    self.assertEqual(client.get("/api/jobs/..bad/final.mp4").status_code, 400)

                    # Keyframe and shot clip endpoints work
                    self.assertEqual(client.get(f"/api/jobs/{jid}/shots/s01/keyframe").status_code, 200)
                    self.assertEqual(client.get(f"/api/jobs/{jid}/shots/s01/video").status_code, 200)
