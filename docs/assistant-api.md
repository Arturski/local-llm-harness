# Integration guide: the harness as a chat tool

This is for the developer of an app that wants to hand work to the harness: a coding and research agent that runs on a
private GPU server with a local model. Your app sends a request, the agent works on it in its own folder with a shell,
Python and an offline reference library, and your app gets back an answer and any files it made.

It is a **job API, not a chat completion**. A small question takes about 20 seconds, a real job up to an hour. Jobs run
one at a time, because there is one GPU. Build for "started, here is what it is doing, here is the result".

## What you need from the owner

| Setting | Value |
|---|---|
| `HARNESS_URL` | `http://<server's Tailscale name or address>:11437` |
| `HARNESS_KEY` | your app's key |

- **Call it from your backend, never from the phone.** The key lets its holder run jobs and read their files.
- **Your backend must be on the owner's Tailscale network.** The service does not listen on the internet or the LAN.
  Plain `http` is fine here: Tailscale encrypts the connection. If the owner's access policy limits your machine, it
  has to allow this server's TCP port 11437.

Check the connection. The first call needs no key; the second lists models, modes and profiles:

```bash
curl "$HARNESS_URL/health"
curl -H "Authorization: Bearer $HARNESS_KEY" "$HARNESS_URL/v1/info"
```

## The flow

```
user ──> your assistant ──(tool call)──> your backend ──POST /v1/jobs──> harness
                                              │  202: job id, chat id
                                              ├──GET /v1/jobs/ID/events──> live steps for the UI
                                              └──GET /v1/jobs/ID?wait=50─> the finished job: answer, report, files
```

## Tool definitions for your assistant's model

Give your model these tools. `input_schema` is Anthropic's name for the field; for OpenAI-style APIs wrap each one as
`{"type": "function", "function": {"name", "description", "parameters"}}` with the same schema.

```json
[
  {
    "name": "harness_start",
    "description": "Hand a task to the local agent, which works in its own folder with a shell and Python on a private server. Use it for work on files, code, data and calculations, or when the user asks for the local agent. It has no internet access and does not see this conversation, so put everything it needs in the message. Returns a job_id and a chat_id at once; the work continues in the background. To continue earlier work, pass its chat_id: the files and the conversation are still there.",
    "input_schema": {
      "type": "object",
      "properties": {
        "message": {"type": "string", "description": "The complete task in plain words: what to do, with what, and what to give back."},
        "mode": {"type": "string", "enum": ["quick", "deep"], "description": "quick: a question or small task, minutes at most. deep: a real job on files that should be checked and reported on, up to an hour. Default quick."},
        "chat_id": {"type": "string", "description": "Only to continue earlier work."}
      },
      "required": ["message"]
    }
  },
  {
    "name": "harness_check",
    "description": "Look at a job started with harness_start: its status, latest step and, when finished, its answer. Use it when the user asks how it is going, not in a loop.",
    "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}
  },
  {
    "name": "harness_cancel",
    "description": "Stop a job. Only when the user asks for it.",
    "input_schema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}
  }
]
```

How to handle them:

- **`harness_start`**: call `POST /v1/jobs`. For `quick`, wait up to about 50 seconds with `?wait=50` and return the
  answer as the tool result if it is there. Otherwise return `{"job_id", "chat_id", "status"}`, so that your model can
  say the work has started, and follow the job from your backend.
- **When a followed job ends**, put its answer into the conversation yourself (a new message, a push notification).
  Do not make the model poll.
- **Keep the `chat_id`** with your conversation, so that "now make it a PDF" reaches the same files.
- **Attach files from your backend**, not through the model: add them to `files` when the user has uploaded something.

## Endpoints

All except `/health` need `Authorization: Bearer <key>`. Bodies and replies are JSON. A key sees only its own jobs and chats.

### `POST /v1/jobs`: start a job

| Field | | |
|---|---|---|
| `message` | required | The task, up to 90,000 bytes. Send longer material as a file. |
| `mode` | `quick` | `quick` (15 minutes, at most 30) or `deep` (60, at most 120). |
| `chat_id` | a new chat | Continue this chat: same files, and the agent is told what was said before. |
| `files` | none | Up to 200 of `{"path": "in/data.csv", "text": "..."}` or `{"path", "base64"}`; 20 MB each, 30 MB for the whole request. Paths are relative. An existing file with the same path is replaced. |
| `minutes` | the mode's | Time limit for this job. |
| `profile` | chosen for you | A specialist from `/v1/info`. `quick` picks one from the message, `deep` uses `developer`. |
| `model` | the owner's | One of `models` in `/v1/info`. Leave it out: changing the model makes everyone wait for a reload. |

Send an `Idempotency-Key` header (any unique string per user action). If a request is repeated after a dropped
connection, you get the first job back (status 200) and not a second one.

```bash
curl -X POST "$HARNESS_URL/v1/jobs" -H "Authorization: Bearer $HARNESS_KEY" -H "Idempotency-Key: msg-8812" \
  -d '{"message": "On which day do till and bank differ?", "files": [{"path": "sales.csv", "text": "day,till,bank\n2026-12-01,120.50,120.50\n2026-12-02,98.00,89.00\n"}]}'
```

The reply (202) is the job.

### The job

```json
{
  "id": "j_…", "chat_id": "c_…", "status": "done", "mode": "quick", "profile": "accountant", "model": null,
  "created": "2026-12-22T22:56:01Z", "started": "2026-12-22T22:56:01Z", "finished": "2026-12-22T22:56:19Z",
  "position": 0, "steps": 2, "last_step": "bash: python3 -c …",
  "answer": "They differ on 2026-12-02, by 9.00.",
  "report": null,
  "files": [{"path": "diff.csv", "bytes": 32}],
  "error": null
}
```

- `status`: `queued` → `running` → `done`, `failed` or `cancelled`. `position` is its place in the queue (1 = next).
- `answer` is Markdown. `report` is the full REPORT.md that a `deep` job normally writes: show the answer in the chat and
  offer the report behind it.
- `files` are the files this job made or changed. A deep job also leaves its working notes there (NOTES.md, PLAN.md,
  FINDINGS.md); you may want to hide those.
- **`done` can come with an `error`** whose code is `stopped_early`: the time or steps ran out and the answer is what
  the agent had. Show both.

### Following and stopping

| Call | |
|---|---|
| `GET /v1/jobs/ID?wait=50` | The job. With `wait` (at most 60 seconds) the reply comes as soon as it ends, or after that time. Set your HTTP client's timeout above it. |
| `GET /v1/jobs/ID/events` | Server-sent events: `status` (`status`, `position`), `step` (`n`, `at_s`, `tool`, `text`), and `done` with the whole job, after which the stream closes. To pick up after a break, send `Last-Event-ID` or `?after=N`. |
| `POST /v1/jobs/ID/cancel` | Stops it. Files made so far stay in the chat. |
| `POST /v1/jobs/ID/resume` | Starts a new job in the same workspace with the original request after a failure or early stop. Send an empty body. Repeating the request returns the same resumed job. |

### Chats and files

| Call | |
|---|---|
| `GET /v1/chats/ID` | The questions, answers and files of a chat. |
| `GET /v1/chats/ID/files/PATH` | One file, as a download. |
| `DELETE /v1/chats/ID` | Deletes the chat, its jobs and its files for good. Nothing is deleted by itself, so call this when your user deletes the conversation. |

### Errors

`{"error": {"code": "…", "message": "…"}}`. The message is meant for you, not for the user.

| Status | Code | What to do |
|---|---|---|
| 400 | `bad_request`, `bad_path` | Fix the request. |
| 401 | `unauthorized` | Wrong or missing key. |
| 404 | `no_such_job`, `no_such_chat`, `no_such_file` | It is gone, or belongs to another key. |
| 409 | `chat_busy` | This chat already has a job; wait for it or cancel it. |
| 413 | `too_large` | Send less. |
| 429 | `queue_full` | Try again in a minute. |

A job that `failed` has an `error` too: `no_answer`, `timeout`, `turns` or `loop` (the agent got nowhere; offer to try
again), `interrupted` (the service restarted; send it again), `internal`.

If the server does not answer at all, it is off or being updated. Retry for a minute, then say the local agent is offline.

## Working example

Node 18 or newer, no packages. `harness.mjs`:

```js
const { HARNESS_URL, HARNESS_KEY } = process.env;

async function call(method, path, body, headers = {}) {
  const res = await fetch(HARNESS_URL + path, {
    method,
    headers: { Authorization: `Bearer ${HARNESS_KEY}`, ...headers },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(70_000),
  });
  const data = await res.json();
  if (!res.ok) throw Object.assign(new Error(data.error.message), { code: data.error.code, status: res.status });
  return data;
}

export const start = (job, idempotencyKey = crypto.randomUUID()) =>
  call("POST", "/v1/jobs", job, { "Idempotency-Key": idempotencyKey });
export const check = (id, wait = 0) => call("GET", `/v1/jobs/${id}?wait=${wait}`);
export const cancel = (id) => call("POST", `/v1/jobs/${id}/cancel`);

/** Follow a job to its end; onStep gets each new step's text. A dropped connection is retried. */
export async function follow(id, onStep = () => {}) {
  let last = null, failures = 0;
  for (;;) {
    try {
      const job = await check(id, 5);
      failures = 0;
      if (job.last_step && job.last_step !== last) onStep((last = job.last_step), job);
      if (!["queued", "running"].includes(job.status)) return job;
    } catch (e) {
      if (e.status || ++failures > 12) throw e; // an answer from the API is final; a network error is not
      await new Promise((r) => setTimeout(r, 5000));
    }
  }
}

/** What your backend runs when the assistant's model calls one of the tools. */
export async function handleTool(name, input, { onFinished } = {}) {
  if (name === "harness_check") return check(input.job_id);
  if (name === "harness_cancel") return cancel(input.job_id);
  const job = await start(input);
  const now = input.mode === "deep" ? job : await check(job.id, 50);
  if (!["queued", "running"].includes(now.status)) return now;
  follow(job.id).then(onFinished, onFinished); // post the result into the conversation when it is there
  return { job_id: job.id, chat_id: job.chat_id, status: now.status, position: now.position };
}
```

After a restart of your backend, go through the jobs you had not seen the end of and call `follow` again: the jobs
themselves are kept on the server.

## Good to know

- **The agent has no internet.** It cannot browse, install packages or call APIs. It can look things up in an offline
  library (Wikipedia, Stack Exchange and others). Fetch anything else in your backend and attach it as a file.
- **It is a mid-sized local model.** It makes mistakes, also confident ones. Show its answers as the local agent's work,
  and let a person check anything that matters.
- **Treat its output as untrusted.** Render the Markdown with HTML switched off, and do not run its files on your side.
- **Waiting is normal.** The owner's own work shares the GPU. Show the position in the queue.
- **Prompts and tool output are traced on the owner's server** (kept 7 days there), also for deleted chats.
- **It updates itself** from this repository's `main` branch, between jobs. `version` in `/v1/info` is the commit. New
  fields may appear in replies, so ignore the ones you do not know.

---

# For the owner

Set up on the server with `server/harness/install.sh`. The parts:

| | |
|---|---|
| `harness-api` | The service: queue, chats, files. Listens on `127.0.0.1:11437` and the Tailscale address. |
| `harness-update` | Every 5 minutes: is there a new commit on `main`? Then unpack it, run its tests and, when `client/` or `server/harness/` changed, one real job. Only a version that passes goes live, after the current job. |
| `preset.json` | The model, and what `quick` and `deep` mean. Tune it here and merge. |

```bash
tailscale status --self --peers=false                  # the server's address and name, for HARNESS_URL
cat ~/.config/harness-api/keys                         # one "name key" per line; delete a line to shut that caller out
~/harness-service/current/server/harness/harness-api --new-key phone-app
cat ~/harness-service/update.json                      # what the updater did last, and why it refused a version
systemctl --user start harness-update                  # check now
journalctl --user -u harness-api -u harness-update -f
```

- **Whatever is merged to `main` runs on the server within minutes**, as your user, before any sandbox. Protect the
  GitHub account and the branch accordingly.
- **The context proxy and the gate are not updated this way.** They serve everything on the machine, so they stay a
  manual `proxy/install.sh` and `server/gate/install.sh`. Changes to the systemd units need `install.sh` again, which
  stops a running job.
- **Jobs and benchmarks compete for the GPU.** To keep a benchmark clean, stop the service (`systemctl --user stop
  harness-api harness-update.timer`) and start both again afterwards. Waiting jobs are kept.
- **What contains a job:** the model's commands run in Docker with only that chat's folder, no route to the internet, the
  LAN or the server itself, and only the model proxy and offline library relayed in. The runner outside the container
  runs without your home folder (bubblewrap). The model proxy is shared, so a job could still keep the GPU busy.
- **To test an unmerged branch**, set `"branch"` in `~/.config/harness-api/config.json`, and set it back after.
