# Contributing to ASTRA

Read README.md, docs/research.md and lab/START.md. Start from main on a short-lived branch. Pick one open item and describe it in your PR. Keep unrelated edits separate. Humans and AI agents use the same checks.

## Open tasks

1. **Review player** — derive prompts from one source while keeping Review.html usable offline. Add a parity test for every shot and check both video panels in a browser.
2. **Benchmark records** — add a versioned JSON record for engine, checkpoint, prompt changes, input hash, seed, fps, duration, hardware, time, price and currency, six scores and rejection reason. Test that a failed take adds cost and zero usable seconds. Handle zero successes explicitly.
3. **Voice audition** — compare three authorized takes of the original line in lab/cues.json with a blind A/B player. Store timing and listener ratings locally. Show overruns before mixing. Use synthetic fixtures for CI.
4. **Sound and edit** — export separate stems and a frame-accurate timeline for HyperFrames. Test a five-second export with an impulse at frame 60 and check the decoded result within one frame.
5. **Model evaluation** — run the same prompt and image for seeds 42, 137 and 801 where supported. Record failed attempts too. Label manual and motion-guided runs separately. Propose training only with evidence and documented dataset rights.

## Before submitting

- Run `python -m unittest discover -s lab` and `python lab/lab.py --model wan5 --shot clash` from the root. Use Python 3.10+. Test changed browser flows locally. Include exact commands, results, limitations and the next unresolved question in the PR.
- Preserve dry runs as the default. Get owner approval for paid compute, third-party uploads or training. Keep tokens, model files, private samples, performer data, local paths and generated takes out of commits. Use original or licensed material and consented voices.
- Distinguish observed results from proposals. Never report a dry run as inference. Add source links for model claims and update the README when capabilities change. Leave merging and access changes to the maintainer.
