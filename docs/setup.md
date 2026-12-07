# Setup

Two machines: the **server** (Ubuntu + NVIDIA GPU) serves models; the **Mac** runs the harness.
Set up the server first.

## Server

### 1. Hardware

Reference machine: laptop with RTX 4080 Laptop GPU (12 GB VRAM), i9-13900HX (32 threads), 32 GB RAM, 1 TB NVMe.

- **VRAM decides what is fast.** Anything that fits in VRAM runs at 60–80 tokens/s on this card;
  dense models that spill to the CPU drop to ~10 tokens/s. Mixture-of-experts models (like `qwen3.6:35b`)
  are the exception: only the active part needs to be fast.
- **Run it plugged in.** On battery the laptop GPU is limited to ~40 W and speeds roughly halve.

### 2. Install Ubuntu

Ubuntu Server 26.04 LTS, using the whole disk, with **"Install OpenSSH server"** ticked.
The default LVM layout only gives the root volume 100 GB; models need more:

```bash
sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv
```

#### Wi-Fi on Ubuntu Server
Server installs use netplan + systemd-networkd. Do it once (type the password yourself; don't commit the file):

```bash
sudo tee /etc/netplan/60-wifi.yaml >/dev/null <<'EOF'
network:
  version: 2
  wifis:
    wlp0s20f3:                    # your interface: ip -br link
      dhcp4: true
      optional: true
      regulatory-domain: "NL"     # your country code
      access-points:
        "YOUR-SSID":
          password: "YOUR-PASSWORD"
EOF
sudo chmod 600 /etc/netplan/60-wifi.yaml && sudo netplan apply
```

If the adapter stays `DOWN`, see [troubleshooting](troubleshooting.md#wi-fi-adapter-stays-down).

### 3. SSH key from the Mac

```bash
ssh-copy-id you@server       # on the Mac
ssh you@server true          # must work without a password
```

### 4. Run the server installer

```bash
git clone https://github.com/Arturski/local-llm-harness.git && cd local-llm-harness
LID_IGNORE=1 IMAGES=1 ./server/install.sh
```

What it does (read `server/install.sh`):

1. Installs `curl`, `git`, `zstd` and `ubuntu-drivers-common`.
2. Installs the recommended NVIDIA driver if none is loaded. Ubuntu ships these pre-signed, so they load with
   Secure Boot on. **Reboot afterwards.**
3. Installs Ollama on `127.0.0.1:11434`, applies the 32K context / 30-minute keep-alive override, pulls the
   models, and gives the two 9Bs a 64K window (`num_ctx` baked into the model; re-run after an `ollama pull` of them) (`MODELS="..."` to choose, `SKIP_MODELS=1` to skip).
4. With `IMAGES=1`: creates `~/imagegen` (Python venv, ~5 GB of packages) and downloads Z-Image-Turbo (~30 GB).
   Nothing runs until an image is requested.
5. Installs OpenCode with a plain local config, for working on the server directly.
6. Installs `~/.llmrc` (status box and shortcuts) and hooks it into `~/.bashrc`.
7. With `LID_IGNORE=1`: ignores the lid switch and masks suspend.

The server needs nothing else. Optional: [Tailscale](remote-access.md) to reach it from anywhere.

### Optional: passwordless sudo
The installer prompts for your password at each `sudo` unless you allow passwordless sudo. Agents run on the Mac,
not the server, so this no longer gives agents root; it is only convenience for you.

## Mac

### 1. Prerequisites

- [Homebrew](https://brew.sh)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/), running (for web search; `SKIP_SEARCH=1` to skip)
- Node.js (`brew install node`; for the browser agent; `SKIP_BROWSER=1` to skip)
- [OpenCode](https://opencode.ai): `curl -fsSL https://opencode.ai/install | bash`
- No Ollama running on the Mac: the tunnel needs port 11434.

### 2. Run the harness installer

```bash
git clone https://github.com/Arturski/local-llm-harness.git && cd local-llm-harness
BOB_HOST=you@server ./harness/install.sh
```

`BOB_HOST` is anything `ssh` accepts: `you@192.168.1.20`, `you@bob.local`, a `~/.ssh/config` alias, or a Tailscale name.
It is saved in `~/harness/config/bob-host`, so re-runs don't need it.

What it does (read `harness/install.sh`):

1. Checks that it can reach Ollama on the server over SSH.
2. Creates `~/harness` and copies the tools (keeping lines agents added to `tools/README.md`); installs `uv`.
3. Installs and starts the launchd tunnel `local.harness.bob-tunnel` (`localhost:11434` → the server).
4. Starts SearXNG in Docker on `127.0.0.1:8888` with a generated secret.
5. Installs Playwright MCP and its Chromium.
6. Writes OpenCode's config, agents, commands and `AGENTS.md` into `~/.config/opencode/` (the old
   `opencode.json` is backed up).
7. Adds `~/harness/shell.zsh` to `~/.zshrc`.
8. Builds the memory index.

### 3. Check it

Open a new terminal:

```bash
bob status                         # server: GPU, power, tunnel, loaded models
ask "Say hello in five words"      # a model answers through the tunnel
websearch "ubuntu 26.04" -n 3      # web search works
mem add "test note" -t test && mem search "test"
notify "hello"                     # macOS notification
opencode mcp list                  # harness and pw connected
harness-test                       # everything, end to end (~15 minutes)
```

### Phone notifications (optional)
`notify` also posts to an [ntfy](https://ntfy.sh) topic URL if you put one in `~/harness/config/ntfy-url`
(for example `https://ntfy.sh/<long-random-topic>`). Anyone who knows the topic can read it, so make it unguessable.
