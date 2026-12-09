# Security

## What is exposed

- The server listens for SSH (and Tailscale, if you use it). Ollama, the proxy, Langfuse and its databases all
  bind to `127.0.0.1`. The Mac reaches them only through an SSH tunnel that also binds to `127.0.0.1`.
- No account, key or prompt goes to a hosted service. Langfuse's own telemetry is off and Pi runs with
  `PI_OFFLINE=1` (no automatic network activity such as catalog refreshes).
- Secrets: `~/langfuse/.env` and `~/ctx-proxy/langfuse.env` on the server, both mode 600. Neither is in this repository.
- Traces contain your prompts, file contents the agent read, and command output. They stay on the server for 7 days.

## `pi`: what the container limits

Pi has no permission prompts: the model can run any command its process can. Pattern-based allow and deny lists
do not contain a model (an earlier version of this project relied on them; a 9B model got root through a heredoc
piped to bash, and read private files through a variable path). So the boundary here is the operating system:

| The container gets | It does not get |
|---|---|
| The folder you started it in, read-write, at the same path | Your home folder, SSH keys, other projects, the keychain |
| Its own settings and sessions (`~/.pi/sandbox-agent`) | `pi-host`'s settings (`~/.pi/agent`) |
| The network | Docker's socket, new privileges (`no-new-privileges`) |

What that leaves open:

- **The mounted folder is writable.** The agent can delete or rewrite anything in it, including `.git`. Commit
  first, or work in a copy, when that matters.
- **The network is open.** A model that reads a secret from the folder can send it anywhere, and the container
  can reach services listening on the Mac through `host.docker.internal`. Do not start `pi` in a folder that
  holds credentials.
- **Files it writes run later with your rights** if you run them: a changed Makefile, test or git hook takes
  effect outside the container when you invoke it on the Mac.
- `pi` refuses to start in your home folder or `/`, so a slip cannot mount everything.

## `pi-host`: no boundary

`pi-host` runs as you. Use it when the task needs the whole machine and you are watching. It also loads skills
from `~/.agents/skills` if that folder exists, which the sandboxed command does not see.

## The server

The proxy runs as your user on the server and only forwards to Ollama; it executes nothing from requests.
Langfuse runs in Docker with generated passwords. The first Langfuse login is generated at setup and should be
changed after the first sign-in.
