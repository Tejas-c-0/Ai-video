"""Plan locally, attach actual charges and review scores, compare completed attempts."""
import argparse
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from lab import ROOT, shots
from providers import Fal, MODELS

CRITERIA = ("Character identity", "Pose and anatomy", "Weapon continuity",
            "Requested action", "Camera and timing", "Line and color stability")


def number(value, positive=False):
    try:
        n = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("Expected a decimal number") from exc
    if not n.is_finite() or n < 0 or (positive and not n):
        raise ValueError("Invalid quantity")
    return n


def validate(take):
    if take["version"] != 1 or take["status"] not in ("failed", "accepted", "rejected"):
        raise ValueError("Only finalized v1 attempts can be compared")
    number(take["cost_usd"])
    if take["status"] != "accepted" and not (take["reason"] or "").strip():
        raise ValueError("Give a failure or rejection reason")
    if take["status"] == "failed":
        return
    number(take["fps"], True)
    number(take["duration_s"], True)
    scores = take["scores"]
    if not scores or set(scores) != set(CRITERIA) or any(
            type(s) is not int or not 1 <= s <= 5 for s in scores.values()):
        raise ValueError("Rate all six criteria from 1 to 5")
    if take["status"] == "accepted" and min(scores.values()) < 4:
        raise ValueError("A score below four requires rejection")


def finish(plan, cost, reason="", review=None, panel="A", fps=None, duration=None):
    if plan["status"] != "planned":
        raise ValueError("Expected an unused plan")
    take = dict(plan, cost_usd=str(number(cost)), status="failed", reason=reason)
    if review is not None:
        if (review["shot"], review["prompt"]) != (plan["shot"], plan["arguments"]["prompt"]):
            raise ValueError("Review and plan do not match")
        row = review["takes"][{"A": 0, "B": 1}[panel]]
        if not row.get("file"):
            raise ValueError("Load a clip before exporting scores")
        reject = row["reject"] or bool(reason) or any((s or 0) < 4 for s in row["scores"].values())
        take.update(status="rejected" if reject else "accepted", scores=row["scores"],
                    fps=fps, duration_s=duration, file=row["file"], notes=row.get("notes"))
    validate(take)
    return take


def summary(takes):
    seen, groups = set(), {}
    for t in takes:
        validate(t)
        if t["id"] in seen:
            raise ValueError("Duplicate attempt")
        seen.add(t["id"])
        key = (t["provider"], t["model"], t["arguments"]["resolution"], t["shot"],
               t["input_sha256"], t["arguments"]["prompt"])
        g = groups.setdefault(key, dict(attempts=0, accepted=0, usd=Decimal(0), usable_s=Decimal(0)))
        g["attempts"] += 1
        g["usd"] += number(t["cost_usd"])
        if t["status"] == "accepted":
            g["accepted"] += 1
            g["usable_s"] += min(number(t["duration_s"]), Decimal(5))
    return [dict(group=k, **g, usd_per_usable_s=g["usd"]/g["usable_s"] if g["usable_s"] else None)
            for k, g in groups.items()]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(required=True, dest="action")
    p = sub.add_parser("plan")
    p.add_argument("model", choices=MODELS)
    p.add_argument("--shot", choices=shots, default="clash")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--image", type=Path, default=ROOT / "bridge.png")
    f = sub.add_parser("finish")
    f.add_argument("plan")
    f.add_argument("--cost", required=True)
    mode = f.add_mutually_exclusive_group(required=True)
    mode.add_argument("--failed")
    mode.add_argument("--review")
    f.add_argument("--panel", choices=["A", "B"], default="A")
    f.add_argument("--reason", default="")
    f.add_argument("--fps")
    f.add_argument("--duration")
    sub.add_parser("summary").add_argument("files", nargs="+")
    a = cli.parse_args()
    if a.action == "summary":
        print(json.dumps(summary(map(read, a.files)), default=str, indent=2))
        return
    if a.action == "plan":
        record = Fal(a.model).generate(a.shot, a.image, a.seed)
    else:
        record = finish(read(a.plan), a.cost, a.failed or a.reason,
                        read(a.review) if a.review else None, a.panel, a.fps, a.duration)
    folder = ROOT / "runs" / ("plans" if a.action == "plan" else "results")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (record["id"] + ".json")
    if not re.fullmatch("[0-9a-f]{32}", record["id"]):
        cli.error("Invalid ID")
    with path.open("x", encoding="utf-8") as out:
        json.dump(record, out, indent=2)
    print(path)


if __name__ == "__main__":
    main()
