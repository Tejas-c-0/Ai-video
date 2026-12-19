# Offline assembly handoffs

Use this lab with original ASTRA clips and an original mix. Keep private examples, downloaded media, analysis folders and outputs outside Git. No tool installation, asset transfer, AI service or rendering happens in assembly.py. It reads a validated v2 board and writes local project files only on request.

## Reproduce

From the repository root with the storyboard dependency installed, run

~~~sh
mkdir -p lab/runs
python -m storyboard "A sky courier races the dawn" --style ink --seconds 10 > lab/runs/board.json
python -m lab.assembly lab/runs/board.json
python -m lab.assembly lab/runs/board.json --out lab/runs/courier --internal-svml
python -m lab.check_assembly
~~~

Use a fresh output folder. The example board is synthetic. Keep real boards in ignored runs/ directories. Times in timeline.json are zero-based film frames at 24 fps. The example needs s01.mp4, s02.mp4 and s03.mp4 lasting 4, 3 and 3 seconds respectively, plus a ten-second mix.wav. Supply local files alongside index.html. Use 1024 × 576 constant 24 fps shots with no embedded sound. The audio bed can be made with lab/mix.py using 240 frames and an impact cue at frame 132. Replacing s02.mp4 with a same-length take preserves the remaining edit. Rebuild after timing changes.

## Three separate roles

1. [HyperFrames](https://github.com/heygen-com/hyperframes) is the primary assembly candidate. The generated index.html describes muted clips and one separate soundtrack. Use the HyperFrames runtime to interpret its timeline. Plain browser playback does not implement the scheduling. Verify the final render uses 24 fps.
2. [Hypit](https://github.com/hypit-ai/hypit) is an optional internal comparison. Only --internal-svml emits internal.svml with local media declarations and fixed shot windows. It uses no generation plugins. Do not bundle Hypit into the website or expose it to customers. Review the [license](https://github.com/hypit-ai/hypit/blob/main/LICENSE) before any change of scope.
3. [Rea-Video](https://github.com/JuneYaooo/rea-video/blob/main/docs/en/cli.md) provides a separate quality check on an original finished render. When an authorized installation has local models available, its decompose command produces breakdown.json. First use can download weights. Avoid VLM and hosted modes for this workflow. The importer uses only source fps, duration and shot start frames. It copies no frames, audio, transcript or prompts into the timeline.

~~~sh
python -m lab.assembly lab/runs/board.json --breakdown lab/runs/analysis/breakdown.json
~~~

The report lists missing and unexpected cut frames and total duration drift. This is an exact hard-cut comparison. Investigate discrepancies visually, since a detector can miss subtle cuts or mistake a flash for a cut.

## Evidence and limitations

The synthetic control uses FFmpeg and the ASTRA mixer in a temporary directory. It checks the decoded RGB changes and AAC impulse against known frame numbers. Unit tests cover exported timings for 10–30 seconds and a simulated report. The third-party CLIs have not been run. Treat both project formats as experimental until the same control passes through each renderer and a real Rea-Video report. No live benchmark has been performed.
