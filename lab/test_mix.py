import json
import tempfile
import unittest
import wave
from pathlib import Path
from mix import mix, RATE


class Audio(unittest.TestCase):
    def test_mix(self):
        sheet = json.loads(Path(__file__).with_name("cues.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for cue in sheet["cues"]:
                with wave.open(str(root / cue["file"]), "wb") as w:
                    w.setparams((1, 2, RATE, 0, "NONE", "NONE"))
                    w.writeframes((10000).to_bytes(2, "little"))
            out = root / "mix.wav"
            mix(sheet, root, out)
            with wave.open(str(out), "rb") as w:
                self.assertEqual(w.getnframes(), RATE * 5)
                for frame, level in [(23, 0), (24, 8500), (60, 7000)]:
                    w.setpos(frame * 2000)
                    self.assertEqual(int.from_bytes(w.readframes(1), "little"), level)
            with self.assertRaises(FileExistsError):
                mix(sheet, root, out)
            sheet["cues"][0]["end"] = 121
            with self.assertRaises(ValueError):
                mix(sheet, root, out)
