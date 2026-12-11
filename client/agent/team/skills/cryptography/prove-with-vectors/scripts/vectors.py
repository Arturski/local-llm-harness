#!/usr/bin/env python3
"""vectors - published test vectors for standard constructions, and a checker for your implementation. Standard library only.

  vectors.py list                    the sets, where they come from and the arguments each case passes
  vectors.py show NAME               the cases of one set, inputs and expected output in hex
  vectors.py check NAME FILE:FUNC    call FUNC from FILE on every case of the set; exit status 1 on any mismatch
  vectors.py selftest                recompute every stored vector with Python's own hmac and hashlib

FUNC is a function name in FILE or an expression that adapts your function to the argument order of the set, for example
  vectors.py check hkdf-sha256 kdf.py:hkdf
  vectors.py check totp-sha256 "otp.py:lambda secret, t: totp(secret, t, digits=8, digest='sha256')"
The result may be bytes or a hex string (for hotp and totp: the code as a string of digits).
"""
import hashlib, hmac, importlib.util, os, struct, sys

x = bytes.fromhex
SEQ = lambda a, b: bytes(range(a, b))
S20, S32, S64 = b"12345678901234567890", b"12345678901234567890123456789012", b"1234567890123456789012345678901234567890123456789012345678901234"
TIMES = (59, 1111111109, 1111111111, 1234567890, 2000000000, 20000000000)

SETS = {   # name: (source, argument names, [(arguments..., expected)])
    "hmac-sha256": ("RFC 4231 test cases 1, 2, 3, 6", "key, message", [
        (b"\x0b" * 20, b"Hi There", "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
        (b"Jefe", b"what do ya want for nothing?", "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
        (b"\xaa" * 20, b"\xdd" * 50, "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
        (b"\xaa" * 131, b"Test Using Larger Than Block-Size Key - Hash Key First", "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54")]),
    "hkdf-sha256": ("RFC 5869 appendix A.1, A.2, A.3", "ikm, salt, info, length", [
        (b"\x0b" * 22, SEQ(0, 13), SEQ(0xf0, 0xfa), 42, "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"),
        (SEQ(0, 0x50), SEQ(0x60, 0xb0), SEQ(0xb0, 0x100), 82,
         "b11e398dc80327a1c8e7f78c596a49344f012eda2d4efad8a050cc4c19afa97c59045a99cac7827271cb41c65e590e09da3275600c2f09b8367793a9aca3db71cc30c58179ec3e87c14c01d5c1f3434f1d87"),
        (b"\x0b" * 22, b"", b"", 42, "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d9d201395faa4b61a96c8")]),
    "hkdf-extract-sha256": ("RFC 5869 appendix A.1, A.2, A.3 (the PRK values)", "salt, ikm", [
        (SEQ(0, 13), b"\x0b" * 22, "077709362c2e32df0ddc3f0dc47bba6390b6c73bb50f9c3122ec844ad7c2b3e5"),
        (SEQ(0x60, 0xb0), SEQ(0, 0x50), "06a6b88c5853361a06104c9ceb35b45cef760014904671014a193f40c15fc244"),
        (b"", b"\x0b" * 22, "19ef24a32c717b167f33a91d6f648bdf96596776afdb6377ac434c1c293ccb04")]),
    "pbkdf2-sha1": ("RFC 6070", "password, salt, iterations, length", [
        (b"password", b"salt", 1, 20, "0c60c80f961f0e71f3a9b524af6012062fe037a6"),
        (b"password", b"salt", 2, 20, "ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957"),
        (b"password", b"salt", 4096, 20, "4b007901b765489abead49d926f721d065a429c1"),
        (b"passwordPASSWORDpassword", b"saltSALTsaltSALTsaltSALTsaltSALTsalt", 4096, 25, "3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038"),
        (b"pass\0word", b"sa\0lt", 4096, 16, "56fa6aa75548099dcc37d7f03425e0c3")]),
    "pbkdf2-sha256": ("RFC 7914 section 11", "password, salt, iterations, length", [
        (b"passwd", b"salt", 1, 64, "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc49ca9cccf179b645991664b39d77ef317c71b845b1e30bd509112041d3a19783"),
        (b"Password", b"NaCl", 80000, 64, "4ddcd8f60b98be21830cee5ef22701f9641a4418d04c0414aeff08876b34ab56a1d425a1225833549adb841b51c9b3176a272bdebba1d078478f62b397f33c8d")]),
    "hotp": ("RFC 4226 appendix D, 6 digits", "secret, counter",
             [(S20, i, c) for i, c in enumerate("755224 287082 359152 969429 338314 254676 287922 162583 399871 520489".split())]),
    "totp-sha1": ("RFC 6238 appendix B, 8 digits, step 30 s, T0 = 0", "secret, unix_time",
                  [(S20, t, c) for t, c in zip(TIMES, "94287082 07081804 14050471 89005924 69279037 65353130".split())]),
    "totp-sha256": ("RFC 6238 appendix B, 8 digits, step 30 s, T0 = 0", "secret, unix_time",
                    [(S32, t, c) for t, c in zip(TIMES, "46119246 68084774 67062674 91819424 90698825 77737706".split())]),
    "totp-sha512": ("RFC 6238 appendix B, 8 digits, step 30 s, T0 = 0", "secret, unix_time",
                    [(S64, t, c) for t, c in zip(TIMES, "90693936 25091201 99943326 93441116 38618901 47863826".split())]),
}


def _hkdf(ikm, salt, info, n):
    prk, out, t = hmac.new(salt or b"\0" * 32, ikm, hashlib.sha256).digest(), b"", b""
    for i in range(1, -(-n // 32) + 1):
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest(); out += t
    return out[:n]


def _otp(secret, counter, digits, alg):
    d = hmac.new(secret, struct.pack(">Q", counter), alg).digest(); o = d[-1] & 15
    return str((int.from_bytes(d[o:o + 4], "big") & 0x7fffffff) % 10 ** digits).zfill(digits)


OWN = {   # the same constructions from Python's own hmac and hashlib, used by selftest
    "hmac-sha256": lambda k, m: hmac.new(k, m, hashlib.sha256).digest(),
    "hkdf-sha256": _hkdf,
    "hkdf-extract-sha256": lambda salt, ikm: hmac.new(salt or b"\0" * 32, ikm, hashlib.sha256).digest(),
    "pbkdf2-sha1": lambda p, s, c, n: hashlib.pbkdf2_hmac("sha1", p, s, c, n),
    "pbkdf2-sha256": lambda p, s, c, n: hashlib.pbkdf2_hmac("sha256", p, s, c, n),
    "hotp": lambda s, c: _otp(s, c, 6, "sha1"),
    "totp-sha1": lambda s, t: _otp(s, t // 30, 8, "sha1"),
    "totp-sha256": lambda s, t: _otp(s, t // 30, 8, "sha256"),
    "totp-sha512": lambda s, t: _otp(s, t // 30, 8, "sha512"),
}


def shown(v):
    if isinstance(v, (bytes, bytearray)):
        return "hex:" + bytes(v).hex() if len(v) else "(empty)"
    return repr(v)


def norm(v):
    """Bring a result to the form the expected values are stored in; a second value says what is wrong with its type."""
    if isinstance(v, (bytes, bytearray)): return bytes(v).hex(), ""
    if isinstance(v, bool) or v is None: return repr(v), "returned %r" % v
    if isinstance(v, int): return str(v), "returned an int: return the code as a string, or leading zeros are lost"
    return str(v).strip().lower(), ""


def run(name, fn):
    bad = 0
    for i, case in enumerate(SETS[name][2], 1):
        args, want = case[:-1], case[-1]
        try: got, note = norm(fn(*args))
        except Exception as e: got, note = "%s: %s" % (type(e).__name__, e), "raised"
        ok = got == want
        bad += not ok
        print("%s case %d %s" % (name, i, "ok" if ok else "MISMATCH"))
        if not ok:
            print("   arguments (%s): %s" % (SETS[name][1], ", ".join(shown(a) for a in args)))
            print("   expected %s\n   got      %s%s" % (want, got, ("   <- " + note) if note else ""))
    return bad


def load(spec):
    path, _, expr = spec.partition(":")
    if not expr or not os.path.isfile(path): sys.exit("give FILE:FUNC, for example kdf.py:hkdf (no such file: %r)" % path)
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    s = importlib.util.spec_from_file_location(os.path.splitext(os.path.basename(path))[0], path)
    mod = importlib.util.module_from_spec(s); s.loader.exec_module(mod)
    try: fn = eval(expr, vars(mod))
    except Exception as e: sys.exit("cannot find %r in %s: %s" % (expr, path, e))
    if not callable(fn): sys.exit("%r in %s is not a function" % (expr, path))
    return fn


def main(a):
    if a[:1] == ["list"]:
        for k, (src, args, cases) in SETS.items(): print("%-20s %d cases  f(%s)   %s" % (k, len(cases), args, src))
    elif len(a) == 2 and a[0] == "show" and a[1] in SETS:
        src, args, cases = SETS[a[1]]; print("%s: %s\narguments: %s" % (a[1], src, args))
        for i, case in enumerate(cases, 1): print("case %d: %s\n   -> %s" % (i, ", ".join(shown(v) for v in case[:-1]), case[-1]))
    elif len(a) == 3 and a[0] == "check" and a[1] in SETS:
        bad = run(a[1], load(a[2])); n = len(SETS[a[1]][2])
        print("%s: %d of %d cases match%s" % (a[1], n - bad, n, "" if bad else " (%s)" % SETS[a[1]][0]))
        return 1 if bad else 0
    elif a == ["selftest"]:
        bad = sum(run(k, OWN[k]) for k in SETS)
        print("selftest: %d stored vectors disagree with Python's hmac/hashlib" % bad)
        return 1 if bad else 0
    else:
        print(__doc__.strip()); print("sets: " + ", ".join(SETS))
        return 0 if not a or a[0] in ("-h", "--help", "help") else 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
