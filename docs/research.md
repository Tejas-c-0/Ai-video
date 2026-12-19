# How the reference builds a fight

## What we could identify

The second share runs 26.71 seconds, 641 frames at 24 fps, 1024 × 576, H.264 with 44.1 kHz stereo AAC. It resembles a fan crossover between Pain and Sung Jinwoo. That identification is tentative. The file tags, sampled frames and public search yielded no verified original upload, creator credit, production breakdown or model name. The WhatsApp copy describes the delivered file. A compressed soundtrack cannot establish whether the actors recorded new lines, the editor reused dialogue or someone synthesized voices. A specific music track could not be identified either.

The next useful evidence would be the original post with credits, a creator breakdown or a project timeline. Match the rooftop, glass run and sphere ending in order before attributing a repost. Do not send private footage to search or generation services.

## Listening map for sample two

Times in seconds are approximate listening windows. The Japanese readings and English glosses are provisional. Speaker identities are unverified.

| Time | Picture and sound | Decision to test |
|---|---|---|
| 0–3.1 | Rooftop standoff above the city. Wind and steps leave space for a low voice around 1.9–3.1, 痛みを知れ, “Know pain.” | Establish distance. Let the line finish before the loud hit. |
| 3.1–6 | Heavy attack accent, then a blue eye close-up and thin charge sound. | Contrast a low boom with a narrow high tone. Save the close-up for a change of intent. |
| 6–11 | High angle, spinning exchange, swishes and metallic contacts. | Start air movement before contact. Put the sharp transient on the first touching frame. |
| 11–15 | Tilted glass façade, running and debris. | Carry the same movement direction across the cut. Add glass fragments after the main crack. |
| 15–18.6 | Street and vehicles restore scale. Around 15.5–16, 起きろ, “Get up” or “Arise.” | Use a short command at the change of location. Test the line against a quieter effects bed. |
| 18.6–21 | A huge dark sphere over the city, low rumble. Around 20–20.7, possibly 潰れろ, “Be crushed.” | Keep the rumble below the voice. Check the reading with a Japanese speaker. |
| 21–23 | Road, skyline and water. Around 21.8–22.9, 全員起きろ, “Everyone, arise.” | Repeat the earlier command with more urgency over the wide view. |
| 23–26.71 | Bright horizontal slash, sphere breaks, metallic finish. | Leave dialogue out. Separate the slash onset, fracture and trailing ring. |

Sample one runs about 45 seconds. Its shrine sequence moves from daylight to night. A high-contrast ink flash near 27 s, golden burst around 30–31 s and reaction eyes near 32 s separate contact, consequence and reaction. Sample two uses repeated voice commands and changes of scale for a similar purpose. For ASTRA, plan those beats before generating expensive footage. A single long prompt gives the editor very little control over their timing.

## How to produce an original version

1. Draw a shot list with screen direction, starting and ending poses, lens movement, speaking character and contact frame. Record temporary original dialogue against the boards. Cut the boards to the performance. Use a simple [Blender](https://www.blender.org/) camera and pose pass when the weapon paths are unclear.
2. Prepare an original character sheet and one shared starting frame. Run the [motion benchmark](../lab/START.md). Review the silent action at normal speed first. Inspect hands, feet, blade ownership and the frame immediately after contact. Split an unreliable shot into approach, impact and recoil. Keep split tests separate from single-shot scores.
3. Record clean alternate takes with a consenting performer, or test a new voice with [Qwen3-TTS VoiceDesign](https://github.com/QwenLM/Qwen3-TTS) in Japanese. Use a description such as “adult, low register, speaking quietly through tension, decisive final syllable”. Compare three takes with the same text. [ElevenLabs dialogue](https://elevenlabs.io/docs/overview/capabilities/text-to-dialogue) is a hosted alternative. Log the voice ID or design, settings, permission and take. Never extract an actor's voice from the samples.
4. For visible speech, mark jaw openings, held vowels and closures against the chosen performance. Draw mouth replacements on a separate layer. Review at 24 fps with a native listener. Wide shots and cutaways can carry offscreen speech. After picture lock, record replacement lines to picture if pacing changed.
5. Keep voice, ambience, cloth and feet, weapons, powers and licensed music on separate tracks. Record footsteps and metal taps safely or use licensed libraries. Test [MMAudio](https://github.com/SonyResearch/MMAudio) on the original silent take for synchronized texture. Reject speech-like noise or stray impacts. Align the transient inside the sound file with contact, trimming leading silence first.
6. In [Fairlight](https://www.blackmagicdesign.com/products/davinciresolve/fairlight), lower competing music and effects around each command, starting with a 4 dB reduction. Compare with and without it on phone speakers and headphones. Check the final stereo mix for clipped peaks, clear words, continuity and unwanted voices. Keep stems for revisions. Test [HyperFrames](https://github.com/heygen-com/hyperframes) for assembling selected shots, titles and audio on a repeatable timeline.

## Model experiments in order

| Candidate | Question | Access in this project |
|---|---|---|
| [Index-AniSora V3.2](https://github.com/bilibili/Index-anisora) | Does an animation-focused model hold both costumes through the parry? | Manual prompt and image |
| [Wan2.2 TI2V-5B and I2V-A14B](https://github.com/Wan-Video/Wan2.2) | Which produces more usable seconds per unit of GPU time? | Optional external CLI. Official single-GPU examples use 24 GB and 80 GB respectively. |
| [Seedance 2.0](https://seed.bytedance.com/en/blog/official-launch-of-seedance-2-0) | Does a hosted model improve contact enough to justify cost? | Manual. Start with the same still. Test authorized motion or audio references in a separate round. |
| [Wan Animate](https://github.com/Wan-Video/Wan2.2) | Can an original solo performance transfer to one character? | Separate optional preprocessing route |

No model has won a test here. Check the individual weight licenses, provider terms and asset provenance before any commercial use. On a laptop with 6 GB VRAM, start with boards, audio, dry runs and review. Budget GPU work separately. If characters drift across several seeds, collect licensed examples with held-out scenes and compare a small identity adapter against the base model. If contact fails but identity holds, improve the blocking first.
