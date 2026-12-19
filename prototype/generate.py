"""Optional Wan inference worker. The default mode only validates the scene plan."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("project", type=Path)
parser.add_argument("--scene", type=int, default=1)
parser.add_argument("--seed", type=int, default=42)
parser.add_argument("--run", action="store_true")
args = parser.parse_args()
project = json.loads(args.project.read_text(encoding="utf8"))
if not 1 <= args.scene <= len(project):
    parser.error("Scene number outside the project")
s = project[args.scene-1]
prompt = s["prompt"].strip()
if not prompt or not isinstance(s["d"], int) or not 1 <= s["d"] <= 12:
    parser.error("Supply a prompt and duration of 1 to 12 seconds")
frames = min(81, 16*s["d"]+1)
out = Path(f"scene-{args.scene:02}-{args.seed}.mp4")
print(prompt, frames, "frames at 16 fps", out)
if not args.run:
    print("Dry run only. No model loaded.")
    raise SystemExit
if out.exists():
    parser.error("Output exists. Choose another seed or move the clip.")
import torch
if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported():
    parser.error("This worker requires a CUDA GPU with bfloat16 support")
from diffusers import WanPipeline, AutoencoderKLWan
from diffusers.utils import export_to_video
model = "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"
vae = AutoencoderKLWan.from_pretrained(model, subfolder="vae", torch_dtype=torch.float32)
pipe = WanPipeline.from_pretrained(model, vae=vae, torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
result = pipe(prompt=prompt, negative_prompt="watermark, text, blurry, flicker",
              height=480, width=832, num_frames=frames, guidance_scale=5.0,
              generator=torch.Generator(device="cpu").manual_seed(args.seed))
export_to_video(result.frames[0], str(out), fps=16)
