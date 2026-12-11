---
name: review-misuse
description: Review code for cryptographic misuse with a pattern scanner and a checklist of symptoms and fixes, and judge each finding by what the value protects. Use when asked to review, audit or triage findings in code that hashes, signs, encrypts, compares secrets or makes random values.
---

# Review for misuse

1. List candidates: `python3 scripts/misuse_scan.py .` It prints how many files it read; zero files means the scan did not work. Add the findings you were given. Patterns miss things, so also read every function that touches a key, hash, token or random value.
2. For each candidate, write what the value protects and who could abuse it. That decides the verdict, not the pattern:
   - it protects a password, session, token, key, signature or access decision: real;
   - a checksum of public data, a cache key, jitter in a retry delay, shuffled test data: false alarm, leave the code alone.
3. Apply the checklist fix to each real one.

| Symptom | Fix |
|---|---|
| `sha256(key + message)` used as a tag | `hmac.new(key, message, hashlib.sha256)` |
| `==`, `!=` or `startswith` on a tag, token, code or hash | `hmac.compare_digest` on bytes (`.encode()` both sides) after checking type and full length |
| tag cut short (`[:8]`) or compared up to the supplied length | compare the full tag; never under 16 bytes |
| `random`, the time or a counter for a token, key, salt or code | `secrets.token_urlsafe(32)`, `secrets.token_bytes`, `secrets.choice` |
| a plain hash of a password; a shared salt; PBKDF2 under 600000 | `hashlib.pbkdf2_hmac("sha256", pw, salt, 600000)` or scrypt; a 16-byte salt per password |
| a key, password or token as a literal in source | read it from the environment; clear error when missing |
| a constant or reused IV or nonce; encryption without a tag (ECB, CBC or CTR alone) | authenticated encryption from a vetted library, a new random nonce per message |
| one key for two purposes; fields joined without separators | HKDF with a different `info` per purpose; `json.dumps([a, b])` |
| a cipher, signature scheme or XOR "encryption" written by hand | stop: needs a vetted library, installed by a person |

4. Prove each real one where a run can show it: the same seed gives the same "random" token; a shortened tag is accepted; two different splits of the fields give the same tag. Comparison timing and weak password hashing cannot be shown by a quick run: judge them by step 2.
5. Fix it, keeping function names, arguments and documented formats. Then run three things: the hostile input again (now rejected); a second one of a different shape (wrong type, empty string, non-ASCII text: `False` or `None`, not an exception); the normal use (still works).
6. Run the scanner again: every candidate left is one you judged a false alarm.
7. Write the verdicts where the request asks for them, one per finding id.
