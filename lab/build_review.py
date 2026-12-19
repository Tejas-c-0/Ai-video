"""Regenerate the offline reviewer's embedded data from lab.py and shots.json."""
import json
import re
from html import escape
from lab import ROOT, prompt, shots


def render(source):
    keys = sorted(shots, key=lambda k: k != "clash")
    options = "".join(f"<option>{escape(k)}</option>" for k in keys)
    payload = json.dumps({k: prompt(k) for k in keys}, ensure_ascii=False).replace("<", r"\u003c")
    source, count = re.subn(r"(<select id=shot>).*?</select>",
                            lambda m: m[1] + options + "</select>", source)
    result, embedded = re.subn(r"^const prompts=.*$", lambda _: f"const prompts={payload};",
                               source, flags=re.M)
    if count != 1 or embedded != 1:
        raise ValueError("Missing or duplicate review data markers")
    return result


if __name__ == "__main__":
    page = ROOT / "Review.html"
    page.write_text(render(page.read_text(encoding="utf-8")), encoding="utf-8")
