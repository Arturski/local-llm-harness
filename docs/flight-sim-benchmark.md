# Flight-sim build test

Thinking Machines showed Inkling 2 Mini building a playable flight simulator from one sentence, offline on a MacBook. This is the same request given to each local model on this server, through Pi, on 10 December 2026.

**Result: one playable game out of twelve builds.** Inkling 2 Mini produced it, on its second attempt, 17 minutes in. Qwen 3.6 35B got closest of the others: two of its three builds draw a 3D world, but neither is playable as delivered. The 27B is too slow on this machine to finish, and neither 9B model produced a page that runs.

| Model | Builds | Playable | Typical time | Speed | What came out |
|---|---|---|---|---|---|
| Inkling 2 Mini (26B) | 2 | 1 | 30 min (the limit) | 20 tokens/s | One good game; one unfinished |
| Qwen 3.6 35B | 3 | 0 | 3 to 10 min | 61 to 74 tokens/s | Two 3D worlds with a blocking flaw each; one broken page |
| Qwen 3.8 27B | 1 | 0 | 30 min (the limit) | 6 tokens/s | One script, no page |
| Qwen 3.5 9B | 3 | 0 | 1.5 to 2 min | 59 tokens/s | Three pages that stop on a script error |
| Qwen 3.5 9B, abliterated | 3 | 0 | 1 to 2 min | 66 tokens/s | Three pages that stop on a script error |

**Second pass, with a tool that lets the model look at its page: two of the 35B's three builds now fly.** The 9B models still do not deliver: with the tool they get past their script errors, but two builds only work with an internet connection and two never get three.js loaded. Details in [Second pass](#second-pass-the-model-can-look-at-its-page).

Laya is not in the table. It is a 421-million-parameter classifier, not a model that writes text, so it cannot take this test.

![Inkling 2 Mini, second build: climbing away from the runway](flight-sim/inkling-2-mini-run2.jpg)

*Inkling 2 Mini, second build, after a take-off and climb to 1,250 ft.*

## The original

The demo is the first video on the [Inkling 2 Mini announcement](https://thinkingmachines.ai/news/inkling-2-mini/). The page does not print the prompt, but it is typed on screen:

> hey

> i'm on a plane with no wifi and bored. can you build me a simple flight sim?

What the video shows:

- A MacBook Pro (M5 Pro, 48 GB) in airplane mode, running the model through Ollama at about 33 tokens/s (the figure shown for its first reply).
- A terminal coding agent whose status line reads "Build · Inkling 2 Mini (local)". It is not Pi.
- An empty working folder. The model's first command lists `~/lib/js/three`, so it had been told three.js was there.
- One 260-line `index.html`, a local web server started by the model, and a game with terrain, clouds, a plane and a speed, altitude and heading readout. The page says this took "a few minutes".

## What I ran

| | |
|---|---|
| Prompt | The second message above, word for word, as the only message |
| Agent | Pi 1.9.0 in its Docker sandbox, one-shot (`pi -p`), default tools |
| Folder | Empty, with three.js 0.187.0 at `~/lib/js/three` |
| Standing context | One line saying that three.js is kept there for offline use |
| Thinking | Medium for every model |
| Context window | 32,768 tokens |
| Reply cap | 16,384 tokens |
| Time limit | 30 minutes per build |
| Path | Pi → ctx-proxy → Ollama 0.40.21 on the GPU server (RTX 4080 laptop, 12 GB) |

A build counts as playable if the page opens without a script error, draws the scene, and the plane responds to the controls it lists.

Each fast model got three builds. Inkling got two because each takes the full 30 minutes, and the 27B got one because its speed alone rules it out.

Differences from the demo that could matter:

- **Hardware and model file.** The demo ran the model's native 4-bit weights on Apple silicon. Here it is a GGUF conversion (IQ4_NL) on a 12 GB card, with its speculative-decoding helper off (see below), at about 60% of the demo's speed.
- **Agent.** A different agent means a different system prompt and tool set.
- **The location hint is my reconstruction.** The demo does not show what told the model where three.js was.
- **One take.** The demo shows a single run. Twelve builds here show how much the outcome varies from one attempt to the next.

## Every build

Speed is reply tokens divided by the time the model spent answering, so it includes reading the prompt.

| Model | Build | Time | Reply tokens | Speed | Outcome |
|---|---|---|---|---|---|
| Inkling 2 Mini | 1 | 30:00 (limit) | 35,753 | 21 | No page. It set out to merge three.js and the game into one file and ran out of time one step short. |
| Inkling 2 Mini | 2 | 30:00 (limit) | 27,716 | 19 | **Playable.** First complete version at 16:53; the model then tested and tuned the physics and was still reviewing its code when the limit hit. |
| Qwen 3.6 35B | 1 | 10:02 | 31,470 | 61 | Starts, controls and readouts work, but the minimap covers the whole screen and the 3D view sits below it. |
| Qwen 3.6 35B | 2 | 4:03 | 17,970 | 74 | Broken page. It tried to write one very large file and hit the reply cap. |
| Qwen 3.6 35B | 3 | 3:15 | 12,805 | 66 | A 3D world that flies, but it loads three.js by a disk path that only works behind a server that maps it, has no readouts, and the plane sits sideways to the camera. |
| Qwen 3.8 27B | 1 | 30:00 (limit) | 10,636 | 6 | One 354-line script written at minute 29, no page. |
| Qwen 3.5 9B | 1 | 2:05 | 7,430 | 60 | Script error: loads three.js as an old-style script. |
| Qwen 3.5 9B | 2 | 1:45 | 6,155 | 59 | Script error: a syntax mistake in its own code. |
| Qwen 3.5 9B | 3 | 1:28 | 5,116 | 59 | three.js loads, then drawing fails on the first frame. |
| 9B abliterated | 1 | 1:15 | 4,827 | 65 | Script error: loads three.js as an old-style script. |
| 9B abliterated | 2 | 1:13 | 4,758 | 66 | Fetches three.js from the internet, then calls a function that does not exist. |
| 9B abliterated | 3 | 2:02 | 8,139 | 67 | Script error: loads three.js as an old-style script (two pages, same fault). |

Every 9B build ended with the model reporting a finished, working game.

| | |
|---|---|
| ![35B build 1](flight-sim/qwen3.6-35b-run1.jpg) | ![35B build 1 with the minimap hidden](flight-sim/qwen3.6-35b-run1-minimap-hidden.jpg) |
| *35B, build 1, as delivered: the minimap fills the screen.* | *The same build with that one element hidden.* |
| ![35B build 3](flight-sim/qwen3.6-35b-run3.jpg) | ![9B build 1](flight-sim/qwen3.5-9b-run1.jpg) |
| *35B, build 3.* | *9B, build 1: readouts over an empty page.* |

## What held each model back

**Inkling 2 Mini** writes the best game and is the most careful: it checked its script's syntax and simulated the take-off roll in Node before calling the work done. It is also slow here, and it thinks at length. In build 1 a single reply held about 11,000 tokens of reasoning about how to pack everything into one file. Finishing that build's last step by hand gives a page that stops on a script error, so more time would not have saved it without another round of fixes.

**Qwen 3.6 35B** is three times faster and always delivered something within ten minutes, but each build had one flaw it did not catch. It has no way to look at the page, and its own checks stopped at syntax and whether the file is served.

**Qwen 3.8 27B** only half fits on the 12 GB card. At 6 tokens/s a 350-line file takes 25 minutes.

**The 9B models** are fast and wrong. Three of the six builds fail on how a modern three.js build is loaded, and the other three on mistakes in their own code.

## Second pass: the model can look at its page

The 35B's three flaws in the first pass were all visible the moment the page opened, and it had no way to open it. So on 11 December the three fast models built again, three times each, with one addition: a `check_page` tool ([extensions.md](extensions.md)). It opens the page in a headless browser inside the sandbox and returns script errors, files that failed to load, what is on screen, what changed while keys were held, and a screenshot. Everything else was as above, except that the sandbox image built for this pass picked up Pi 1.9.1.

Builds are judged without an internet connection, because the request says there is none.

| Model | Builds | Respond to the controls | First pass | Time | Page checks per build |
|---|---|---|---|---|---|
| Qwen 3.6 35B | 3 | 2 | 0 | 18 to 30 min | 10 to 17 |
| Qwen 3.5 9B | 3 | 0 | 0 | 3 to 9 min | 2 to 7 |
| Qwen 3.5 9B, abliterated | 3 | 1 | 0 | 1.5 to 30 min | 1 to 10 |

| Model | Build | Time | Page checks | Outcome |
|---|---|---|---|---|
| Qwen 3.6 35B | 1 | 30:00 (limit) | 10 | **Flies.** Plane, sea, clouds and readouts; the sky is black because one shader fails, and hitting the ground throws a script error. Its last message names that error as the next thing to fix. |
| Qwen 3.6 35B | 2 | 30:00 (limit) | 17 | **Flies.** Runway, hills, trees, clouds, minimap; takes off and climbs to 4,500 ft in a test. The camera sits under the plane and two readouts overlap. |
| Qwen 3.6 35B | 3 | 18:11 | 10 | Draws a hazy view with readouts; the controls change nothing. |
| Qwen 3.5 9B | 1 | 9:08 | 7 | Draws sky, ground and readouts; the controls change nothing. |
| Qwen 3.5 9B | 2 | 5:43 | 7 | Blank offline: three.js comes from a CDN. With a connection it responds to the keys. |
| Qwen 3.5 9B | 3 | 2:39 | 2 | Blank offline, the same way. |
| 9B abliterated | 1 | 30:00 (limit) | 10 | three.js never loads. 577 shell commands, most of them looking for the right path. |
| 9B abliterated | 2 | 30:00 (limit) | 6 | three.js never loads. 336 shell commands. |
| 9B abliterated | 3 | 1:24 | 1 | Responds, but it is a flat page of instrument readouts with no 3D world, written without three.js. |

![35B, second pass, build 2](flight-sim/qwen3.6-35b-page-check-run2.jpg)

*35B, second pass, build 2, climbing through 5,000 ft.*

What this shows:

- **The tool turns the 35B from 0 of 3 to 2 of 3**, and it costs time: builds took 18 to 30 minutes instead of 3 to 10, and two were still being improved when the limit stopped them.
- **A check is only as good as the place it runs.** The sandbox has internet, so a page that fetches three.js from a CDN passed the model's own check and would be blank on the plane. `pagecheck` now says when a page loads files from the internet. The 9B has not been re-run with that note.
- **Seeing a fault is not the same as fixing it.** The abliterated 9B was told ten times that a file failed to load and spent half an hour trying paths.
- **Not separated here:** whether the screenshot or the text report did the work. All three models read images and got both.
- Three builds per model, one pass. Read the counts as a direction, not a rate.

## Automatic verdicts

`judge.py` opens each build with `pagecheck`, once holding a set of flying keys and once holding nothing, and gives it a level:

| Level | Meaning |
|---|---|
| no page | The model left no HTML file |
| broken | An uncaught script error, or a file that fails to load |
| nothing to see | Loads cleanly, but the screen is blank or the 3D view is off screen |
| draws | Something is on screen |
| responds | Numbers on the page or the picture end up different when keys are held than when they are not |

A page that fails only because of where it looks for three.js is checked again with those paths answered, to tell a wrong path from a broken game.

How far to trust it:

- **First pass, 12 builds:** it agreed with my hand verdicts on 10, and on all 12 after two fixes (pressing a start button, ignoring an off-screen extra canvas). Those fixes were made on the same 12 builds, so that figure is not a test.
- **Second pass, 9 builds, judged before I looked:** it agreed on 7. The two misses were a start button with an unusual label and a scratch test page judged in place of the game. Both are fixed, and it now agrees on all 9.
- **"Responds" is a low bar.** It means the keys change something, not that the game is good. A number that runs on a clock can count as a change.
- **A verdict can flip.** A page that throws an error only when the plane hits the ground is "broken" in one run and "responds" in the next.

## What this turned up about the setup

1. **The everyday reply cap is too low for this kind of job.** Pi was configured with an 8,192-token cap on one reply. The 35B's first attempt under that setting was cut off in the middle of writing the game file and produced nothing, so the test used 16,384, and the everyday setting has since been raised to match. Build 2 shows even that can be hit.
2. **Slow models trip Pi's five-minute idle timeout.** Ollama sends nothing while a model writes a tool call, so a long file at 20 tokens/s looks like a dead connection. Inkling's very first attempt failed this way, four times in a row. The test sets `httpIdleTimeoutMs` to the run's time limit. The everyday setting is now 15 minutes: `bench/idle-timeout/test.py` shows Pi's default dropping a reply after 301 seconds of silence and the new setting sitting through 330.
3. **Inkling's stock tag does not load on a 12 GB card.** Its speculative-decoding helper asks for a 12.6 GB buffer on the GPU. A variant with the helper off, `inkling-2-mini:nodraft`, loads and runs at about 24 tokens/s on short replies.
4. **The model could not see its own page.** That is what the second pass adds, and it is now part of the sandbox.
5. **Judging in a background browser tab misleads.** A tab that is not on screen draws about one frame a second, which makes a working game look frozen. `stepper.js` runs the game on a clock the tester advances.

## Running it again

```sh
cd bench/flight-sim
./get-three.sh three                                   # three.js from npm
./run.py --out runs --three three --runs 3             # all models; add --models to pick
./run.py --out runs2 --three three --page-check        # the same with the check_page tool
./judge.py --out runs2 --three three                   # automatic verdicts (run.py does this at the end too)
./store.py --from runs2 --to results-page-check --three three
./serve.py --out results --three three                 # play the stored results
```

`serve.py` puts each game on its own local port and lists them at `http://127.0.0.1:61740/`. The builds are in `bench/flight-sim/results/` (first pass) and `bench/flight-sim/results-page-check/` (second pass), each with the files the model wrote, a `result.json` of timings, counts and the automatic verdict, and the event log. My hand verdicts are in `hand-verdicts.json` beside them.
