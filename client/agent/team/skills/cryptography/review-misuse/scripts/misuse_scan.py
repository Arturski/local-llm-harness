#!/usr/bin/env python3
"""misuse_scan - list lines that look like cryptographic misuse, for a person or agent to judge. Standard library only.

  misuse_scan.py [PATH ...]          scan files and folders (default: the current folder); one candidate per line
  misuse_scan.py --json [PATH ...]   the same as a JSON list of {id, rule, file, line, code}

It finds candidates by pattern, so some are false and some flaws are missed: a clean result is not a proof.
Exit status is 0 also when candidates are found; it is 2 when no file could be read.
"""
import json, os, re, sys

HASH = r"(?:md5|sha1|sha224|sha256|sha384|sha512|sha3_\d+|blake2[bs])\("
SECRET = r"(?:tag|mac|sig|signature|digest|token|otp|secret|passw\w*|pwd|api_?key|hmac|checksum)"
RULES = [   # (rule, pattern, what to check)
    ("homemade-mac", HASH + r"[^#\n]*(?:\b\w*(?:key|secret)\w*\s*\+|\+\s*\w*(?:key|secret)\w*\b)",
     "hash(key + message) can be extended or is ambiguous: use hmac.new(key, message, hashlib.sha256)"),
    ("compare", r"(?i)^(?!.*compare_digest)(?!.*__name__)(?=.*(?:==|!=))(?=.*\b\w*" + SECRET + r"\w*).*$",
     "== on a secret value: use hmac.compare_digest on bytes, after checking the full length"),
    ("truncated-tag", r"(?:digest\(\)\s*\[[^\]]*\]|\[\s*:\s*len\(|(?i:" + SECRET + r")\w*\.startswith\(|\.startswith\(\s*\w*(?i:" + SECRET + r"))",
     "a shortened or prefix-matched tag: compare the full tag; at least 128 bits if it must be cut"),
    ("insecure-random", r"\brandom\.(?:random|randint|randrange|choice|choices|sample|shuffle|uniform|getrandbits|randbytes|seed)\(|Math\.random\(",
     "predictable generator: use the secrets module if the value is a key, token, salt, nonce or code; fine for jitter and sampling"),
    ("password-fast-hash", r"(?i)(?:" + HASH + r".*(?:passw|pwd)|(?:passw|pwd)\w*\s*=.*" + HASH + r")",
     "a fast hash on a password: use hashlib.pbkdf2_hmac('sha256', pw, salt, 600000) or hashlib.scrypt, with a salt per password"),
    ("low-iterations", r"pbkdf2_hmac\(", "PBKDF2 below 600000 iterations (SHA-256): raise it, keep the count in the stored value"),
    ("weak-hash", r"\b(?:md5|sha1)\(|new\(\s*[\"'](?:md5|sha1)[\"']", "MD5 or SHA-1: broken for signatures and tags; fine only for non-security checksums and inside HOTP"),
    ("hardcoded-secret", r"(?i)\b\w*(?:key|secret|passw|token)\w*\s*=\s*b?[\"'][^\"']{6,}[\"']",
     "a secret in source: read it from the environment or a file outside the repository; fail clearly when missing"),
    ("static-nonce-or-salt", r"(?i)\b\w*(?:iv|nonce|salt)\w*\s*=\s*(?:b?[\"']|bytes\(|0\b|b?[\"']\\x00)",
     "a fixed IV, nonce or salt: generate a new random one for every message or password and store it with the result"),
    ("unauthenticated-encryption", r"MODE_(?:ECB|CBC|CTR|CFB|OFB)|modes\.(?:ECB|CBC|CTR|CFB|OFB)\(|\b(?:DES3?|ARC4|Blowfish)\.new\(",
     "encryption without authentication, or an old cipher: use AES-GCM or ChaCha20-Poly1305 from a vetted library"),
    ("homemade-cipher", r"(?i)\^[^#\n]*\bkey|\bkey\w*\[[^\]]*\]\s*\^", "XOR with a key is not encryption: needs a vetted library, installed by a person"),
]
RULES = [(name, re.compile(pat), note) for name, pat, note in RULES]
SKIP = {".git", "node_modules", "__pycache__", ".venv", "venv", ".team"}
EXT = (".py", ".js", ".ts", ".rb", ".go", ".java", ".php", ".sh")


def files(paths):
    for p in paths:
        if os.path.isfile(p): yield p
        for root, dirs, names in os.walk(p):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for n in sorted(names):
                if n.endswith(EXT) and n != os.path.basename(__file__): yield os.path.join(root, n)


def scan(path):
    try: lines = open(path, errors="replace").read().splitlines()
    except OSError: return None
    out = []
    for n, text in enumerate(lines, 1):
        code = text.strip()
        if not code or code.startswith(("#", "//", '"""', "'''")): continue
        for name, pat, _ in RULES:
            m = pat.search(text)
            if not m: continue
            if name == "low-iterations":
                nums = [int(v.replace("_", "")) for v in re.findall(r"(?<![\w.\"'])\d[\d_]{2,}(?![\w.])", text[m.end():])]
                if not nums or max(nums) >= 600000: continue
            out.append({"rule": name, "file": os.path.relpath(path), "line": n, "code": code[:140]})
    return out


def main(a):
    as_json = "--json" in a; paths = [p for p in a if p != "--json"] or ["."]
    if paths[0] in ("-h", "--help"): print(__doc__.strip()); return 0
    found, read_ok = [], 0
    for f in files(paths):
        got = scan(f)
        if got is not None: read_ok += 1; found += got
    for i, c in enumerate(found, 1): c["id"] = "C%d" % i
    if as_json: print(json.dumps([{k: c[k] for k in ("id", "rule", "file", "line", "code")} for c in found], indent=1))
    else:
        for c in found: print("%s %s:%d: %s: %s" % (c["id"], c["file"], c["line"], c["rule"], c["code"]))
        notes = {name: note for name, _, note in RULES}
        for name in sorted({c["rule"] for c in found}): print("  %-27s %s" % (name, notes[name]))
    print("%d files scanned, %d candidates%s" % (read_ok, len(found), "" if read_ok else ": nothing was read, check the path"), file=sys.stderr if as_json else sys.stdout)
    return 0 if read_ok else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
