from html.parser import HTMLParser
import unittest

from assembly import compare, hyperframes, internal_svml, timeline
from storyboard import generate


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.media = []

    def handle_starttag(self, tag, attrs):
        if tag in ("audio", "video"):
            self.media.append(dict(attrs))


class Handoff(unittest.TestCase):
    def test_export(self):
        for seconds in range(10, 31):
            board = generate("A courier <script> races dawn", seconds, "ink")
            rows = timeline(board)
            html = hyperframes(rows)
            svml = internal_svml(rows)
            self.assertNotIn("<script>", html + svml)
            tags = Tags()
            tags.feed(html)
            self.assertEqual(len(tags.media), len(rows) + 1)
            self.assertEqual(tags.media[-1]["src"], "mix.wav")
            self.assertEqual(int(tags.media[-1]["data-duration"]), seconds)
            for item, row in zip(tags.media, rows):
                self.assertEqual(int(item["data-start"]) * 24, row["start"])
                self.assertEqual(int(item["data-duration"]) * 24, row["frames"])
                self.assertIn("muted", item)
                self.assertIn(item["src"], svml)
                self.assertIn(f'for="{row["frames"]}f"', svml)

    def test_report(self):
        rows = timeline(generate("Race", 10, "ink"))
        self.assertEqual(rows[1]["contact"], 132)
        report = dict(source=dict(fps=24, duration=10),
                      shots=[dict(start_frame=n, text="private") for n in [0, 96, 169]])
        result = compare(rows, report)
        self.assertEqual(result["missing"], [168])
        self.assertEqual(result["unexpected"], [169])
        self.assertNotIn("private", str(result))
        report["source"]["fps"] = 30
        with self.assertRaises(ValueError):
            compare(rows, report)

    def test_frame_zero(self):
        board = generate("Race", 10, "ink")
        board["shots"][1]["contact_frame"] = 0
        self.assertEqual(timeline(board)[1]["contact"], 96)
