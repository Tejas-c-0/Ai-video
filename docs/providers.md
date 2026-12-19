# Hosted benchmark proposal · 19 December 2026

Use one aggregator for the first comparison. The links below are fal's image-to-video listings. They establish availability and advertised rates, without establishing motion quality, account eligibility, actual charges or leaderboard rank. No job has run. Recheck the rate and model ID immediately before buying. No monthly budget or provider account is assumed.

| Plan key and source | Setting | USD/s | Five seconds | Three tries |
|---|---|---:|---:|---:|
| [h3](https://fal.ai/models/minimax/h3/image-to-video/api) | 768P | 0.06 | 0.30 | 0.90 |
| [wan3](https://fal.ai/models/alibaba/wan-3.0/image-to-video/api) | 720p | 0.10 | 0.50 | 1.50 |
| [h3-max](https://fal.ai/models/minimax/h3-max/image-to-video/api) | 768P | 0.08 | 0.40 | 1.20 |
| [kling4](https://fal.ai/models/kling/v4/image-to-video/api) | 720p SDR | 0.157 | 0.785 | 2.355 |
| [flash](https://fal.ai/models/bytedance/seedance-2.5/flash/image-to-video/api) | 720p | ≈0.3024 | ≈1.512 | ≈4.536 |
| [seedance25](https://fal.ai/models/bytedance/seedance-2.5/image-to-video/api) | 720p | ≈0.473 | ≈2.365 | ≈7.095 |

Seedance uses token billing. These estimates exclude taxes, minimum credit purchases, retries and other services. [Gemini Omni Flash](https://fal.ai/models/google/gemini-omni-flash/image-to-video/api) describes an image reference whose use the model determines. Evaluate it separately for creative variations. No additional December Alibaba release was confirmed for this comparison.

## Decision rule

Start with H3 and Wan 3.0. One attempt each is estimated at USD 0.80. Inspect for obvious setup problems, then complete three attempts each for USD 2.40 total estimated generation cost. Compare at the same display size and log native resolution. Review muted, preserve native audio separately and mix original stems later. Accept only full action with visible contact, stable identities and every score at least four. Require two passes out of three before prioritizing cost per usable second. If both fail, inspect blocking before spending more. Keep AniSora as the animation baseline and Wan 2.2 as the external GPU baseline. Consider direct vendor pricing only for a model that passes.

## Offline workflow

From the repo root with Python 3.10+, run

~~~sh
python lab/benchmark.py plan h3 --shot clash --seed 42
python lab/benchmark.py plan wan3 --shot clash --seed 42
~~~

Each command writes a unique local JSON plan under lab/runs/plans. The image field is a placeholder. The file contains its SHA-256 digest, the prompt and an estimated price. Seedance and Kling use the supplied number only as a repeat label. Use 42, 137 and 801. No upload, SDK or paid execution is implemented. A future live adapter must require explicit owner approval and --run. Use a fresh plan for every attempt.

Only after the owner approves a provider, budget and image upload, use the linked provider UI manually. Name each clip after its plan ID for traceability. Record returned seed, actual prompt changes, checkpoint, hardware and elapsed time in the plan where known. Leave unknown fields null. Open lab/Review.html, load clips in A and B and export the review. Check the panel filename against your plan before importing. The importer checks shot and prompt but cannot verify which clip a provider generated.

Replace PLAN.json and REVIEW.json with actual paths and use the actual billed USD amount and measured media properties. The examples below represent different attempts. Add --reason "weapon swap" or another explanation for any rejected clip.

~~~sh
python lab/benchmark.py finish PLAN.json --review REVIEW.json --panel A --fps 24 --duration 5 --cost 0.30
python lab/benchmark.py finish OTHER_PLAN.json --failed "provider error" --cost 0.00
python lab/benchmark.py summary lab/runs/results/*.json
~~~

On shells without wildcard expansion, list result paths individually. Finish writes one v1 result per ID and refuses overwrites. The summary groups by provider, model, resolution, shot, image and prompt. It includes billed failures, caps usable time at five seconds per accepted take and returns null for cost per usable second when none pass. Never treat an unknown charge as zero. Keep results outside Git.

## Editing shots

Edit lab/shots.json and run python lab/build_review.py to refresh the offline page. The shared prefix lives in lab/lab.py. Run python -m unittest discover -s lab to catch stale prompts. The next planning step is a separate structured storyboard with directions, poses, camera movement, speaker and contact frame. Keep the fixed benchmark prompts stable during a comparison.
