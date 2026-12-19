"""Offline handoffs for original ASTRA media. Run as python -m lab.assembly."""
import argparse
import json
from pathlib import Path

from storyboard import validate


def timeline(board):
    validate(board)
    if board["version"] != 2:
        raise ValueError("Assembly requires v2")
    cursor = 0
    rows = []
    for s in board["shots"]:
        frames = int(s["seconds"]) * 24
        contact = s["contact_frame"]
        rows.append(dict(id=s["id"], start=cursor, frames=frames,
                         contact=None if contact is None else cursor + int(contact)))
        cursor += frames
    return rows


def hyperframes(rows):
    total = sum(r["frames"] for r in rows) // 24
    lines = [
        '<!doctype html><html><head><meta charset="utf-8"><title>ASTRA</title>',
        '<style>body{margin:0;background:black}video{position:absolute;inset:0;'
        'width:100%;height:100%;object-fit:cover}</style></head><body>',
        f'<div data-composition-id="astra" data-width="1024" data-height="576" '
        f'data-start="0" data-duration="{total}" style="position:relative;width:1024px;height:576px">',
    ]
    for r in rows:
        lines.append(f'<video class="clip" id="{r["id"]}" src="{r["id"]}.mp4" '
                     f'data-start="{r["start"] // 24}" data-duration="{r["frames"] // 24}" '
                     'data-track-index="0" muted playsinline></video>')
    lines.append(f'<audio id="mix" src="mix.wav" data-start="0" data-duration="{total}" '
                 'data-track-index="1" data-volume="1"></audio></div></body></html>')
    return "\n".join(lines)


def internal_svml(rows):
    """Optional internal Hypit project. No model plugins or remote assets."""
    imports = dict(media="media", op="media-operations", time="timeline-author",
                   space="spatial", visual="visual-track", audio="audio-track",
                   film="film", html="html-video")
    lines = ['<?svml using="@hypit/markup@1"?>', '<svml>']
    lines.extend(f'<import as="{k}" from="@hypit/{v}@1"/>' for k, v in imports.items())
    lines.extend([
        '<space:Canvas id="stage" width="1024" height="576"/>',
        '<space:Frame id="full" within={stage.bounds} left="0%" top="0%" right="100%" bottom="100%"/>',
        '<time:Clock id="clock" frame-rate="24"/>',
        '<media:Audio id="mix" src="./mix.wav"/>',
        '<op:Normalize id="sound" source={mix} video="none" audio="default" span-authority="audio" clock={clock}/>',
    ])
    windows, clips = [], []
    start = "start"
    for r in rows:
        k = r["id"]
        lines.extend([
            f'<media:Video id="src-{k}" src="./{k}.mp4"/>',
            f'<op:Normalize id="media-{k}" source={{src-{k}}} video="primary-moving" '
            'audio="none" span-authority="video" clock={clock}/>',
        ])
        windows.append(f'<time:Window id="{k}" from="{start}" for="{r["frames"]}f"/>')
        clips.append(f'<visual:Clip id="clip-{k}" media={{media-{k}.media}} '
                     f'during={{cut.{k}}} frame={{full}} z="1" fit="cover"/>')
        start = k + ".end"
    lines.extend([
        f'<time:Timeline id="cut" clock={{clock}} end="{start}">', *windows, '</time:Timeline>',
        '<visual:Track id="picture" timeline={cut.timeline}>', *clips, '</visual:Track>',
        '<audio:Track id="track" timeline={cut.timeline}>',
        '<audio:Clip id="bed" source={sound.media} during={cut.window}/></audio:Track>',
        '<film:Film id="main" canvas={stage.canvas} timeline={cut.timeline}>',
        '<film:Track source={picture.visual}/><film:Track source={track.audio}/></film:Film>',
        '<html:Video id="final" composition={main.composition} timeline={cut.timeline}/>',
        '</svml>',
    ])
    return "\n".join(lines)


def compare(rows, report):
    """Consume only numeric timing from a local rea-video breakdown.json."""
    source = report["source"]
    if source["fps"] != 24:
        raise ValueError("Use the final 24 fps render")
    observed = [s["start_frame"] for s in report["shots"]]
    if (not observed or observed[0] != 0 or any(type(n) is not int for n in observed)
            or observed != sorted(set(observed))):
        raise ValueError("Expected increasing integer frame offsets starting at zero")
    planned = [r["start"] for r in rows]
    end = sum(r["frames"] for r in rows)
    return dict(planned=planned, observed=observed,
                missing=sorted(set(planned) - set(observed)),
                unexpected=sorted(set(observed) - set(planned)),
                duration_delta_frames=round(source["duration"] * 24) - end)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("board", type=Path)
    cli.add_argument("--out", type=Path, help="Write a new local project directory")
    cli.add_argument("--internal-svml", action="store_true")
    cli.add_argument("--breakdown", type=Path)
    args = cli.parse_args()
    rows = timeline(json.loads(args.board.read_text(encoding="utf-8")))
    result = dict(fps=24, shots=rows)
    if args.breakdown:
        result["review"] = compare(rows, json.loads(args.breakdown.read_text(encoding="utf-8")))
    if args.out:
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "index.html").write_text(hyperframes(rows), encoding="utf-8")
        if args.internal_svml:
            (args.out / "internal.svml").write_text(internal_svml(rows), encoding="utf-8")
        (args.out / "timeline.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
