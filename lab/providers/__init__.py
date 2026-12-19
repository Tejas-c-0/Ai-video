"""Offline plans only. No credentials, network or provider SDK required."""
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from lab import prompt

# Endpoint, resolution and estimated USD per output second at this setting.
MODELS = {
    "h3": ("minimax/h3", "768P", "0.06"),
    "h3-max": ("minimax/h3-max", "768P", "0.08"),
    "wan3": ("alibaba/wan-3.0", "720p", "0.10"),
    "kling4": ("kling/v4", "720p", "0.157"),
    "flash": ("bytedance/seedance-2.5/flash", "720p", "0.3024"),
    "seedance25": ("bytedance/seedance-2.5", "720p", "0.4730"),
}


@dataclass(frozen=True)
class Fal:
    model: str

    def generate(self, shot, image, seed):
        if type(seed) is not int or not 0 <= seed <= 2147483647:
            raise ValueError("Invalid seed")
        path, resolution, rate = MODELS[self.model]
        args = dict(prompt=prompt(shot), duration=5, resolution=resolution)
        field = "start_image_url" if self.model in ("wan3", "kling4") else "image_url"
        args[field] = "<local image withheld>"
        if path.startswith("minimax/"):
            args.update(seed=seed, prompt_expansion_mode="disabled")
        elif self.model == "wan3":
            args.update(seed=seed, audio=False, enable_prompt_expansion=False)
        elif path.startswith("bytedance/"):
            args.update(duration="5", generate_audio=False)
        elif self.model == "kling4":
            args.update(hdr=False)
        return dict(version=1, id=uuid4().hex, status="planned", provider="fal",
                    model=path + "/image-to-video", shot=shot, arguments=args,
                    input_sha256=sha256(Path(image).read_bytes()).hexdigest(),
                    repeat=seed, seed=args.get("seed"), returned_seed=None,
                    estimated_usd=str(5 * Decimal(rate)), cost_usd=None,
                    checkpoint=None, prompt_changes=None, hardware=None, elapsed_s=None,
                    duration_s=None, fps=None, scores=None, reason=None)
