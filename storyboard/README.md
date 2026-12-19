# Storyboard contract v1

The planned website takes an idea, a style and a length, then produces an editable anime action video with sound. This module covers the storyboard only. Its offline fixture uses a fixed movement pattern for every prompt. It exercises timing and data flow without interpreting the story or calling Claude.

From the repository root with Python 3.10+ and the dependency in storyboard/requirements.txt installed, run

~~~sh
python -m storyboard "A courier races the sunrise" --seconds 15 --style "Ink anime"
python -m unittest storyboard.test_storyboard
~~~

The CLI prints JSON to stdout and a fixture notice to stderr. Keep personal prompts and saved boards under ignored runs/ folders.

## Integration boundary

Call generate(idea, seconds, style, generator=callable) from Python. The callable receives the one-line idea, style and a tuple of ordered durations in seconds. Return one dictionary per shot in a list. Supply the creative fields in [schema.json](schema.json), excluding id and seconds. The planner assigns those fields and validates the complete result. No reference media is an input. A future Claude adapter should request original characters, choreography and dialogue. Structural validation cannot establish originality or replace prompt moderation.

- Input length is 10–30 whole seconds. Divide it into roughly four-second shots, distributing leftover seconds from the start. For 15 seconds the schedule is 4, 4, 4, 3.
- The array gives playback order. Keep IDs unchanged when editing individual shots. Validate the edited board with validate(board) before saving. Full regeneration creates a fresh schedule.
- Use zero-based local frames at 24 fps. A three-second shot has frames 0 through 71. Use null when there is no contact. Add the preceding shots' frame counts for film time.
- Use an empty effects list for no effects. Both speaker and voice_line must be null for silence.
- The Python validator supplements JSON Schema with unique IDs, exact total length, per-shot frame bounds and paired dialogue. Invalid data raises ValueError. Generator exceptions propagate to the caller.

The unresolved design choice is whether a future Claude adapter may propose its own 3–5 second pacing within the same total. V1 keeps timing under application control.
