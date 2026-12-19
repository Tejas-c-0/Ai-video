# ASTRA · AI animation studio

ASTRA is a planned website where a user enters a one-line idea, chooses a style and length, and receives an original anime action video with sound. A creator should be able to replace one performance or one shot without regenerating the whole film.

**Current stage — research and offline tools.** The first milestone is a five-second two-person parry on a stormy bridge. Both fighters must keep their weapons, make contact once and recover on the correct sides. The still below is the starting image. No trained adapter, generated benchmark video, voice model or hosted service is included.

![Original Storm Bridge starting frame](lab/bridge.png)

## Start here

- [Generate an offline storyboard fixture](storyboard/README.md) and validate 10–30 second timelines.
- [Compare hosted models and record actual costs](docs/providers.md) with the offline planner. Start with H3 and Wan 3.0 after approval.
- [Study the two samples and four voice cues](docs/research.md) for observations, unknowns and production choices.
- [Run the model comparison](lab/START.md) for prompts, hardware and scoring.
- [Contribute as a developer or AI agent](AGENTS.md) for open tasks and acceptance checks.
- [Explore the early browser editor](prototype/README.md) for timeline experiments. Its procedural animation fell short of the target. The motion lab is the active work.

With Python 3.10+ from the repository root, run

```sh
python -m unittest discover -s lab
python lab/lab.py --model wan5 --shot clash --seed 42
python lab/lab.py --model anisora --shot clash
```

These commands test the tools, print a Wan command and prepare a manual prompt. The two expected manual-provider errors during testing verify that paid services cannot run through the launcher. Open **lab/Review.html** locally and load two generated takes. Both panels initially show the same still.

## Build the sound pass

[The cue sheet](lab/cues.json) is an original timing proposal. The call begins at frame 24, the step at 43, the swing at 49 and contact at 60. Retiming the sheet after picture lock keeps dialogue and impacts editable. Each window includes its start and excludes its end.

Put your own trimmed mono 48 kHz 16-bit PCM WAVs in a local runs folder using the six filenames in the sheet. Shorter sounds leave silence. Longer ones are rejected. Run

```sh
python lab/mix.py lab/cues.json runs runs/rough.wav
```

This creates a five-second mono timing preview and refuses to overwrite it. Use the separate recordings for the final stereo mix. No audio assets are supplied.

## What counts as progress

Review three seeds per model. Aim for at least two usable takes with every score at least 4/5 and no hidden contact, extra limbs or weapon swaps. Track cost per usable second including failures. After a passing silent take, add the voice and effects, check sync within one frame, then build a short sequence with a reaction and a wide shot. Decide whether to fine-tune only after documenting repeatable failures.

Reference videos stay private and outside the dataset. Keep keys, voices, weights and rendered takes out of Git. This repository is private. Other assistants need authorized repository access.
