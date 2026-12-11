---
name: patch-and-prove
description: Fix a confirmed vulnerability at its cause with the standard safe construct and prove the fix with hostile and normal inputs. Use after a finding is confirmed.
---

# Patch and prove

1. Before editing, run the program's tests (or one normal use of the affected function) and keep the output: that is the behaviour to preserve.
2. Write the cause in two lines: which value reaches which operation unchecked.
3. Fix it with the standard construct for the class. Do not filter or replace characters.
   - SQL: placeholders (`?`) with a parameter tuple; identifiers that cannot be parameters come from a fixed list.
   - File path: join, resolve with `os.path.realpath`, then require the result to start with the resolved base folder plus a separator. Reject, do not repair.
   - Command: an argument list with `shell=False`; put `--` before user arguments; validate against the expected shape.
   - HTML: `html.escape(value, quote=True)` at the point of output, for every value.
   - Passwords: `hashlib.scrypt` or `hashlib.pbkdf2_hmac` with a random per-user salt from `secrets`; compare with `hmac.compare_digest`. Keep reading old records only if the task says so.
   - Tokens and keys: `secrets.token_urlsafe` / `secrets.token_bytes`; secrets come from the environment or a file outside the repository, with a clear error when missing.
   - Comparing secrets: `hmac.compare_digest`.
   - Untrusted serialised data: JSON with explicit checks of type and fields instead of pickle.
   - Redirects and fetches: parse the URL, allow only expected schemes and hosts from a fixed list; relative paths must start with a single `/`.
4. Keep the function's name, arguments and normal results unchanged unless the flaw is in the interface itself.
5. Prove it, in this order: the hostile input from verification now fails safely; a second hostile input of a different shape also fails; the normal input still works; the tests pass.
6. Look for the same pattern elsewhere in the code (`rg`) and fix those copies too.
7. If the proof fails three times, stop and report what you tried.

Report per finding: the cause, the lines changed, and the commands with their output.
