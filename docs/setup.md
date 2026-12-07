# Setup

## 1. Hardware

Reference machine: laptop with RTX 4080 Laptop GPU (12 GB VRAM), i9-13900HX (32 threads), 32 GB RAM, 1 TB NVMe.

- **VRAM decides what is fast.** Anything that fits in VRAM runs at 60–80 tokens/s on this card;
  dense models that spill to the CPU drop to ~10 tokens/s. Mixture-of-experts models (like `qwen3.6:35b`)
  are the exception: only the active part needs to be fast.
- **Run it plugged in.** On battery the laptop GPU is limited to ~40 W and speeds roughly halve.
- 30 GB of system RAM is enough for one large model plus the services.

## 2. Install Ubuntu

Ubuntu Server 26.04 LTS, using the whole disk, with **"Install OpenSSH server"** ticked.
The default LVM layout only gives the root volume 100 GB; models need more:

```bash
sudo lvextend -r -l +100%FREE /dev/ubuntu-vg/ubuntu-lv
```

### Wi-Fi on Ubuntu Server
Server installs use netplan + systemd-networkd. `tools/` does not cover Wi-Fi; do it once:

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

If the adapter stays `DOWN`, check `cat /sys/class/rfkill/rfkill*/soft`. A `1` means the radio is
soft-blocked; on Lenovo laptops the Fn+airplane key toggles it. Unblock with
`echo 0 | sudo tee /sys/class/rfkill/rfkill*/soft`. See [troubleshooting](troubleshooting.md).

## 3. Optional: passwordless sudo

The installer and the agents' `sudo` steps prompt for your password unless you allow passwordless sudo.
The reference machine uses it; read [security](security.md) before you do the same:

```bash
echo "$USER ALL=(ALL) NOPASSWD:ALL" | sudo tee /etc/sudoers.d/$USER && sudo chmod 440 /etc/sudoers.d/$USER
```

## 4. Run the installer

```bash
git clone https://github.com/<you>/<this-repo>.git && cd <this-repo>
LID_IGNORE=1 ./install.sh          # LID_IGNORE=1: keep running with the lid closed
```

What it does, in order (each step can be read in `install.sh`):

1. Installs `git`, `docker.io`, `python3-numpy`, enables lingering for scheduled jobs.
2. Installs the recommended NVIDIA driver with `ubuntu-drivers` if none is loaded. Ubuntu ships these
   pre-signed, so they load with Secure Boot on. **Reboot afterwards.**
3. Installs Ollama, applies the 32K context / 30 min keep-alive override, pulls the models
   (`MODELS="..."` to choose, `SKIP_MODELS=1` to skip).
4. Starts SearXNG on `127.0.0.1:8888` with a generated secret.
5. Starts ntfy on port 8090 and generates a random topic in `~/.config/ntfy-topic`.
6. Copies `tools/` to `~/tools`, creates `~/memory`, `~/projects`, `~/jobs`.
7. Installs Node.js 22, Playwright MCP (into `~/.npm-global`) and headless Chromium (`SKIP_BROWSER=1` to skip).
8. Installs OpenCode, writes the config, agents and commands into `~/.config/opencode/`.
9. Generates a web password, installs and starts `opencode-web.service` on port 4096.
10. Installs `~/.llmrc` and hooks it into `~/.bashrc`.

Re-running is safe: secrets (web password, ntfy topic, SearXNG key) and your `tools/README.md` are kept;
the previous `opencode.json` is backed up.

## 5. Check it

```bash
llm-status                         # status box
ask "Say hello in five words"      # model answers
websearch "ubuntu 26.04" -n 3      # web search works
mem add "test note" -t test && mem search "test"
notify "hello from the harness"    # arrives on the phone once ntfy is set up
opencode mcp list                  # bob and pw connected
```

## 6. Phone and remote access

See [usage](usage.md#phone) and [remote access](remote-access.md).
