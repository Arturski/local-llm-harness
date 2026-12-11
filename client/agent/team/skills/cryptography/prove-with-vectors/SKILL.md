---
name: prove-with-vectors
description: Implement a standard construction (HMAC, HKDF, PBKDF2, HOTP, TOTP) from its specification and prove it against the published test vectors with a script. Use whenever code must produce the same bytes as a standard or as another implementation.
---

# Implement from the specification, prove with vectors

1. Find the specification: a file in the folder, the docstring, or the RFC number. Before coding, write down the inputs with their types and byte order, the output length, and each constant (hash length, counter width, first counter value).
2. If the standard library already has it, call it and stop: `hmac.new`, `hashlib.pbkdf2_hmac`, `hashlib.scrypt`, `hashlib.sha256`. Write only what is missing (HKDF, HOTP, TOTP), on top of `hmac`.
3. Write the function as a transcription of the specification: one line per step, the same names, no shortcuts.
4. The details that go wrong most often:
   - HKDF: the salt is the HMAC key and the input key is the message; no salt means 32 zero bytes; the block counter is one byte and starts at 1; each block is fed into the next; cut the output to the requested length; more than 255 * 32 bytes is an error.
   - HOTP: the counter is 8 bytes, big-endian; the offset is the low 4 bits of the last byte of the MAC; clear the top bit of the 4 bytes taken; the code is a string, padded with zeros on the left.
   - TOTP: the counter is floor(time / step); the SHA-256 and SHA-512 variants truncate the same way.
   - All of them: bytes in, bytes out; encode text explicitly as UTF-8.
5. See the vectors: `python3 scripts/vectors.py list`, then for example `python3 scripts/vectors.py show hkdf-sha256`. The sets: hmac-sha256, hkdf-sha256, hkdf-extract-sha256, pbkdf2-sha1, pbkdf2-sha256, hotp, totp-sha1, totp-sha256, totp-sha512.
6. Check your function: `python3 scripts/vectors.py check hkdf-sha256 kdf.py:hkdf`. If your arguments are in another order or need fixed values, give an expression instead of a name:
   `python3 scripts/vectors.py check totp-sha256 "otp.py:lambda secret, t: totp(secret, t, digits=8, digest='sha256')"`
   Every case must print `ok` and the exit status must be 0.
7. On a mismatch, do not change the code until the output happens to fit. Check an intermediate value (for HKDF: `hkdf-extract-sha256` first), find the step of the specification that differs, and correct that step.
8. Never type an expected digest from memory and never edit an expected value. For inputs the published vectors do not cover, compute the expected value in the test with `hmac` and `hashlib`.
9. Then test what the vectors leave out: empty input, the longest allowed output, one more than the limit (an error), a value of the wrong type (rejected, no crash); for a verifier also a wrong code, a code outside the window and a shortened code.
10. Report the command and its last line, for example `hkdf-sha256: 3 of 3 cases match (RFC 5869 appendix A.1, A.2, A.3)`.
