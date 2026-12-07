"""bob-hub: dashboard, voice and image generation for the local LLM harness.

Runs as a user service on 127.0.0.1:8100; reach it through `tailscale serve` (HTTPS is
needed for the phone's microphone). Auth: HTTP basic with the OpenCode web password
(any user name), or `Authorization: Bearer <token>` from ~/.config/bob-hub/token for
local scripts and agent tools.
"""
import asyncio, base64, datetime as dt, gc, glob, io, json, os, re, secrets, shutil, sqlite3
import subprocess, threading, time, urllib.request
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

HOME = Path.home()
HERE = Path(__file__).resolve().parent
CFG = {
    "ollama": os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
    "opencode": os.environ.get("OPENCODE_URL", "http://127.0.0.1:4096"),
    "opencode_user": os.environ.get("OPENCODE_USER", os.environ.get("USER", "opencode")),
    "web_password_file": HOME / ".config/opencode/web-password",
    "token_file": HOME / ".config/bob-hub/token",
    "images": Path(os.environ.get("HUB_IMAGES", HOME / "images")),
    "models": Path(os.environ.get("HUB_MODELS", HERE / "models")),
    "image_model": os.environ.get("HUB_IMAGE_MODEL", "Tongyi-MAI/Z-Image-Turbo"),
    "image_idle_s": int(os.environ.get("HUB_IMAGE_IDLE", "60")),
    "stt_model": os.environ.get("HUB_STT_MODEL", "large-v3-turbo"),
    # auto = GPU when at least 1.6 GB of VRAM is free (0.3 s per clip), else CPU (~4 s per clip)
    "stt_device": os.environ.get("HUB_STT_DEVICE", "auto"),
    "stt_gpu_idle_s": int(os.environ.get("HUB_STT_GPU_IDLE", "120")),
    # 8 = the i9-13900HX's performance cores; adding efficiency cores made Whisper slower
    "stt_threads": int(os.environ.get("HUB_STT_THREADS", "8")),
    "tts_voice": os.environ.get("HUB_TTS_VOICE", "af_heart"),
    "bench_dir": HOME / "bench",
    "workdir": os.environ.get("HUB_WORKDIR", str(HOME / "projects")),
}
CFG["images"].mkdir(parents=True, exist_ok=True)


def _read(p):
    try:
        return Path(p).read_text().strip()
    except OSError:
        return ""


WEB_PASSWORD = _read(CFG["web_password_file"])
TOKEN = _read(CFG["token_file"])
if not TOKEN:
    CFG["token_file"].parent.mkdir(parents=True, exist_ok=True)
    TOKEN = secrets.token_urlsafe(32)
    CFG["token_file"].write_text(TOKEN + "\n")
    os.chmod(CFG["token_file"], 0o600)


def authorized(request: Request):
    h = request.headers.get("authorization", "")
    if h.startswith("Bearer ") and secrets.compare_digest(h[7:].strip(), TOKEN):
        return True
    if h.startswith("Basic ") and WEB_PASSWORD:
        try:
            _, pw = base64.b64decode(h[6:]).decode().split(":", 1)
        except Exception:
            pw = ""
        return secrets.compare_digest(pw, WEB_PASSWORD)
    return False


app = FastAPI(title="bob-hub", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def require_auth(request: Request, call_next):
    """Every path, the static page included, needs the password or the token."""
    if not authorized(request):
        return Response("authentication required", 401, {"WWW-Authenticate": 'Basic realm="bob-hub"'})
    return await call_next(request)


def http_json(url, data=None, method=None, headers=None, timeout=600):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method or ("POST" if body else "GET"))
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def sh(cmd, timeout=10):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


# ---------------------------------------------------------------- status

def gpu_status():
    out = sh(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw.average,enforced.power.limit",
              "--format=csv,noheader,nounits"])
    if not out:
        return None
    f = [x.strip() for x in out.splitlines()[0].split(",")]
    num = lambda x: float(x) if re.match(r"^[\d.]+$", x) else None
    return {"name": f[0], "util": num(f[1]), "mem_used": num(f[2]), "mem_total": num(f[3]),
            "temp": num(f[4]), "power": num(f[5]), "power_limit": num(f[6])}


def power_status():
    ac = None
    for p in glob.glob("/sys/class/power_supply/A*/online"):
        ac = _read(p) == "1"
    bat = None
    for p in glob.glob("/sys/class/power_supply/BAT*/capacity"):
        bat = int(_read(p) or 0)
    return {"ac": ac, "battery": bat, "profile": _read("/sys/firmware/acpi/platform_profile") or sh(["powerprofilesctl", "get"]) or None}


def system_status():
    mem = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":")
        mem[k] = int(v.split()[0]) // 1024
    du = shutil.disk_usage("/")
    return {"load": os.getloadavg(), "cpus": os.cpu_count(),
            "ram_used": mem["MemTotal"] - mem["MemAvailable"], "ram_total": mem["MemTotal"],
            "disk_used": du.used // 2**30, "disk_total": du.total // 2**30,
            "uptime_h": round(float(_read("/proc/uptime").split()[0]) / 3600, 1)}


def ollama_loaded():
    try:
        ps = http_json(CFG["ollama"] + "/api/ps", timeout=3)
        return [{"name": m["name"], "vram_gb": round(m.get("size_vram", 0) / 2**30, 1),
                 "size_gb": round(m.get("size", 0) / 2**30, 1), "until": m.get("expires_at")}
                for m in ps.get("models", [])]
    except Exception:
        return None


def check_url(url):
    try:
        urllib.request.urlopen(url, timeout=2)
        return True
    except urllib.error.HTTPError as e:
        return e.code < 500
    except Exception:
        return False


def services():
    def active(unit, user=False):
        return sh(["systemctl"] + (["--user"] if user else []) + ["is-active", unit]) == "active"
    return {"ollama": active("ollama"), "opencode-web": active("opencode-web"),
            "searxng": check_url("http://127.0.0.1:8888/healthz"),
            "ntfy": check_url("http://127.0.0.1:8090/v1/health"),
            "tailscale": active("tailscaled")}


def jobs():
    out = []
    try:
        timers = json.loads(sh(["systemctl", "--user", "list-timers", "--all", "--output=json"]) or "[]")
    except json.JSONDecodeError:
        timers = []
    for t in timers:
        unit = t.get("unit", "")
        if not unit.startswith("agentjob-"):
            continue
        name = unit[len("agentjob-"):-len(".timer")]
        logs = sorted(glob.glob(str(HOME / f"jobs/logs/{name}-*.md")))
        last = None
        if logs:
            txt = _read(logs[-1])
            m = re.search(r"exit=(\d+)\s*$", txt)
            last = {"file": os.path.basename(logs[-1]), "exit": int(m.group(1)) if m else None,
                    "tail": txt[-400:]}
        nxt = t.get("next")
        out.append({"name": name, "next": dt.datetime.fromtimestamp(nxt / 1e6).isoformat(timespec="minutes") if nxt else None,
                    "last": last})
    return out


def token_use(days=7):
    db = HOME / ".local/share/opencode/opencode.db"
    if not db.exists():
        return None
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        since = int((time.time() - days * 86400) * 1000)
        rows = c.execute("""
            select date(time_created/1000,'unixepoch','localtime') d,
                   json_extract(data,'$.modelID') m,
                   sum(json_extract(data,'$.tokens.input')), sum(json_extract(data,'$.tokens.output')),
                   sum(json_extract(data,'$.tokens.cache.read')), count(*)
            from message where json_extract(data,'$.role')='assistant' and time_created > ?
            group by d, m order by d""", (since,)).fetchall()
        sessions = c.execute("select count(*) from session where time_created > ?", (since,)).fetchone()[0]
        c.close()
    except sqlite3.Error as e:
        return {"error": str(e)}
    by_day, by_model = {}, {}
    for d, m, i, o, cr, n in rows:
        i, o, cr = i or 0, o or 0, cr or 0
        day = by_day.setdefault(d, {"day": d, "input": 0, "output": 0, "cached": 0, "calls": 0})
        day["input"] += i; day["output"] += o; day["cached"] += cr; day["calls"] += n
        mm = by_model.setdefault(m or "?", {"model": m, "input": 0, "output": 0, "calls": 0})
        mm["input"] += i + cr; mm["output"] += o; mm["calls"] += n
    return {"days": list(by_day.values()), "models": list(by_model.values()), "sessions": sessions}


def memory_stats():
    db = HOME / "memory/.index.sqlite"
    notes = len(glob.glob(str(HOME / "memory/*.md")))
    if not db.exists():
        return {"notes": notes, "chunks": 0}
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
        rows = dict(c.execute("select kind, count(*) from chunks group by kind").fetchall())
        srcs = c.execute("select count(distinct source) from chunks").fetchone()[0]
        c.close()
    except sqlite3.Error:
        rows, srcs = {}, 0
    return {"notes": notes, "chunks": sum(rows.values()), "by_kind": rows, "sources": srcs}


def bench_latest():
    files = sorted(glob.glob(str(CFG["bench_dir"] / "results/*.json")))
    if not files:
        return None
    try:
        d = json.loads(Path(files[-1]).read_text())
        return {"file": os.path.basename(files[-1]), "time": d.get("time"), "summary": d.get("summary")}
    except Exception:
        return None


@app.get("/api/status")
def status():
    return {"time": dt.datetime.now().isoformat(timespec="seconds"), "gpu": gpu_status(), "power": power_status(),
            "system": system_status(), "loaded": ollama_loaded(), "image_pipeline": IMG.state(),
            "services": services(), "jobs": jobs(), "tokens": token_use(), "memory": memory_stats(),
            "bench": bench_latest()}


@app.post("/api/unload")
def unload():
    freed = unload_ollama()
    IMG.unload()
    return {"unloaded": freed}


def unload_ollama():
    names = [m["name"] for m in (ollama_loaded() or [])]
    for n in names:
        try:
            http_json(CFG["ollama"] + "/api/generate", {"model": n, "keep_alive": 0}, timeout=30)
        except Exception:
            pass
    return names


# ---------------------------------------------------------------- speech

def decode_audio(path, rate=16000):
    """Any audio/video file -> 16 kHz mono float32, via ffmpeg (avoids PyAV version issues)."""
    import numpy as np
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1",
                        "-ar", str(rate), "-"], capture_output=True, timeout=600)
    if p.returncode:
        raise HTTPException(400, "could not decode audio: " + p.stderr.decode(errors="replace")[-300:])
    return np.frombuffer(p.stdout, dtype=np.float32)


class Speech:
    def __init__(self):
        self.stt = {}          # device -> WhisperModel
        self.tts = None
        self.lock = threading.Lock()
        self.gpu_last = 0
        threading.Thread(target=self._idle_loop, daemon=True).start()

    def _idle_loop(self):
        while True:
            time.sleep(20)
            if "cuda" in self.stt and time.time() - self.gpu_last > CFG["stt_gpu_idle_s"]:
                with self.lock:
                    self.stt.pop("cuda", None)
                    gc.collect()

    def _device(self):
        want = CFG["stt_device"]
        if want != "auto":
            return want
        if "cuda" in self.stt:
            return "cuda"
        g = gpu_status()
        return "cuda" if g and g["mem_total"] - g["mem_used"] >= 1600 else "cpu"

    def transcribe(self, path):
        audio = decode_audio(path)
        with self.lock:
            dev = self._device()
            if dev not in self.stt:
                from faster_whisper import WhisperModel
                self.stt[dev] = WhisperModel(CFG["stt_model"], device=dev,
                                             compute_type="int8" if dev == "cpu" else "int8_float16",
                                             cpu_threads=CFG["stt_threads"],
                                             download_root=str(CFG["models"] / "whisper"))
            t0 = time.time()
            segs, info = self.stt[dev].transcribe(audio, beam_size=1, vad_filter=True)
            text = " ".join(s.text.strip() for s in segs).strip()
            if dev == "cuda":
                self.gpu_last = time.time()
        return {"text": text, "language": info.language, "duration": round(info.duration, 1),
                "device": dev, "seconds": round(time.time() - t0, 2)}

    def speak(self, text, voice=None, speed=1.0):
        import soundfile as sf
        with self.lock:
            if self.tts is None:
                from kokoro_onnx import Kokoro
                d = CFG["models"] / "kokoro"
                self.tts = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
            samples, rate = self.tts.create(text, voice=voice or CFG["tts_voice"], speed=speed, lang="en-us")
        buf = io.BytesIO()
        sf.write(buf, samples, rate, format="WAV")
        return buf.getvalue()


SPEECH = Speech()


def speakable(text):
    """Strip markdown and code so the voice reads prose only."""
    text = re.sub(r"```.*?```", " (code omitted) ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "a link", text)
    text = re.sub(r"^[#>\-*|+ ]+", "", text, flags=re.M)
    text = re.sub(r"[*_#|]+", "", text)
    return re.sub(r"\s+", " ", text).strip()[:1500]


@app.post("/api/stt")
async def stt(audio: UploadFile = File(...)):
    tmp = Path(f"/tmp/hub-stt-{secrets.token_hex(4)}-{Path(audio.filename or 'a.webm').name}")
    tmp.write_bytes(await audio.read())
    try:
        return await asyncio.to_thread(SPEECH.transcribe, tmp)
    finally:
        tmp.unlink(missing_ok=True)


@app.post("/api/tts")
async def tts(request: Request):
    body = await request.json()
    text = speakable(body.get("text", ""))
    if not text:
        raise HTTPException(400, "no text")
    wav = await asyncio.to_thread(SPEECH.speak, text, body.get("voice"), float(body.get("speed", 1.0)))
    return Response(wav, media_type="audio/wav")


# ---------------------------------------------------------------- agent chat (OpenCode server)

VOICE_SYSTEM = ("This is a spoken conversation: the user talks through a microphone and hears your reply "
                "read aloud. You run on the user's own machine and have a bash tool: for anything about this "
                "machine (GPU, temperature, disk, services, files, jobs) run a command and report the real "
                "value; never say you lack access. Only say you did something if you called the tool for it. "
                "Answer in at most three short sentences of plain speech: no markdown, lists, tables or code.")


def oc(path, data=None, method=None):
    pw = WEB_PASSWORD
    hdr = {"Authorization": "Basic " + base64.b64encode(f"{CFG['opencode_user']}:{pw}".encode()).decode()}
    sep = "&" if "?" in path else "?"
    return http_json(f"{CFG['opencode']}{path}{sep}directory={CFG['workdir']}", data, method, hdr, timeout=900)


@app.get("/api/agents")
def agents():
    try:
        lst = oc("/agent")
        return [{"name": a["name"], "mode": a.get("mode"), "description": (a.get("description") or "")[:120]}
                for a in lst if a.get("mode") in ("primary", "all") and not a.get("hidden")]
    except Exception as e:
        raise HTTPException(502, f"OpenCode not reachable: {e}")


@app.post("/api/chat")
async def chat(request: Request):
    b = await request.json()
    text, agent, sid = b.get("text", "").strip(), b.get("agent") or "quick", b.get("session")
    if not text:
        raise HTTPException(400, "no text")

    def run():
        IMG.unload()   # the agent's chat model needs the GPU
        s = sid
        if not s:
            s = oc("/session", {"title": "Voice: " + text[:40]})["id"]
        msg = {"agent": agent, "parts": [{"type": "text", "text": text}]}
        if b.get("voice", True):
            msg["system"] = VOICE_SYSTEM
        r = oc(f"/session/{s}/message", msg)
        parts = r.get("parts", []) if isinstance(r, dict) else []
        reply = "\n".join(p.get("text", "") for p in parts if p.get("type") == "text").strip()
        info = r.get("info", {}) if isinstance(r, dict) else {}
        # tool calls can sit in earlier steps of the turn: collect from every message after the last user message
        tools = []
        try:
            hist = oc(f"/session/{s}/message")
            last_user = max(i for i, m in enumerate(hist) if m["info"]["role"] == "user")
            tools = [p.get("tool") for m in hist[last_user + 1:] for p in m.get("parts", []) if p.get("type") == "tool"]
        except Exception:
            pass
        return {"session": s, "reply": reply or "(no text reply)", "tools": tools,
                "model": info.get("modelID"), "tokens": info.get("tokens")}

    try:
        return await asyncio.to_thread(run)
    except urllib.error.HTTPError as e:
        raise HTTPException(502, f"OpenCode error {e.code}: {e.read()[:300]!r}")


# ---------------------------------------------------------------- images

class ImageGen:
    def __init__(self):
        self.pipe = None
        self.lock = threading.Lock()
        self.last_used = 0
        self.loading = False
        threading.Thread(target=self._idle_loop, daemon=True).start()

    def state(self):
        return {"loaded": self.pipe is not None, "loading": self.loading, "model": CFG["image_model"],
                "idle_unload_s": CFG["image_idle_s"]}

    def _idle_loop(self):
        while True:
            time.sleep(30)
            if self.pipe is not None and time.time() - self.last_used > CFG["image_idle_s"]:
                self.unload(only_if_idle=True)

    def unload(self, only_if_idle=False):
        with self.lock:
            if only_if_idle and time.time() - self.last_used <= CFG["image_idle_s"]:
                return   # used again while we waited for the lock
            self._free()

    def _free(self):
        if self.pipe is None:
            return
        self.pipe = None
        gc.collect()
        import torch
        torch.cuda.empty_cache()

    def _load(self):
        import torch
        from diffusers import DiffusionPipeline
        from diffusers.quantizers import PipelineQuantizationConfig
        self.loading = True
        try:
            unload_ollama()   # the chat model and the image model don't both fit in 12 GB
            qc = PipelineQuantizationConfig(
                quant_backend="bitsandbytes_4bit",
                quant_kwargs={"load_in_4bit": True, "bnb_4bit_quant_type": "nf4",
                              "bnb_4bit_compute_dtype": torch.bfloat16},
                components_to_quantize=["transformer", "text_encoder"])
            pipe = DiffusionPipeline.from_pretrained(CFG["image_model"], dtype=torch.bfloat16,
                                                     quantization_config=qc,
                                                     cache_dir=str(CFG["models"] / "hf"))
            pipe.to("cuda")
            pipe.set_progress_bar_config(disable=True)
            self.pipe = pipe
        finally:
            self.loading = False

    def generate(self, prompt, width=1024, height=1024, steps=9, seed=None, keep=False):
        """keep=False frees the GPU right after (agents and scripts need their chat model back);
        keep=True leaves the pipeline loaded for HUB_IMAGE_IDLE seconds (the Images tab)."""
        import torch
        with self.lock:
            self.last_used = time.time()
            if self.pipe is None:
                self._load()
            else:
                unload_ollama()
            seed = int(seed) if seed not in (None, "") else secrets.randbelow(2**31)
            t0 = time.time()
            img = self.pipe(prompt=prompt, width=width, height=height, num_inference_steps=steps,
                            guidance_scale=0.0, generator=torch.Generator("cuda").manual_seed(seed)).images[0]
            secs = round(time.time() - t0, 1)
            self.last_used = time.time()
            if keep:
                torch.cuda.empty_cache()   # drop cached activations, keep the weights
            else:
                self._free()
        from PIL import PngImagePlugin
        meta = PngImagePlugin.PngInfo()
        meta.add_text("prompt", prompt)
        meta.add_text("seed", str(seed))
        meta.add_text("model", CFG["image_model"])
        slug = re.sub(r"[^a-z0-9]+", "-", prompt.lower())[:40].strip("-") or "image"
        path = CFG["images"] / f"{dt.datetime.now():%Y%m%d-%H%M%S}-{slug}.png"
        img.save(path, pnginfo=meta)
        return {"path": str(path), "file": path.name, "seed": seed, "seconds": secs, "width": width, "height": height}


IMG = ImageGen()


@app.post("/api/image")
async def image(request: Request):
    b = await request.json()
    prompt = (b.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(400, "no prompt")
    w = max(256, min(1536, int(b.get("width", 1024)) // 64 * 64))
    h = max(256, min(1536, int(b.get("height", 1024)) // 64 * 64))
    steps = max(1, min(20, int(b.get("steps", 9))))
    return await asyncio.to_thread(IMG.generate, prompt, w, h, steps, b.get("seed"), bool(b.get("keep", False)))


@app.get("/api/images")
def images(limit: int = 60):
    files = sorted(CFG["images"].glob("*.png"), reverse=True)[:limit]
    out = []
    for f in files:
        prompt = ""
        try:
            from PIL import Image
            with Image.open(f) as im:
                prompt = im.text.get("prompt", "")
        except Exception:
            pass
        out.append({"file": f.name, "prompt": prompt})
    return out


@app.get("/img/{name}")
def img(name: str):
    p = (CFG["images"] / name).resolve()
    if p.parent != CFG["images"].resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ---------------------------------------------------------------- bench results

@app.get("/api/bench")
def bench():
    files = sorted(glob.glob(str(CFG["bench_dir"] / "results/*.json")), reverse=True)[:10]
    out = []
    for f in files:
        try:
            d = json.loads(Path(f).read_text())
            out.append({"file": os.path.basename(f), "time": d.get("time"), "summary": d.get("summary")})
        except Exception:
            pass
    return out


app.mount("/", StaticFiles(directory=HERE / "static", html=True), name="static")
