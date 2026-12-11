#!/usr/bin/env python3
"""Check the benchmark tasks themselves, without a model: for every task, the untouched starting folder must fail
its check and the reference solution must pass it. A task that fails either way would give meaningless numbers.

  python3 bench/agents/selftest.py                all suites
  python3 bench/agents/selftest.py dev finance    some suites
Needs Docker (the checks run agent-written code inside the sandbox image). Exits 1 if any task is broken.
"""
import importlib, os, shutil, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def suites(names=None):
    found = sorted(f[:-3] for f in os.listdir(os.path.join(HERE, "suites")) if f.endswith(".py") and not f.startswith("_"))
    return [(n, importlib.import_module("suites." + n)) for n in (names or found)]


def main():
    bad = 0
    base = os.path.join(os.path.expanduser("~"), ".cache", "agent-bench-selftest")   # under the home folder so Docker can mount it
    os.makedirs(base, exist_ok=True)
    for name, mod in suites(sys.argv[1:]):
        ids = [t["id"] for t in mod.TASKS]
        assert len(ids) == len(set(ids)), "duplicate task id in " + name
        for t in mod.TASKS:
            assert t["split"] in ("tune", "test"), t["id"]
            out = []
            for label, want in (("untouched", False), ("reference", True)):
                work = tempfile.mkdtemp(prefix="%s-%s-" % (name, t["id"]), dir=base)
                try:
                    t["setup"](work)
                    if want: t["reference"](work)
                    r = t["check"](work, "" if not want else t.get("reference_final", ""))
                finally: shutil.rmtree(work, ignore_errors=True)
                ok = r["pass"] == want
                bad += not ok
                out.append("%s %s (%d/%d)%s" % (label, "ok" if ok else "WRONG", r["parts"][0], r["parts"][1], "" if ok else " :: " + r["detail"][-200:]))
            print("%-9s %-14s %-5s %s" % (name, t["id"], t["split"], "   ".join(out)), flush=True)
    print("broken checks: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
