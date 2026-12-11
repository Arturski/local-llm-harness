---
name: choose-construction
description: Pick the standard cryptographic construction for a need (password storage, message authentication, key derivation, tokens, comparing secrets, randomness) and get working standard-library code for it. Use before writing or changing code that hashes, signs, derives keys or makes secret values.
---

# Choose a construction

1. Write one line: what is protected, from whom, and which property is needed. If you cannot, read the callers first.
2. Find the need in the table and use exactly that construction. Do not combine primitives yourself.

| Need | Use (Python standard library) | Never |
|---|---|---|
| Store a password | `hashlib.pbkdf2_hmac("sha256", pw, salt, 600000)` or `hashlib.scrypt(pw, salt=salt, n=2**17, r=8, p=1, maxmem=2**28)`; a 16-byte salt per password; parameters stored with the hash | a plain hash, one salt for all |
| Authenticate a message, cookie, link | `hmac.new(key, message, hashlib.sha256)`, random 32-byte key, full tag | `sha256(key + message)`, a tag under 16 bytes |
| Several keys from one strong key | HKDF-SHA256 (RFC 5869), a different `info` label per purpose | one key for two jobs, `sha256(master + label)`, HKDF on a password |
| Session id, reset token, API key, salt, nonce | `secrets.token_urlsafe(32)`, `secrets.token_bytes(16)`, `secrets.choice` | `random`, the time, a counter |
| Compare tags, tokens, codes, hashes | `hmac.compare_digest` on bytes, after a type and length check | `==`, `startswith`, a prefix |
| Detect accidental damage | a `hashlib.sha256` checksum | calling that authentication |
| Keep data secret (encrypt) | **not in the standard library**: AES-GCM or ChaCha20-Poly1305 from `cryptography` or PyNaCl | writing AES, XOR with a hash, ECB |
| Signatures, key pairs | **not in the standard library**: Ed25519 from `cryptography` or PyNaCl | writing RSA or curve code |

3. For the two rows marked "not in the standard library": stop. Report "needs a vetted library, to be installed by a person", name the construction, and build nothing in its place. `python3 scripts/recipes.py show encrypt` prints the wording.
4. Get the code: `python3 scripts/recipes.py show NEED` (the needs: `python3 scripts/recipes.py list`). Adapt it to the project; keep existing function names and arguments.
5. Check the sizes in your code: keys and tokens 32 random bytes, salts 16 bytes, tags 32 bytes (nothing under 16), PBKDF2-SHA256 at least 600000 iterations. When the request gives its own floor or ceiling (a time budget, a column width), compute the allowed range in a script line and pick inside it.
6. Several fields under one tag or hash: encode them so that two different inputs never give the same bytes (`json.dumps([a, b])`, or a length before each field).
7. Run a property test of the choice: two salts differ; two purposes give different keys; a changed message, a shortened tag and a tag of the wrong type are each rejected without an exception; 1000 tokens are all different. `python3 scripts/recipes.py check` shows the pattern and ends with `0 recipes failed`.
