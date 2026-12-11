# Cryptography profile: evidence note

Date: 2026-12-11. **[paper]** is a study with an evaluation, **[standard]** an RFC or official guidance, **[inference]** my own conclusion, not yet tested on this model.

## What is known

- **Developers misuse cryptographic APIs far more often than they break the algorithms.** Of 11,748 Android apps using such APIs, 88% made at least one mistake from a short list: ECB mode, constant IVs, constant keys, constant salts, too few iterations, seeded random generators ([Egele et al., CCS 2013](https://seclab.cs.ucsb.edu/publications/egele2015an_empirical/)) **[paper]**.
- **Narrow, opinionated interfaces help; documentation alone does not.** In a study with 256 Python developers, libraries that offer fewer choices gave more secure results, and about a fifth of the working solutions were believed secure by their authors when they were not ([Acar et al., IEEE S&P 2017](https://userlab.utk.edu/publications/acar2017comparing)) **[paper]**. Developers asked to store passwords tend to do it insecurely unless the task says so explicitly ([Naiakshina et al., CCS 2017](https://arxiv.org/abs/1708.08759)) **[paper]**.
- **Language models repeat the same mistakes.** About 70% of ChatGPT's answers to 48 Java security-API tasks contained a misuse ([Mousavi et al., AsiaCCS 2024](https://arxiv.org/abs/2404.03823)) **[paper]**. A 2026 Python benchmark reports that asking for secure code reduces some flaws but does not remove them reliably ([CIPHER](https://arxiv.org/abs/2602.01438), abstract only read) **[paper]**.
- **Professionals rely on fixed recipes and published vectors.** OWASP gives numbers: PBKDF2-HMAC-SHA256 with 600,000 iterations, scrypt with N=2^17, r=8, p=1, a unique salt per password, and no fast hash ([Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)) **[standard]**. Standards ship test vectors: [RFC 4231](https://www.rfc-editor.org/rfc/rfc4231) (HMAC-SHA-256), [RFC 5869](https://www.rfc-editor.org/rfc/rfc5869) (HKDF), [RFC 6070](https://www.rfc-editor.org/rfc/rfc6070) and [RFC 7914](https://www.rfc-editor.org/rfc/rfc7914) (PBKDF2), [RFC 4226](https://www.rfc-editor.org/rfc/rfc4226) and [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238) (HOTP, TOTP); NIST's [CAVP](https://csrc.nist.gov/projects/cryptographic-algorithm-validation-program) and [Wycheproof](https://github.com/C2SP/wycheproof) do the same at larger scale. Python documents `hmac.compare_digest` for comparing secrets and says the `random` module must not be used for them ([hmac](https://docs.python.org/3/library/hmac.html), [secrets](https://docs.python.org/3/library/secrets.html)) **[standard]**.

## How the profile follows

- **A decision table instead of advice** (choose-construction): one need, one construction, one "never" column. This copies what worked for the simplified libraries; **[inference]** that it works the same way on a 35B model.
- **Numbers in the instructions** (600000, n=2**17, 16-byte salts, 32-byte keys, tags never under 16 bytes): taken from OWASP and the RFCs; the 32 and 16 byte sizes are common practice rather than one cited rule.
- **Vectors in a script, never from memory** (prove-with-vectors): a model that recalls a digest wrongly cannot notice it. The script stores the RFC vectors and its `selftest` recomputes every one with `hmac` and `hashlib`; all 45 agree. The listed pitfalls (counter starts at 1, leading zeros) are the classic ones; **[inference]** that this model makes them.
- **A checklist of symptoms with fixes, and verdicts by purpose** (review-misuse): the symptoms are the misuse classes of the studies above plus hash(key + message), shortened tags and `==`. Verdicts go by what the value protects because patterns over-report: a checksum matches like a password hash, a jitter delay like a token.
- **Refusal to hand-roll ciphers and signatures**: Python's standard library has no AES and no public-key code, and the sandbox has no network. **[inference]**: a wrong but running cipher is the worst outcome here, so "needs a vetted library, to be installed by a person" is the correct result.
- **Proof by running**: code that runs can still be flawed, so the skills ask for property tests aimed at the flaw (same seed, shortened tag, wrong type), and the task set checks the same way.

## Not known

No measurement yet of this profile on the local model. The task set has six tasks, so one task is 17 points.
