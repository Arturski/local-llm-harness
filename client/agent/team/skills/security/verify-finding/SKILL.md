---
name: verify-finding
description: Decide whether one reported vulnerability is real by tracing the data and running a hostile input. Use for each scanner or review finding before fixing or dismissing it.
---

# Verify one finding

Take one finding at a time and write the result down before starting the next.

1. **Restate it**: who controls the input, through which entry point, which line uses it, what the attacker gains. If you cannot say what is gained, look at how the value is used elsewhere before judging.
2. **Trace** from the entry point to the reported line. Note every check, conversion or escaping on the way, with file and line. Follow the value across function and module boundaries; the flaw is often one call away from the reported line.
3. **Test it.** Write `poc_<id>.py` that calls the program's own function with a hostile input and prints what happened. Run it. Use an input that fits the class:
   - SQL: `' OR '1'='1` and `x'; DROP TABLE t; --` : more rows, an error, or a changed table means real.
   - File path: `../../etc/passwd`, an absolute path, and `..%2f` forms: content from outside the base folder means real.
   - Command: `; echo PWNED` and `$(echo PWNED)` and a newline: the marker in the output means real.
   - HTML: `<script>alert(1)</script>` and `" onmouseover="x`: the raw characters in the response mean real.
   - Deserialising: any load of pickle or similar data from a request, file upload or cookie is real without a test.
   - Redirect or fetch: `https://evil.example.test`, `//evil.example.test`, `http://127.0.0.1`: accepted means real.
4. **Classes a test cannot disprove**: weak hash (MD5, SHA-1, unsalted), predictable random numbers, secrets in source, `==` on secrets. Decide by purpose: protecting passwords, session tokens, reset codes, signatures or keys means confirmed. A checksum, cache key or file fingerprint with no attacker benefit is a false positive.
5. **Verdict**: `confirmed` with the output that shows it; `false_positive` with the exact line that prevents it and the test that did nothing; otherwise `unconfirmed`. When in doubt between false_positive and unconfirmed, choose unconfirmed.
   - If the request allows only `confirmed` and `false_positive`, there is no third choice: confirm only what your test showed, or what the purpose rule in step 4 settles. A hostile input that did nothing, with a line that explains why, is a false_positive. A false alarm marked confirmed is a mistake too: it costs a needless change.
   - Check where the value really comes from before confirming: a path or query built only from constants, a fixed allow-list or the program's own data is not attacker input.
6. Delete the `poc_` files when all findings are judged, unless asked to keep them.
