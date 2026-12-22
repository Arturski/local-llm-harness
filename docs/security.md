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
  can reach services listening on the Mac through `host.docker.internal`, including the tunnel to the model
  server. Do not start `pi` in a folder that holds credentials.
- **The model server's management API is closed to it.** Through the tunnel an agent could otherwise delete or
  download models, or create a model with its own built-in instructions under an existing name, which every later
  session, `pi-host` included, would then follow. The context proxy passes on only what agents use and refuses the
  rest with 403. The direct tunnel to Ollama (port 11436, used for routing and benchmarks) is not filtered, so keep
  it on `127.0.0.1` on the Mac; the container reaches it only through `host.docker.internal`, like any other
  service on the Mac.
- **The offline library is readable from the sandbox.** The tunnel also carries port 8090 (`kiwix-serve`). It only
  serves pages from its own files: it cannot change them, and it does not fetch anything from the internet
  (`--blockexternal`). Port 8091 (`pdfserve.py`) is the search index of the library's PDF books; it opens its
  database read-only and makes no outside requests either.
- **Files it writes run later with your rights** if you run them: a changed Makefile, test or git hook takes
  effect outside the container when you invoke it on the Mac.
- `pi` refuses to start in your home folder or `/`, so a slip cannot mount everything.
- **The image includes headless Chromium**, for the `check_page` tool. It runs inside the container, as the
  same user as everything else there, without Chromium's own sandbox (`--no-sandbox`: a container without extra
  privileges cannot provide one). A page the model opens can do what the model's own commands can: reach the
  network and the mounted folder, nothing more.

## What the extensions store

The optional extensions ([extensions.md](extensions.md)) write plain files in Pi's settings folder
(`~/.pi/sandbox-agent` for `pi`, `~/.pi/agent` for `pi-host`):

| Folder or file | Holds | Leaves the machine |
|---|---|---|
| `notes/` | The model's working notes, one file per session | Only inside prompts to your own model server, and so in its traces for 7 days |
| `memory/` | Facts the model saved for later sessions, with the project folder they belong to | The same |
| `playbook.md`, `playbook-proposals.md` | Lessons you approved, and ones waiting for you | The same |

- **Memory is written by a model on its own judgement.** It can save something you said in passing. The files
  are short and readable: look through `memory/` now and then, and delete what should not be there.
- **`pi` and `pi-host` do not share memory.** A sandboxed session sees only memories saved by sandboxed
  sessions, scoped to its own folder plus the ones marked global. Sharing the folder would hand the sandbox
  what was learned outside it.
- **A memory or a lesson is an instruction to future sessions.** A model that reads hostile text (a web page,
  a file in a cloned repository) could be talked into saving it. Memories take effect without review, which
  is why they are plain files you can audit; lessons never take effect until you approve them
  (`pi-playbook approve`), and tidy-ups of memory are only ever proposals (`pi-memory-consolidate`).
- **The optional nightly tidy-up runs unattended.** With `PI_MEMORY_NIGHTLY=1` a launchd job sends the stored
  memories to your own model server once a night and writes proposals beside them. It runs as you, outside
  the sandbox, but it runs no tools and executes nothing the model returns: the reply is parsed as a list of
  proposals, and any that name a file that does not exist are dropped. Nothing is merged, archived or deleted
  until you apply a proposal yourself.

## The harness service (`server/harness/`)

It listens on `127.0.0.1` and the Tailscale address, port 11437, and wants a key on every call but `/health`. Its jobs
get less than `pi` does: no route to the internet, the LAN or the server itself, only the model proxy and the offline
library through a relay, and a memory limit. Checked from inside: internet, router, SSH, the service itself, Langfuse
and Ollama's own port are all unreachable. It installs every commit of `main` that passes its tests, and those run as
your user, outside any sandbox: whoever can merge to `main` can run code on the server.

## `pi-host`: no boundary

`pi-host` runs as you. Use it when the task needs the whole machine and you are watching. It also loads skills
from `~/.agents/skills` if that folder exists, which the sandboxed command does not see.

## The server

The proxy runs as your user on the server and only forwards to Ollama; it executes nothing from requests.
Langfuse runs in Docker with generated passwords. The first Langfuse login is generated at setup and should be
changed after the first sign-in.
