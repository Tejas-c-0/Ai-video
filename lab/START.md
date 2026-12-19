# Astra Motion Lab • Storm Bridge

See [assembly handoffs](ASSEMBLY.md) for experimental HyperFrames and internal Hypit projects, Rea-Video cut checks and the local FFmpeg timing control.

For the proposed hosted pilot, follow [provider plans and review imports](../docs/providers.md). The commands below cover the separate GPU and manual baselines.
This is a benchmark kit. No video model, generated take or API key is bundled. The original still is the common first frame. The WhatsApp clip informed the timing targets and is excluded from training and distribution.

## Start small
Open Review.html in a desktop browser. Expand Test prompts and scoring guide. Start with clash. The two panels show identical stills until you load videos. Aim for one continuous shot around five seconds long. A fast cut, sparks or motion blur can hide broken movement. Check the moment immediately before, during and after contact.

1. Generate the same shot in two engines using bridge.png and the exact prompt. For the baseline round start with Index-AniSora V3.2 and Wan 2.2. If access is available, compare against Seedance 2.0. Use the original still only. Record any automatic prompt rewriting. No reference video is needed.
2. Load MP4 files in A and B. Review at full speed and quarter speed. The ± buttons move 1/24 second, independent of the source frame rate. Playback synchronization is approximate. Rate all six items and record actual generation time, price, hardware and seed in notes. Export before changing tests. Keep files local.
3. Try hold and track if clash succeeds. Repeat each shot three times with different seeds (42, 137, 801 where supported). Compare usable takes per attempt and total spend per usable second. A seed is a repeat identifier, not equivalent noise across models. Reject obscured contact, an extra limb, or identity or weapon swaps even if the average is high. Proposed first gate: at least two usable clash takes out of three with each score at least 4/5. This is a pilot, not a statistically reliable ranking.

## Launchers
Python 3.10+ is sufficient for dry runs. Run from the lab folder. No commands here install dependencies, rent compute or contact a service by default.

    python lab.py --model anisora --shot clash
    python lab.py --model seedance --shot clash
    python lab.py --model wan5 --shot clash
    python lab.py --model wan14 --shot track
    python lab.py --model animate --image solo.png --motion performance.mp4
    python test_lab.py

AniSora and Seedance print manual instructions only. Use the official AniSora V3.2 implementation with its matching weights. The model directory lists 126 GB, which is storage size. Seedance uses a hosted interface. Check pricing and access before running. Do not load AniSora weights into the generic Wan launcher.

For Wan, follow the official repository instructions for the selected model on a suitable GPU machine. Activate that Python environment, use absolute paths to the local repository and matching checkpoint directory, then add --run only to execute. Example for a prepared machine:

    python lab.py --model wan5 --shot clash --seed 42 --repo /work/Wan2.2 --weights /models/Wan2.2-TI2V-5B --run

The official single-GPU examples specify 24 GB VRAM for TI2V-5B and 80 GB for I2V-A14B with these options. The launcher preserves native duration. Use the common time window in the review player. Wan Animate needs its own dependencies, preprocessing models and a separate single-character still and authorized performance video. Its motion-transfer result belongs in a separate test. It cannot answer the same two-character choreography question.

## Production sequence
If all models fail, break the action into anticipation, approach, contact and recovery. Use Blender to block the camera and poses if spacing fails. Test a character LoRA only if identity drifts repeatedly, using original or licensed clips and separate held-out shots. Keep raw results for scoring. Add cuts, sound and credits in HyperFrames after choosing takes. Blender, training and HyperFrames are proposed follow-up tools and are not integrated here.

## Sources
- https://github.com/bilibili/Index-anisora
- https://huggingface.co/IndexTeam/Index-anisora/tree/main/V3.2
- https://github.com/Wan-Video/Wan2.2
- https://seed.bytedance.com/en/blog/official-launch-of-seedance-2-0
- https://github.com/heygen-com/hyperframes
