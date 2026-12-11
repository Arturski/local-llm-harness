#!/usr/bin/env python3
"""quickscan - candidate security findings for a folder, as JSON on stdout.
Runs semgrep / bandit / gitleaks if they are installed; always runs a small built-in pattern list for Python,
JavaScript and shell. Findings are candidates: nothing here is proof.   usage: quickscan.py [FOLDER]"""
import json, os, re, shutil, subprocess, sys

RULES = [  # (rule, file extensions, regex, message)
    ("sql-injection", ".py", r"""(execute|executemany|executescript)\(\s*(f["']|["'][^"']*["']\s*(%|\+)|[^,)]*\.format\()""", "SQL built from strings; use placeholders"),
    ("command-injection", ".py", r"""(os\.system|os\.popen)\(|subprocess\.\w+\([^)]*shell\s*=\s*True""", "shell command; pass an argument list without shell=True"),
    ("unsafe-deserialisation", ".py", r"""\b(pickle|cPickle|marshal|shelve)\.loads?\(|yaml\.load\((?![^)]*SafeLoader)""", "deserialising data that may be attacker-controlled"),
    ("code-execution", ".py", r"""(?<![\w.])(eval|exec)\(""", "eval/exec on data"),
    ("weak-hash", ".py", r"""hashlib\.(md5|sha1)\(""", "MD5/SHA-1; unsafe for passwords, tokens and signatures"),
    ("weak-random", ".py", r"""\brandom\.(random|randint|choice|choices|randrange|getrandbits)\(""", "random is predictable; use secrets for tokens and keys"),
    ("hardcoded-secret", ".py .js .ts .sh .env", r"""(?i)(password|passwd|secret|api_?key|token)\s*[:=]\s*["'][^"'\s]{6,}["']""", "secret in source"),
    ("path-traversal", ".py", r"""open\([^)]*(\+|%|format\(|f["'])|os\.path\.join\([^)]*(request|param|name|path|user)""", "file path built from input; resolve and check it stays inside the base folder"),
    ("timing-compare", ".py", r"""(token|secret|signature|digest|password|mac)\w*\s*(==|!=)\s*\w+|\w+\s*(==|!=)\s*\w*(token|secret|signature|digest|mac)\b""", "secret compared with ==; use hmac.compare_digest"),
    ("xss", ".py .js", r"""(innerHTML\s*=|document\.write\(|<[a-z][^>]*>["']\s*(\+|%)|f["'][^"']*<[a-z][^>]*>[^"']*\{)""", "HTML built from strings; escape the value"),
    ("open-redirect-ssrf", ".py", r"""(urlopen|requests\.(get|post)|Location["']\s*,)\s*\(?[^)\n]*(url|next|redirect|target)""", "URL taken from input; check scheme and host against an allow-list"),
    ("tls-verify-off", ".py .js", r"""verify\s*=\s*False|rejectUnauthorized\s*:\s*false|_create_unverified_context""", "certificate checking disabled"),
    ("js-injection", ".js .ts", r"""child_process\.(exec|execSync)\(|new Function\(|(?<![\w.])eval\(""", "command or code built from strings"),
]
SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__", ".team", ".research", "dist", "build"}


def external(root):
    out = []
    if shutil.which("semgrep"):
        rules = os.environ.get("SEMGREP_RULES") or "auto"       # a folder of rules kept on this machine; "auto" needs the network
        r = subprocess.run(["semgrep", "scan", "--config", rules, "--json", "--metrics=off", "-q", root], capture_output=True, text=True)
        try:
            for x in json.loads(r.stdout).get("results", []):
                out.append({"tool": "semgrep", "rule": x["check_id"].split(".")[-1], "file": os.path.relpath(x["path"], root), "line": x["start"]["line"], "message": x["extra"].get("message", "")[:200]})
        except ValueError: pass
    if shutil.which("bandit"):
        r = subprocess.run(["bandit", "-r", root, "-f", "json", "-q"], capture_output=True, text=True)
        try:
            for x in json.loads(r.stdout).get("results", []):
                out.append({"tool": "bandit", "rule": x["test_name"], "file": os.path.relpath(x["filename"], root), "line": x["line_number"], "message": x["issue_text"][:200]})
        except ValueError: pass
    if shutil.which("gitleaks"):
        import tempfile                                    # gitleaks writes nothing when the report path is /dev/stdout
        rep = os.path.join(tempfile.mkdtemp(), "gitleaks.json")
        subprocess.run(["gitleaks", "detect", "--no-git", "-s", root, "--report-format", "json", "--report-path", rep, "--exit-code", "0"], capture_output=True, text=True)
        try:
            for x in json.load(open(rep)):                     # the rule and the place only: the secret itself is left out
                out.append({"tool": "gitleaks", "rule": x.get("RuleID", "secret"), "file": os.path.relpath(x.get("File", ""), root), "line": x.get("StartLine", 0), "message": x.get("Description", "")[:200]})
        except (OSError, ValueError): pass
    return out


def builtin(root):
    out, files = [], 0
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            ext = os.path.splitext(n)[1] or n
            rules = [r for r in RULES if ext in r[1].split()]
            if not rules: continue
            files += 1
            try: lines = open(os.path.join(base, n), errors="replace").read().splitlines()
            except OSError: continue
            for i, line in enumerate(lines, 1):
                if line.lstrip().startswith(("#", "//")): continue
                for rule, _, rx, msg in rules:
                    if re.search(rx, line): out.append({"tool": "quickscan", "rule": rule, "file": os.path.relpath(os.path.join(base, n), root), "line": i, "message": msg})
    return out, files


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    found, files = builtin(root)
    found = external(root) + found
    seen, out = set(), []
    for f in found:
        key = (f["file"], f["line"], f["rule"])
        if key in seen: continue
        seen.add(key); out.append({"id": "F%d" % (len(out) + 1), **f, "status": "candidate"})
    json.dump(out, sys.stdout, indent=1); print()
    print("quickscan: %d source files covered, %d candidate findings (candidates, not proof)" % (files, len(out)), file=sys.stderr)


if __name__ == "__main__":
    main()
