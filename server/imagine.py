"""imagine.py - one-shot text-to-image on the GPU (no service). Run by `bob image` on the Mac over SSH.

Unloads the chat models (they don't fit next to the image model in 12 GB), loads Z-Image-Turbo in 4-bit,
makes one image, exits (freeing the GPU). Prints one JSON line with the result.
  python imagine.py --prompt "..." [-W 1024 -H 1024 --steps 9 --seed N] --out /tmp/x.png
"""
import argparse, json, os, secrets, time, urllib.request
import warnings
warnings.filterwarnings("ignore")

ap = argparse.ArgumentParser()
ap.add_argument("--prompt", required=True); ap.add_argument("-W", type=int, default=1024); ap.add_argument("-H", type=int, default=1024)
ap.add_argument("--steps", type=int, default=9); ap.add_argument("--seed", type=int); ap.add_argument("--out", required=True)
ap.add_argument("--model", default=os.environ.get("IMAGE_MODEL", "Tongyi-MAI/Z-Image-Turbo"))
a = ap.parse_args()
W, H = (max(256, min(1536, v // 64 * 64)) for v in (a.W, a.H))
OLLAMA = "http://127.0.0.1:11434"

def ollama(path, data=None):
    req = urllib.request.Request(OLLAMA + path, json.dumps(data).encode() if data else None, {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=60).read() or b"{}")

try:
    for m in ollama("/api/ps").get("models", []):
        ollama("/api/generate", {"model": m["name"], "keep_alive": 0})
except OSError:
    pass

t0 = time.time()
import torch
from diffusers import DiffusionPipeline
from diffusers.quantizers import PipelineQuantizationConfig
qc = PipelineQuantizationConfig(quant_backend="bitsandbytes_4bit",
                                quant_kwargs={"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": torch.bfloat16},
                                components_to_quantize=["transformer", "text_encoder"])
pipe = DiffusionPipeline.from_pretrained(a.model, dtype=torch.bfloat16, quantization_config=qc,
                                         cache_dir=os.path.expanduser("~/imagegen/models/hf"))
pipe.to("cuda"); pipe.set_progress_bar_config(disable=True)
load_s = round(time.time() - t0, 1)
seed = a.seed if a.seed is not None else secrets.randbelow(2**31)
t1 = time.time()
img = pipe(prompt=a.prompt, width=W, height=H, num_inference_steps=a.steps, guidance_scale=0.0,
           generator=torch.Generator("cuda").manual_seed(seed)).images[0]
from PIL import PngImagePlugin
meta = PngImagePlugin.PngInfo()
for k, v in (("prompt", a.prompt), ("seed", str(seed)), ("model", a.model)):
    meta.add_text(k, v)
img.save(a.out, pnginfo=meta)
print(json.dumps({"path": a.out, "seed": seed, "width": W, "height": H, "seconds": round(time.time() - t1, 1), "load_seconds": load_s}))
