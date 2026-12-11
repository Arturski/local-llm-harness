"""Shared pieces for the agent benchmarks in bench/agents.

A suite is a Python module in suites/ with
  PROFILE   the profile under test (a file name in client/agent/team/agents, without .md)
  TASKS     a list of dicts:
     id         short name, unique in the suite
     split      "tune" (prompts and skills may be adjusted while looking at these) or "test" (looked at only for the final numbers)
     prompt     what the agent is asked, word for word
     setup      setup(work): write the starting files into the empty folder `work`
     check      check(work, final): judge the folder and the agent's last message; return result(...)
     reference  reference(work): turn a freshly set-up folder into a correct solution (used only by selftest.py)

Rules that keep the numbers honest: the check never reads anything the agent could have seen in advance (hidden tests are written
into the folder only at check time), code the agent wrote is run only inside the sandbox image with no network, and a task counts
as a pass only if every part of its check passes. `score` is the fraction of parts passed, for a finer-grained view.
"""
import json, os, re, subprocess, textwrap, time

IMAGE = os.environ.get("PI_SANDBOX_IMAGE", "pi-sandbox")


def write(work, rel, text):
    path = os.path.join(work, rel)
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f: f.write(textwrap.dedent(text).lstrip("\n"))
    return path


def read(work, rel, default=""):
    try: return open(os.path.join(work, rel), errors="replace").read()
    except OSError: return default


def sandbox(work, cmd, timeout=120):
    """Run a shell command in the sandbox image with only `work` mounted (at the same path) and no network.
    Returns (exit code, last 4000 characters of output); 124 means it ran out of time."""
    name = "agentbench-%d-%d" % (os.getpid(), int(time.time() * 1000) % 10**8)
    args = ["docker", "run", "--rm", "--name", name, "--init", "--network", "none", "--security-opt", "no-new-privileges",
            "--pids-limit", "512", "--entrypoint", "bash", "-v", "%s:%s" % (work, work), "-w", work, IMAGE, "-lc", cmd]
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr)[-4000:]
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        return 124, "timed out after %ds" % timeout


def result(passed, total=None, detail="", **more):
    """passed/total parts; with total omitted, `passed` is a plain yes or no."""
    if total is None: passed, total = (1 if passed else 0), 1
    return {"pass": bool(total and passed == total), "score": round(passed / total, 3) if total else 0.0,
            "parts": [passed, total], "detail": str(detail)[-600:], **more}


HIDDEN_RUNNER = '''
import sys, unittest
suite = unittest.defaultTestLoader.loadTestsFromName("_hidden_test")
res = unittest.TextTestRunner(stream=open("/dev/null", "w")).run(suite)
bad = res.failures + res.errors
for t, tb in bad[:4]: print("FAILED", t.id().split(".")[-1], "::", tb.strip().splitlines()[-1][:160])
print("PASSED %d/%d" % (res.testsRun - len(bad), res.testsRun))
'''


def hidden_tests(work, test_code, timeout=120):
    """Write the hidden unittest module into the folder, run it in the sandbox, remove it again. Returns result(...)."""
    write(work, "_hidden_test.py", test_code); write(work, "_hidden_run.py", HIDDEN_RUNNER)
    try: code, out = sandbox(work, "python3 _hidden_run.py", timeout)
    finally:
        for f in ("_hidden_test.py", "_hidden_run.py"):
            try: os.remove(os.path.join(work, f))
            except OSError: pass
    m = re.search(r"PASSED (\d+)/(\d+)", out)
    if not m: return result(0, 1, "hidden tests did not run: " + out[-300:])
    return result(int(m.group(1)), int(m.group(2)), out)


def answer(work, final, name="answer.txt"):
    """The agent's answer: the file it was asked to write, or (tolerantly) its last message. Returns (text, misplaced)."""
    for rel in (name, os.path.join("notes", name), os.path.join("output", name)):
        text = read(work, rel).strip()
        if text: return text, rel != name
    return (final or "").strip(), True


def numbers(text):
    """Every number in the text, as floats; understands 1,234.5 and a leading minus, ignores percent signs and currency."""
    return [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?![\w])|(?<![\w.])-?\.\d+", text or "")]


def close(a, b, rel=0.01, abs_tol=1e-9):
    return abs(a - b) <= max(abs_tol, rel * abs(b))


def has_number(text, want, rel=0.01):
    return any(close(n, want, rel) for n in numbers(text))


def answer_json(work, final, name="answer.json"):
    """The agent's JSON answer from the named file or, failing that, the first {...} block of its last message. Returns (dict or None, misplaced)."""
    text, misplaced = answer(work, final, name)
    for candidate in [text] + re.findall(r"\{.*\}", text, flags=re.S):
        try:
            d = json.loads(candidate)
            if isinstance(d, dict): return d, misplaced
        except ValueError: pass
    return None, misplaced
