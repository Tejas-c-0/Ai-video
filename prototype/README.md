# Astra Motion Studio 0.2

Double-click Astra.html in Chrome or Edge on Windows. No account or installation is needed for the editor. Keep the tab visible during real-time export.

1. Play the sample, or write one title per line and click Build storyboard. Building replaces the timeline. Keyword matching chooses Alpine, Neon city, Orbit, Ocean or Blade clash. Unknown lines default to Alpine.
2. Click a thumbnail. Edit the title, duration and background, or import a short video. Clips fill the frame, crop at the edges and loop if short. The visual prompt is separate from the visible title. Changing it affects only future GPU jobs.
3. Save project downloads JSON. It contains titles, prompts, background choices and timings. Reattach imported clips when reopening. The script box is a draft and does not sync back from timeline edits.
4. Export video records silent WebM in real time. Browser performance can affect timing. For MP4 conversion with FFmpeg use `ffmpeg -i Astra.webm -c:v libx264 -pix_fmt yuv420p movie.mp4`.

## Optional GPU experiment
Use a separate CUDA machine with ample GPU and system memory. Compatibility with a 6 GB laptop GPU is unknown. No weights are bundled. The first real run downloads large files from Hugging Face. Cloud GPU use may incur charges.

In a Python environment with CUDA-enabled PyTorch, install dependencies with
`python -m pip install diffusers transformers accelerate sentencepiece ftfy imageio imageio-ffmpeg`.

Run `python generate.py sample.json` to validate a job without downloading anything. Substitute your saved JSON and run `python generate.py astra.json --scene 1 --seed 42 --run` for a real job. Import the resulting MP4 into scene 1. Clips are capped at 81 frames, about 5 seconds.

Model and reference implementation https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B-Diffusers

This is inference only. No weights were trained. Before fine-tuning, compare the same original character across several shots and seeds, log identity drift and motion defects, then assemble licensed clips with a separate holdout set. Compare a small adapter against the base model on those same prompts before investing in larger training runs.

## Developer checks
The offline template renderer uses Node and FFmpeg. Run `npm install @napi-rs/canvas` and then in Windows Command Prompt or Bash use
`node render.cjs sample.json | ffmpeg -framerate 24 -i pipe:0 -c:v libx264 -pix_fmt yuv420p sample.mp4`.
Omit sample.json to reproduce the six-second action test. This renders templates only.

Browser smoke test in a fresh folder with the editor and test.py: install Playwright with `python -m pip install playwright`, then `python -m playwright install chromium` and `python test.py`. Writes astra.json and demo.webm. The offline renderer and GPU dry run were checked during development. Live browser interactions and GPU inference remain unverified.

## Blade clash
The initial timeline loads the rooftop sequence with the title hidden. Choose Blade clash under Visual to apply the choreography to any template shot. Clear the on-screen title for a clean frame. A six-second duration matches the supplied score. Changing duration retimes the entire sequence. The prompt only affects optional Wan inference. This preset uses hand-coded drawing and timing, with no training or reference frames embedded.

For the scored version, render the default project without a JSON argument to silent.mp4 using the Node command above. Run python sound.py with NumPy installed to generate score.wav. Combine them with
`ffmpeg -i silent.mp4 -i score.wav -c:v copy -c:a aac Blade-Clash.mp4`.
The web editor itself previews and exports silent video. The score is designed for the unedited six-second test.
