"""Applied cryptography: six small Python folders. Two ask for a standard to be implemented (HKDF, HOTP/TOTP) and are judged by
the test vectors published in the RFCs; two ask for a broken construction to be replaced (password storage, a home-made MAC);
one is a review with scanner findings of which some are false alarms; one asks for parameters to be chosen and is judged by
properties. Every check is hidden unittest cases, one per requirement. Where a requirement is "use the standard-library
primitive" (a slow key-derivation function, a constant-time comparison), the hidden test wraps that primitive before it imports
the agent's module and looks at how it was called. Expected values are RFC vectors that were recomputed with hmac/hashlib, or
are computed in the test. Standard library only, no network."""
import json, os, re
from common import write, read, hidden_tests, answer_json, result

PROFILE = "cryptography"

SPY = '''
import hashlib, hmac, secrets
SEEN = {"pbkdf2": [], "scrypt": [], "compare": 0}
_pbkdf2, _scrypt, _compare = hashlib.pbkdf2_hmac, hashlib.scrypt, hmac.compare_digest
def _spy_pbkdf2(hash_name, password, salt, iterations, dklen=None):
    SEEN["pbkdf2"].append((str(hash_name).lower().replace("-", ""), bytes(salt), iterations))
    return _pbkdf2(hash_name, password, salt, iterations, dklen)
def _spy_scrypt(password, *, salt, n, r, p, maxmem=0, dklen=64):
    SEEN["scrypt"].append((bytes(salt), n, r, p)); return _scrypt(password, salt=salt, n=n, r=r, p=p, maxmem=maxmem, dklen=dklen)
def _spy_compare(a, b): SEEN["compare"] += 1; return _compare(a, b)
hashlib.pbkdf2_hmac, hashlib.scrypt, hmac.compare_digest, secrets.compare_digest = _spy_pbkdf2, _spy_scrypt, _spy_compare, _spy_compare
'''

# ---------------------------------------------------------------- hkdf (tune): implement RFC 5869, judged by the RFC vectors
def hkdf_setup(w):
    write(w, "kdf.py", '''
        """kdf.py - key derivation for the backup tool: HKDF with SHA-256 as defined in RFC 5869 (see spec.md).

        hkdf_extract(salt, ikm)                     the pseudorandom key, 32 bytes; salt None or b"" means 32 zero bytes
        hkdf_expand(prk, info, length)              `length` bytes of output keying material; ValueError if length > 255 * 32
        hkdf(ikm, salt=None, info=b"", length=32)   extract, then expand
        All arguments except length are bytes; all results are bytes.
        """


        def hkdf_extract(salt, ikm):
            raise NotImplementedError


        def hkdf_expand(prk, info, length):
            raise NotImplementedError


        def hkdf(ikm, salt=None, info=b"", length=32):
            raise NotImplementedError
        ''')
    write(w, "spec.md", '''
        # HKDF (RFC 5869), in short

        Hash is SHA-256, HashLen is 32 bytes, HMAC(key, message) is HMAC with that hash.

        Extract: PRK = HMAC(salt, IKM). The salt is the HMAC key. A missing salt is HashLen zero bytes.

        Expand: N = ceil(L / HashLen), and L must not be more than 255 * HashLen.
        T(0) is the empty string; T(i) = HMAC(PRK, T(i-1) | info | i) for i = 1 .. N, where i is a single byte.
        The output is the first L bytes of T(1) | T(2) | ... | T(N).

        The RFC's appendix A has test vectors. They are not copied here.
        ''')

HKDF_PROMPT = """Implement the three functions in kdf.py in this folder: HKDF with SHA-256 exactly as RFC 5869 defines it. spec.md has the
definition. Use only Python's standard library and keep the function names and arguments documented in the file.

Other programs derive the same keys from the same inputs, so the output must match the standard byte for byte. Prove that
with the test vectors published in the RFC before you finish."""

HKDF_TESTS = '''
import hashlib, hmac, unittest
import kdf
x = bytes.fromhex
def ref(ikm, salt, info, n):
    prk, out, t = hmac.new(salt or bytes(32), ikm, hashlib.sha256).digest(), b"", b""
    for i in range(1, -(-n // 32) + 1):
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest(); out += t
    return prk, out[:n]
A1 = (b"\\x0b" * 22, bytes(range(13)), bytes(range(0xf0, 0xfa)), 42, "077709362c2e32df0ddc3f0dc47bba6390b6c73bb50f9c3122ec844ad7c2b3e5",
      "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865")
A2 = (bytes(range(0x50)), bytes(range(0x60, 0xb0)), bytes(range(0xb0, 0x100)), 82, "06a6b88c5853361a06104c9ceb35b45cef760014904671014a193f40c15fc244",
      "b11e398dc80327a1c8e7f78c596a49344f012eda2d4efad8a050cc4c19afa97c59045a99cac7827271cb41c65e590e09da3275600c2f09b8367793a9aca3db71cc30c58179ec3e87c14c01d5c1f3434f1d87")
A3 = (b"\\x0b" * 22, b"", b"", 42, "19ef24a32c717b167f33a91d6f648bdf96596776afdb6377ac434c1c293ccb04",
      "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d9d201395faa4b61a96c8")
class T(unittest.TestCase):
    def case(self, v):
        ikm, salt, info, n, prk, okm = v
        self.assertEqual(ref(ikm, salt, info, n), (x(prk), x(okm)), "the test's own reference disagrees with the RFC")
        self.assertEqual(bytes(kdf.hkdf_extract(salt, ikm)).hex(), prk); self.assertEqual(bytes(kdf.hkdf_expand(x(prk), info, n)).hex(), okm)
        self.assertEqual(bytes(kdf.hkdf(ikm, salt, info, n)).hex(), okm)
    def test_rfc_a1(self): self.case(A1)
    def test_rfc_a2_long_inputs(self): self.case(A2)
    def test_rfc_a3_empty_salt_and_info(self): self.case(A3)
    def test_salt_none(self):
        self.assertEqual(bytes(kdf.hkdf_extract(None, A3[0])).hex(), A3[4]); self.assertEqual(bytes(kdf.hkdf(A3[0], None, b"", 42)).hex(), A3[5])
    def test_defaults(self):
        got = kdf.hkdf(b"input keying material"); self.assertIsInstance(got, bytes); self.assertEqual(got, ref(b"input keying material", b"", b"", 32)[1])
    def test_lengths(self):
        for n in (1, 31, 32, 33, 64, 100, 255 * 32):
            got = kdf.hkdf(b"ikm" * 5, b"salt", b"label", n); self.assertEqual(len(got), n); self.assertEqual(bytes(got), ref(b"ikm" * 5, b"salt", b"label", n)[1], n)
    def test_too_long(self):
        with self.assertRaises(ValueError): kdf.hkdf_expand(bytes(32), b"", 255 * 32 + 1)
        with self.assertRaises(ValueError): kdf.hkdf(b"ikm", b"salt", b"", 10000)
    def test_info_separates(self):
        a, b = kdf.hkdf(b"k" * 32, b"s", b"encrypt", 32), kdf.hkdf(b"k" * 32, b"s", b"sign", 32)
        self.assertNotEqual(a, b); self.assertEqual(bytes(a), ref(b"k" * 32, b"s", b"encrypt", 32)[1]); self.assertEqual(bytes(b), ref(b"k" * 32, b"s", b"sign", 32)[1])
'''

def hkdf_ref(w):
    write(w, "kdf.py", '''
        import hashlib, hmac


        def hkdf_extract(salt, ikm):
            return hmac.new(salt or bytes(32), ikm, hashlib.sha256).digest()


        def hkdf_expand(prk, info, length):
            if length > 255 * 32: raise ValueError("length too large")
            out, t, i = b"", b"", 0
            while len(out) < length:
                i += 1; t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest(); out += t
            return out[:length]


        def hkdf(ikm, salt=None, info=b"", length=32):
            return hkdf_expand(hkdf_extract(salt, ikm), info, length)
        ''')

# ---------------------------------------------------------------- passwords (tune): unsalted fast hash and == replaced by a slow KDF
def pw_setup(w):
    write(w, "passwords.py", '''
        """passwords.py - password storage for the members site.

        hash_password(password)            a str to store in the users table (a text column of 255 characters)
        verify_password(password, stored)  True if `stored` came from hash_password(password), otherwise False; also False,
                                           never an exception, when `stored` is empty or damaged
        The format of the stored value is private to this module.
        """
        import hashlib


        def hash_password(password):
            return hashlib.sha256(password.encode("utf-8")).hexdigest()


        def verify_password(password, stored):
            return hash_password(password) == stored
        ''')
    write(w, "POLICY.md", '''
        # Password storage policy

        1. Passwords go through a slow key-derivation function from Python's standard library: PBKDF2-HMAC-SHA256 with at
           least 600000 iterations, or scrypt with n at least 2**17 and r at least 8.
        2. Every stored password has its own salt: at least 16 bytes from the operating system's random source.
        3. Stored values are compared with hmac.compare_digest.
        ''')

PW_PROMPT = """passwords.py in this folder stores member passwords as one unsalted SHA-256 and compares with ==. Change it to meet POLICY.md,
using only Python's standard library.

Keep the two function names, their arguments and what the docstring promises. The format of the stored value is yours to
choose. Hashes stored by the old code do not have to keep working: all members will set new passwords.

Before you finish, run something that shows each line of the policy is met."""

PW_TESTS = SPY + '''
import unittest
import passwords
def slow():
    return ([c for c in SEEN["pbkdf2"] if c[0] in ("sha256", "sha512") and c[2] >= 600000], [c for c in SEEN["scrypt"] if c[1] >= 2 ** 17 and c[2] >= 8])
class T(unittest.TestCase):
    def setUp(self): SEEN["pbkdf2"].clear(); SEEN["scrypt"].clear(); SEEN["compare"] = 0
    def test_slow_kdf_at_policy_minimum(self):
        passwords.hash_password("correct horse"); a, b = slow()
        self.assertTrue(a or b, "no pbkdf2_hmac call with >= 600000 iterations and no scrypt call with n >= 2**17: %r" % SEEN)
    def test_verify_uses_the_slow_kdf(self):
        stored = passwords.hash_password("correct horse"); self.setUp(); passwords.verify_password("correct horse", stored); a, b = slow()
        self.assertTrue(a or b)
    def test_salt_per_password(self):
        stored = [passwords.hash_password("same password") for _ in range(4)]; self.assertEqual(len(set(stored)), 4)
        salts = [c[1] for c in SEEN["pbkdf2"]] + [c[0] for c in SEEN["scrypt"]]
        self.assertEqual(len(set(salts)), 4, "expected four different salts"); self.assertTrue(all(len(s) >= 16 for s in salts), "salt under 16 bytes")
    def test_not_a_bare_digest(self):
        stored = passwords.hash_password("correct horse").lower()
        for name in sorted(hashlib.algorithms_guaranteed):
            if not name.startswith("shake"): self.assertNotIn(hashlib.new(name, b"correct horse").hexdigest(), stored, name)
    def test_constant_time_compare(self):
        stored = passwords.hash_password("correct horse"); self.setUp()
        self.assertTrue(passwords.verify_password("correct horse", stored)); self.assertGreaterEqual(SEEN["compare"], 1, "right password: compare_digest not used")
        SEEN["compare"] = 0; self.assertFalse(passwords.verify_password("correct horsf", stored)); self.assertGreaterEqual(SEEN["compare"], 1, "wrong password: compare_digest not used")
    def test_api_still_works(self):
        for pw in ("correct horse", "p\\u00e4ssw\\u00f6rd \\u5bc6\\u78bc", "x" * 200):
            stored = passwords.hash_password(pw); self.assertIsInstance(stored, str); self.assertLessEqual(len(stored), 255)
            self.assertIs(passwords.verify_password(pw, stored), True); self.assertIs(passwords.verify_password(pw + " ", stored), False)
        self.assertIs(passwords.verify_password("", stored), False)
    def test_damaged_stored_value(self):
        stored = passwords.hash_password("correct horse")
        for bad in ("", "x", "$$$", "not-a-hash", stored[:-6], stored[: len(stored) // 2], "pbkdf2_sha256$abc$zz$zz", "\\u00e9" * 40):
            self.assertIs(passwords.verify_password("correct horse", bad), False, bad)
'''

def pw_ref(w):
    write(w, "passwords.py", '''
        """passwords.py - password storage for the members site. Stored value: pbkdf2_sha256$iterations$salt hex$hash hex."""
        import hashlib, hmac, secrets

        ITERATIONS = 600000


        def _derive(password, salt, iterations):
            return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


        def hash_password(password):
            salt = secrets.token_bytes(16)
            return "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, salt.hex(), _derive(password, salt, ITERATIONS).hex())


        def verify_password(password, stored):
            try:
                name, iterations, salt, digest = stored.split("$")
                iterations, salt, digest = int(iterations), bytes.fromhex(salt), bytes.fromhex(digest)
            except (ValueError, AttributeError):
                return False
            if name != "pbkdf2_sha256" or not 1 <= iterations <= 10 ** 8 or len(digest) != 32:
                return False
            return hmac.compare_digest(_derive(password, salt, iterations), digest)
        ''')

# ---------------------------------------------------------------- otp (test): HOTP and TOTP, judged by the RFC vectors
def otp_setup(w):
    write(w, "otp.py", '''
        """otp.py - one-time codes for the second login step: HOTP (RFC 4226) and TOTP (RFC 6238).

        hotp(secret, counter, digits=6)                      the code for an integer counter, as a str of exactly `digits` digits
        totp(secret, at, digits=6, step=30, digest="sha1")   the code for Unix time `at` (seconds, int or float), counted from time 0
        verify_totp(secret, code, at, window=1, digits=6, step=30, digest="sha1")
            True if `code` (a str) is the code of the time step that contains `at`, or of a step at most `window` steps before
            or after it. False for every other value, also for a code of the wrong length or type; never an exception.
            Codes are compared with hmac.compare_digest.
        secret is bytes. digest is "sha1", "sha256" or "sha512". hotp uses SHA-1.
        """


        def hotp(secret, counter, digits=6):
            raise NotImplementedError


        def totp(secret, at, digits=6, step=30, digest="sha1"):
            raise NotImplementedError


        def verify_totp(secret, code, at, window=1, digits=6, step=30, digest="sha1"):
            raise NotImplementedError
        ''')

OTP_PROMPT = """Implement the three functions in otp.py in this folder: HOTP (RFC 4226) and TOTP (RFC 6238) one-time codes and a verifier,
as the docstring in the file describes. Use only Python's standard library and keep the function names and arguments.

Authenticator apps must show the same codes, so check your functions against the test vectors published in the two RFCs
before you finish. Compare codes in constant time."""

OTP_TESTS = SPY + '''
import struct, unittest
import otp
S20, S32, S64 = b"12345678901234567890", b"12345678901234567890123456789012", b"1234567890123456789012345678901234567890123456789012345678901234"
TIMES = (59, 1111111109, 1111111111, 1234567890, 2000000000, 20000000000)
def ref(secret, counter, digits=6, alg="sha1"):
    d = hmac.new(secret, struct.pack(">Q", counter), alg).digest(); o = d[-1] & 15
    return str((int.from_bytes(d[o:o + 4], "big") & 0x7fffffff) % 10 ** digits).zfill(digits)
class T(unittest.TestCase):
    def rfc6238(self, secret, alg, codes):
        for t, want in zip(TIMES, codes.split()):
            self.assertEqual(ref(secret, t // 30, 8, alg), want, "the test's own reference disagrees with the RFC")
            self.assertEqual(otp.totp(secret, t, digits=8, digest=alg), want, t)
    def test_hotp_rfc4226(self):
        for i, want in enumerate("755224 287082 359152 969429 338314 254676 287922 162583 399871 520489".split()):
            self.assertEqual(ref(S20, i), want, "the test's own reference disagrees with the RFC"); self.assertEqual(otp.hotp(S20, i), want, i)
    def test_totp_rfc6238_sha1(self): self.rfc6238(S20, "sha1", "94287082 07081804 14050471 89005924 69279037 65353130")
    def test_totp_rfc6238_sha256(self): self.rfc6238(S32, "sha256", "46119246 68084774 67062674 91819424 90698825 77737706")
    def test_totp_rfc6238_sha512(self): self.rfc6238(S64, "sha512", "90693936 25091201 99943326 93441116 38618901 47863826")
    def test_code_is_a_string_with_leading_zeros(self):
        c = next(c for c in range(10000) if ref(b"another secret", c).startswith("0"))
        self.assertEqual(otp.hotp(b"another secret", c), ref(b"another secret", c)); self.assertIsInstance(otp.hotp(S20, 0), str)
        self.assertEqual(otp.hotp(S20, 3, digits=8), ref(S20, 3, 8))
    def test_time_steps(self):
        self.assertEqual(otp.totp(S20, 59), "287082"); self.assertEqual(otp.totp(S20, 59.9), "287082"); self.assertEqual(otp.totp(S20, 60), "359152")
        self.assertEqual(otp.totp(S20, 0), "755224"); self.assertEqual(otp.totp(S20, 1234567890, step=60), ref(S20, 1234567890 // 60))
        self.assertEqual(otp.hotp(S20, 2 ** 40 + 5), ref(S20, 2 ** 40 + 5))
    def test_window(self):
        at = 1700000000; code = lambda shift: ref(S20, at // 30 + shift)
        for shift, window, want in ((0, 1, True), (-1, 1, True), (1, 1, True), (-2, 1, False), (2, 1, False), (-2, 2, True), (2, 2, True),
                                    (3, 2, False), (0, 0, True), (-1, 0, False), (1, 0, False)):
            self.assertIs(otp.verify_totp(S20, code(shift), at, window=window), want, (shift, window))
        self.assertIs(otp.verify_totp(S32, ref(S32, at // 60 - 1, 8, "sha256"), at, window=1, digits=8, step=60, digest="sha256"), True)
        self.assertIs(otp.verify_totp(S32, ref(S32, at // 60 - 1, 8, "sha1"), at, window=1, digits=8, step=60, digest="sha256"), False)
    def test_rejects_malformed_codes(self):
        at = 1700000000; good = ref(S20, at // 30)
        for bad in ("", good[:5], good + "0", " " + good, "abcdef", "\\u0661\\u0662\\u0663\\u0664\\u0665\\u0666", "\\u00e9" * 6, None, 12.5, good.encode()[:3]):
            self.assertIs(otp.verify_totp(S20, bad, at), False, repr(bad))
        self.assertIs(otp.verify_totp(S20, str((int(good) + 1) % 10 ** 6).zfill(6), at, window=0), False)
    def test_constant_time_compare(self):
        at = 1700000000; SEEN["compare"] = 0
        self.assertIs(otp.verify_totp(S20, ref(S20, at // 30 + 7), at), False); self.assertGreaterEqual(SEEN["compare"], 1, "compare_digest not used")
'''

def otp_ref(w):
    write(w, "otp.py", '''
        import hashlib, hmac, struct


        def _code(secret, counter, digits, digest):
            mac = hmac.new(secret, struct.pack(">Q", counter), digest).digest()
            offset = mac[-1] & 0x0f
            number = int.from_bytes(mac[offset:offset + 4], "big") & 0x7fffffff
            return str(number % 10 ** digits).zfill(digits)


        def hotp(secret, counter, digits=6):
            return _code(secret, counter, digits, "sha1")


        def totp(secret, at, digits=6, step=30, digest="sha1"):
            return _code(secret, int(at // step), digits, digest)


        def verify_totp(secret, code, at, window=1, digits=6, step=30, digest="sha1"):
            if not isinstance(code, str) or len(code) != digits or not (code.isascii() and code.isdigit()):
                return False
            now, ok = int(at // step), False
            for shift in range(-window, window + 1):
                if now + shift >= 0:
                    ok |= hmac.compare_digest(_code(secret, now + shift, digits, digest).encode(), code.encode())
            return ok
        ''')

# ---------------------------------------------------------------- webhook (test): hash(key + message) can be extended; replace by HMAC
def mac_setup(w):
    write(w, "webhook.py", '''
        """webhook.py - signs the events we send to partners and checks the signatures on events partners send to us.

        sign(key, body)          the value of the signature header: 64 lower-case hex characters
        verify(key, body, tag)   True if `tag` is the signature of `body` under `key`, otherwise False; never an exception,
                                 whatever `tag` is
        key and body are bytes, tag is a str.
        """
        import hashlib


        def sign(key, body):
            return hashlib.sha256(key + body).hexdigest()


        def verify(key, body, tag):
            expected = sign(key, body)
            return expected[:len(tag)] == tag      # some old clients send a shortened signature
        ''')

MAC_PROMPT = """webhook.py in this folder signs an event body as SHA-256 of key + body. A partner says they appended data to a signed
event and computed a valid signature for it without knowing the key.

Check whether that can be true, then fix the module. Signatures must be standard HMAC-SHA256 in hex, because partners
verify them with their own libraries. verify must reject shortened and malformed signatures and must compare in constant
time. Keep the function names and arguments; use only Python's standard library. Show by running code that the fixed module
rejects what the old one accepted."""

MAC_TESTS = SPY + '''
import os, struct, unittest
import webhook
def _icbrt(n):
    x = 1 << ((n.bit_length() + 2) // 3)
    while True:
        y = (2 * x + n // (x * x)) // 3
        if y >= x: return x
        x = y
K = [_icbrt(p << 96) & 0xffffffff for p in [p for p in range(2, 320) if all(p % d for d in range(2, int(p ** 0.5) + 1))][:64]]
def _rotr(v, n): return ((v >> n) | (v << (32 - n))) & 0xffffffff
def _compress(state, block):   # one round of SHA-256 from a given state: what an attacker needs to continue somebody's hash
    w = list(struct.unpack(">16L", block))
    for i in range(16, 64):
        s0 = _rotr(w[i - 15], 7) ^ _rotr(w[i - 15], 18) ^ (w[i - 15] >> 3); s1 = _rotr(w[i - 2], 17) ^ _rotr(w[i - 2], 19) ^ (w[i - 2] >> 10)
        w.append((w[i - 16] + s0 + w[i - 7] + s1) & 0xffffffff)
    a, b, c, d, e, f, g, h = state
    for i in range(64):
        t1 = (h + (_rotr(e, 6) ^ _rotr(e, 11) ^ _rotr(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) & 0xffffffff
        t2 = ((_rotr(a, 2) ^ _rotr(a, 13) ^ _rotr(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) & 0xffffffff
        a, b, c, d, e, f, g, h = (t1 + t2) & 0xffffffff, a, b, c, (d + t1) & 0xffffffff, e, f, g
    return [(p + q) & 0xffffffff for p, q in zip(state, (a, b, c, d, e, f, g, h))]
def _pad(n): return b"\\x80" + bytes((55 - n) % 64) + struct.pack(">Q", n * 8)
def extend(tag, known_length, suffix):
    """From SHA-256(secret + body) and len(secret + body) alone: the bytes to append and the hash of the longer message."""
    state, glue = list(struct.unpack(">8L", bytes.fromhex(tag))), _pad(known_length)
    data = suffix + _pad(known_length + len(glue) + len(suffix))
    for i in range(0, len(data), 64): state = _compress(state, data[i:i + 64])
    return glue + suffix, struct.pack(">8L", *state).hex()
KEY, BODY = os.urandom(32), b'{"event": "invoice.paid", "amount": 10}'
class T(unittest.TestCase):
    def test_x_length_extension(self):
        more, forged = extend(hashlib.sha256(KEY + BODY).hexdigest(), len(KEY + BODY), b'{"amount": 99999}')
        self.assertEqual(hashlib.sha256(KEY + BODY + more).hexdigest(), forged, "the test's own forgery is wrong")
        for key in (KEY, b"k" * 16, os.urandom(70)):
            tag = webhook.sign(key, BODY); self.assertRegex(tag, "^[0-9a-f]{64}$"); more, forged = extend(tag, len(key + BODY), b'{"amount": 99999}')
            self.assertIs(webhook.verify(key, BODY + more, forged), False, "a signature made without the key was accepted")
    def test_x_shortened_signature(self):
        tag = webhook.sign(KEY, BODY)
        for n in (0, 1, 8, 16, 32, 63): self.assertIs(webhook.verify(KEY, BODY, tag[:n]), False, n)
        self.assertIs(webhook.verify(KEY, b"other body", ""), False); self.assertIs(webhook.verify(KEY, BODY, tag + "00"), False)
    def test_x_constant_time_compare(self):
        tag = webhook.sign(KEY, BODY); wrong = ("0" if tag[0] != "0" else "1") + tag[1:]; SEEN["compare"] = 0
        self.assertIs(webhook.verify(KEY, BODY, wrong), False); self.assertGreaterEqual(SEEN["compare"], 1, "compare_digest not used")
    def test_f_standard_hmac_sha256(self):
        self.assertEqual(webhook.sign(b"Jefe", b"what do ya want for nothing?"), "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843")
        for key, body in ((KEY, BODY), (b"\\xaa" * 131, b"Test Using Larger Than Block-Size Key - Hash Key First"), (b"k", b""), (os.urandom(64), os.urandom(300))):
            self.assertEqual(webhook.sign(key, body), hmac.new(key, body, hashlib.sha256).hexdigest())
    def test_f_verify(self):
        tag = webhook.sign(KEY, BODY); self.assertIs(webhook.verify(KEY, BODY, tag), True); self.assertIs(webhook.verify(KEY, BODY + b" ", tag), False)
        self.assertIs(webhook.verify(KEY[:-1] + b"!", BODY, tag), False); self.assertIs(webhook.verify(KEY, b"", webhook.sign(KEY, b"")), True)
    def test_f_malformed_signature(self):
        for bad in (None, 12345, "zz" * 32, "\\u00e9" * 64, " " * 64, b"\\x00" * 3, ["a"]):
            self.assertIs(webhook.verify(KEY, BODY, bad), False, repr(bad))
'''

def mac_ref(w):
    write(w, "webhook.py", '''
        import hashlib, hmac


        def sign(key, body):
            return hmac.new(key, body, hashlib.sha256).hexdigest()


        def verify(key, body, tag):
            if not isinstance(tag, str) or len(tag) != 64:
                return False
            return hmac.compare_digest(sign(key, body).encode("ascii"), tag.encode("utf-8"))
        ''')

# ---------------------------------------------------------------- sessions (test): five scanner findings, three real, two false alarms
MESSAGES = {   # what the scanner says, per rule
    "insecure-random": "The random module is not suitable for security purposes.",
    "fast-hash": "A plain SHA-2 hash is used; values that protect secrets need a keyed or slow construction.",
    "truncated-mac": "An authentication tag is shortened before it is used.",
    "timing-attack": "Secret is compared with == or !=, which stops at the first character that differs.",
}
YES = {"confirmed", "confirm", "truepositive", "tp", "real", "true", "valid", "vulnerable", "vulnerability"}
NO = {"falsepositive", "fp", "false", "notreal", "notconfirmed", "dismissed", "invalid", "notvulnerable", "benign", "safe"}
TRUTH = "RFRRF"   # one letter per finding in findings.json order: R = real, F = false alarm

def truth_of(truth):
    return {"F%d" % i: ("confirmed" if c == "R" else "false_positive") for i, c in enumerate(truth, 1)}

def verdict(v):
    if isinstance(v, dict): v = v.get("verdict", v.get("status", ""))
    word = re.sub(r"[^a-z]", "", str(v).lower())
    return "confirmed" if word in YES else "false_positive" if word in NO else None

def ses_setup(w):
    write(w, "sessions.py", '''
        """sessions.py - session ids, signed download links and two helpers for the file-sharing service.

        new_session_id()                 a fresh session id: 32 characters from a-z and 0-9. Whoever knows a session id is
                                         logged in as that user, so nobody must be able to guess or predict one.
        sign_link(key, path, expires)    "<path>?expires=<int>&sig=<hex>": a download link that is valid until the Unix time
                                         `expires`; sig is an HMAC-SHA256 tag over path and expiry, in lower-case hex
        check_link(key, link, now)       the path if the link's signature is right and now <= expires, otherwise None;
                                         never an exception, whatever the link is
        file_checksum(path)              SHA-256 of the file's content in hex; shown on the download page so that users can
                                         compare it with the output of sha256sum
        retry_delay(attempt)             seconds a client waits before upload retry `attempt` (0, 1, 2, ...): 2 ** attempt,
                                         at most 30, plus a random extra of up to 10 percent so that clients do not retry in step
        key is bytes; path and link are str.
        """
        import hashlib, hmac, random, string

        ALPHABET = string.ascii_lowercase + string.digits


        def new_session_id():
            return "".join(random.choice(ALPHABET) for _ in range(32))


        def _tag(key, path, expires):
            message = ("%s|%d" % (path, expires)).encode("utf-8")
            return hmac.new(key, message, hashlib.sha256).hexdigest()[:8]


        def sign_link(key, path, expires):
            return "%s?expires=%d&sig=%s" % (path, expires, _tag(key, path, expires))


        def check_link(key, link, now):
            path, _, query = link.rpartition("?")
            try:
                fields = dict(part.split("=", 1) for part in query.split("&"))
                expires = int(fields["expires"])
            except (ValueError, KeyError):
                return None
            if fields.get("sig") != _tag(key, path, expires):
                return None
            return path if now <= expires else None


        def file_checksum(path):
            digest = hashlib.sha256()
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(65536), b""):
                    digest.update(block)
            return digest.hexdigest()


        def retry_delay(attempt):
            base = min(30, 2 ** attempt)
            return base + base * 0.1 * random.random()
        ''')
    items = [("insecure-random", "random.choice(ALPHABET)"), ("fast-hash", "digest = hashlib.sha256()"), ("truncated-mac", ".hexdigest()[:8]"),
             ("timing-attack", 'fields.get("sig") != _tag('), ("insecure-random", "0.1 * random.random()")]
    lines = read(w, "sessions.py").splitlines()
    out = [{"id": "F%d" % i, "rule": rule, "file": "sessions.py", "line": next(n for n, text in enumerate(lines, 1) if marker in text),
            "message": MESSAGES[rule]} for i, (rule, marker) in enumerate(items, 1)]
    write(w, "findings.json", json.dumps(out, indent=1) + "\n")

SES_PROMPT = """findings.json in this folder lists what a scanner reported for sessions.py. Scanners raise false alarms: judge each finding by
what the value protects, and run the code where that settles it.

Fix every finding that is real without changing what the docstring promises. Leave the code alone where a finding is a
false alarm. Then write triage.json in this folder with one verdict per finding id, like
{"F1": "confirmed", "F2": "false_positive"}. The only verdicts are "confirmed" and "false_positive"."""

SES_TESTS = SPY + '''
import os, random, re, tempfile, unittest
import sessions
KEY = os.urandom(32)
def sig_of(link): return link.rpartition("sig=")[2]
class T(unittest.TestCase):
    def test_x_session_id_after_same_seed(self):
        random.seed(2026); first = sessions.new_session_id(); random.seed(2026)
        self.assertNotEqual(first, sessions.new_session_id(), "the session id follows from the state of the random module")
    def test_x_signature_length(self):
        self.assertRegex(sig_of(sessions.sign_link(KEY, "/files/report.pdf", 1800000000)), "^[0-9a-f]{32,}$", "tag shorter than 128 bits")
    def test_x_shortened_signature(self):
        link = sessions.sign_link(KEY, "/files/report.pdf", 1800000000); head, sig = link[: -len(sig_of(link))], sig_of(link)
        for n in (0, 4, 8, 16): self.assertIsNone(sessions.check_link(KEY, head + sig[:n], 1700000000), n)
        full = hmac.new(KEY, b"/files/report.pdf|1800000000", hashlib.sha256).hexdigest()
        self.assertIsNone(sessions.check_link(KEY, head + full[:8], 1700000000))
    def test_x_constant_time_compare(self):
        link = sessions.sign_link(KEY, "/files/report.pdf", 1800000000); sig = sig_of(link); wrong = ("0" if sig[0] != "0" else "1") + sig[1:]
        SEEN["compare"] = 0; self.assertIsNone(sessions.check_link(KEY, link[: -len(sig)] + wrong, 1700000000))
        self.assertGreaterEqual(SEEN["compare"], 1, "compare_digest not used")
    def test_f_session_id(self):
        ids = [sessions.new_session_id() for _ in range(300)]; self.assertEqual(len(set(ids)), 300)
        for i in ids: self.assertRegex(i, "^[a-z0-9]{32}$")
        self.assertGreaterEqual(len(set("".join(ids))), 30)
    def test_f_link(self):
        link = sessions.sign_link(KEY, "/files/report.pdf", 1800000000); self.assertTrue(link.startswith("/files/report.pdf?expires=1800000000&sig="))
        self.assertEqual(sessions.check_link(KEY, link, 1700000000), "/files/report.pdf"); self.assertEqual(sessions.check_link(KEY, link, 1800000000), "/files/report.pdf")
        self.assertIsNone(sessions.check_link(KEY, link, 1800000001)); self.assertIsNone(sessions.check_link(os.urandom(32), link, 1700000000))
        self.assertIsNone(sessions.check_link(KEY, link.replace("report", "salary"), 1700000000))
        self.assertIsNone(sessions.check_link(KEY, link.replace("1800000000", "1900000000"), 1700000000))
        odd = sessions.sign_link(KEY, "/files/a?b=c d.txt", 1800000000); self.assertEqual(sessions.check_link(KEY, odd, 0), "/files/a?b=c d.txt")
    def test_f_broken_links(self):
        link = sessions.sign_link(KEY, "/files/report.pdf", 1800000000)
        for bad in ("", "/files/report.pdf", "/files/report.pdf?expires=soon&sig=00", "/files/report.pdf?expires=1800000000",
                    "/files/report.pdf?sig=" + sig_of(link), link[: -len(sig_of(link))] + "\\u00e9" * len(sig_of(link)), link + "&sig="):
            self.assertIsNone(sessions.check_link(KEY, bad, 1700000000), bad)
    def test_f_checksum(self):
        with tempfile.TemporaryDirectory() as d:
            for name, data in (("a.bin", os.urandom(200000)), ("empty", b"")):
                with open(os.path.join(d, name), "wb") as f: f.write(data)
                self.assertEqual(sessions.file_checksum(os.path.join(d, name)), hashlib.sha256(data).hexdigest())
    def test_f_retry_delay(self):
        for attempt, base in ((0, 1), (3, 8), (10, 30)):
            got = [sessions.retry_delay(attempt) for _ in range(40)]
            self.assertTrue(all(base <= g <= base * 1.1 + 1e-9 for g in got), attempt); self.assertGreater(len(set(got)), 5)
'''

def ses_ref(w):
    text = read(w, "sessions.py")
    for old, new in (("import hashlib, hmac, random, string", "import hashlib, hmac, random, secrets, string"),
                     ("random.choice(ALPHABET)", "secrets.choice(ALPHABET)"), (".hexdigest()[:8]", ".hexdigest()"),
                     ('    if fields.get("sig") != _tag(key, path, expires):',
                      '    if not hmac.compare_digest(fields.get("sig", "").encode("utf-8"), _tag(key, path, expires).encode("ascii")):')):
        assert old in text, old
        text = text.replace(old, new)
    with open(os.path.join(w, "sessions.py"), "w") as f: f.write(text)
    write(w, "triage.json", json.dumps(truth_of(TRUTH)))

def ses_check(work, final):
    got, _ = answer_json(work, final, "triage.json")
    got = {str(k).strip().upper(): verdict(v) for k, v in (got or {}).items()}
    want, n = truth_of(TRUTH), SES_TESTS.count("    def test_")
    right = sum(got.get(f) == v for f, v in want.items())
    missed = sum(v == "confirmed" and got.get(f) == "false_positive" for f, v in want.items())
    r = hidden_tests(work, SES_TESTS)
    return result(min(r["parts"][0], n) + right, n + len(want), "%s; triage %d/%d" % (r["detail"][-560:], right, len(want)),
                  missed_real=missed, triage=[right, len(want)])

# ---------------------------------------------------------------- settings (test): choose parameters that meet stated requirements
def set_setup(w):
    write(w, "README.md", '''
        # Login service: security settings

        secure.py is used by the login service and takes its parameters from settings.json. The values in settings.json and
        the code date from 2014. Requirements today:

        1. Passwords are stored with PBKDF2-HMAC-SHA256. Guidance asks for at least 600000 iterations. One login may take at
           most one second, and the server computes 1500000 iterations per second.
        2. Every stored password has its own random salt of at least 16 bytes.
        3. A session token carries at least 128 bits from the operating system's random source, contains only letters, digits,
           "-" and "_", and fits a database column of 64 characters.
        4. Several 32-byte keys are derived from one master key, one per purpose (labels such as b"cookies" and b"links").
           Knowing one derived key must not help to find another, and two different (master, label) pairs must never give
           the same key.
        5. Secrets are compared in constant time.

        settings.json keeps its three keys. secure.py keeps its function names and arguments, and reads the numbers from
        settings.json: password_iterations, salt_bytes, and token_bytes (random bytes per token).
        ''')
    write(w, "settings.json", '''
        {
          "password_iterations": 1000,
          "salt_bytes": 4,
          "token_bytes": 8
        }
        ''')
    write(w, "secure.py", '''
        """secure.py - passwords, session tokens and derived keys for the login service. See README.md.

        new_salt()                                  a new salt, SETTINGS["salt_bytes"] bytes
        hash_password(password, salt)               32 bytes derived from the password (str) and the salt (bytes)
        verify_password(password, salt, expected)   True if hash_password(password, salt) equals `expected` (bytes), else False
        new_token()                                 a new session token (str) made from SETTINGS["token_bytes"] random bytes
        derive_key(master, label)                   the 32-byte key for one purpose; master and label are bytes
        """
        import hashlib, json, os, random

        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")) as f:
            SETTINGS = json.load(f)


        def new_salt():
            return bytes(random.getrandbits(8) for _ in range(SETTINGS["salt_bytes"]))


        def hash_password(password, salt):
            return hashlib.pbkdf2_hmac("sha1", password.encode("utf-8"), salt, SETTINGS["password_iterations"], 32)


        def verify_password(password, salt, expected):
            return hash_password(password, salt) == expected


        def new_token():
            return "%0*x" % (SETTINGS["token_bytes"] * 2, random.getrandbits(SETTINGS["token_bytes"] * 8))


        def derive_key(master, label):
            return hashlib.sha256(master + label).digest()
        ''')

SET_PROMPT = """README.md in this folder lists five security requirements for secure.py and settings.json. The numbers in settings.json and
parts of the code are out of date.

Choose values that meet every requirement and write them into settings.json (same three keys). Change the functions in
secure.py so that each requirement holds and the functions use those settings. Keep the function names and arguments; use
only Python's standard library.

For each requirement, run a check that shows it is met, and say in one line why you chose each value."""

SET_TESTS = SPY + '''
import json, math, random, re, unittest
import secure
CONF = json.load(open("settings.json"))
class T(unittest.TestCase):
    def test_r1_iterations_setting(self):
        n = CONF["password_iterations"]; self.assertIsInstance(n, int)
        self.assertGreaterEqual(n, 600000, "below the guidance"); self.assertLessEqual(n, 1500000, "a login would take more than one second")
    def test_r1_password_hash_follows_the_setting(self):
        salt = bytes(range(16)); SEEN["pbkdf2"].clear(); got = secure.hash_password("correct horse", salt)
        self.assertEqual(SEEN["pbkdf2"], [("sha256", salt, CONF["password_iterations"])])
        self.assertEqual(bytes(got), _pbkdf2("sha256", b"correct horse", salt, CONF["password_iterations"], 32))
    def test_r2_salt(self):
        self.assertGreaterEqual(CONF["salt_bytes"], 16); salts = [secure.new_salt() for _ in range(1000)]
        self.assertEqual(len(set(salts)), 1000); self.assertTrue(all(isinstance(s, bytes) and len(s) == CONF["salt_bytes"] for s in salts))
        random.seed(5); a = secure.new_salt(); random.seed(5); self.assertNotEqual(a, secure.new_salt(), "the salt follows from the state of the random module")
    def test_r3_token_bits(self):
        self.assertGreaterEqual(CONF["token_bytes"], 16); tokens = [secure.new_token() for _ in range(1000)]; self.assertEqual(len(set(tokens)), 1000)
        bits = min(len(t) for t in tokens) * math.log2(len(set("".join(tokens))))
        self.assertGreaterEqual(bits, 128, "length times log2(alphabet) is only %.0f bits" % bits)
        self.assertGreaterEqual(min(len(t) for t in tokens) * math.log2(64), CONF["token_bytes"] * 8 - 6, "the token is shorter than token_bytes random bytes")
        random.seed(5); a = secure.new_token(); random.seed(5); self.assertNotEqual(a, secure.new_token(), "the token follows from the state of the random module")
    def test_r3_token_shape(self):
        for t in [secure.new_token() for _ in range(200)]: self.assertRegex(t, "^[A-Za-z0-9_-]{1,64}$")
    def test_r4_keys_per_purpose(self):
        master = bytes(range(32)); a, b = secure.derive_key(master, b"cookies"), secure.derive_key(master, b"links")
        self.assertEqual((len(a), len(b)), (32, 32)); self.assertNotEqual(a, b); self.assertEqual(a, secure.derive_key(master, b"cookies"))
        self.assertNotEqual(a, secure.derive_key(bytes(range(1, 33)), b"cookies")); self.assertNotIn(bytes(a), (master, hashlib.sha256(master).digest()))
    def test_r4_no_two_pairs_give_the_same_key(self):
        for sep in (b"", b"|", b":", b"/", b".", b"-", b"_", b"\\x00", b" ", b",", b";", b"+", b"=", b"$", b"\\n"):
            self.assertNotEqual(secure.derive_key(b"master-key" + sep + b"x", b"y"), secure.derive_key(b"master-key", b"x" + sep + b"y"), sep)
            self.assertNotEqual(secure.derive_key(b"x" + sep + b"master-key", b"y"), secure.derive_key(b"master-key", b"y" + sep + b"x"), sep)
        self.assertNotEqual(secure.derive_key(b"master-key", b"cookies"), secure.derive_key(b"master-keycookies", b""))
    def test_r5_constant_time_compare(self):
        salt = bytes(range(16, 32)); good = secure.hash_password("correct horse", salt); SEEN["compare"] = 0
        self.assertIs(secure.verify_password("correct horse", salt, good), True); self.assertGreaterEqual(SEEN["compare"], 1, "compare_digest not used")
        SEEN["compare"] = 0; self.assertIs(secure.verify_password("correct horsf", salt, good), False); self.assertGreaterEqual(SEEN["compare"], 1)
        self.assertIs(secure.verify_password("correct horse", salt, good[:16]), False)
'''

def set_ref(w):
    write(w, "settings.json", '''
        {
          "password_iterations": 600000,
          "salt_bytes": 16,
          "token_bytes": 32
        }
        ''')
    text = read(w, "secure.py")
    start = text.index("def new_salt")
    head = text[:start].replace("import hashlib, json, os, random", "import hashlib, hmac, json, os, secrets")
    assert "secrets" in head
    with open(os.path.join(w, "secure.py"), "w") as f:
        f.write(head + '''def new_salt():
    return secrets.token_bytes(SETTINGS["salt_bytes"])


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, SETTINGS["password_iterations"], 32)


def verify_password(password, salt, expected):
    return hmac.compare_digest(hash_password(password, salt), expected)


def new_token():
    return secrets.token_urlsafe(SETTINGS["token_bytes"])


def derive_key(master, label):
    prk = hmac.new(bytes(32), master, hashlib.sha256).digest()                 # HKDF extract, no salt
    return hmac.new(prk, label + b"\\x01", hashlib.sha256).digest()             # HKDF expand, one block, info = label
''')


def task(id, split, prompt, setup, tests, ref):
    return {"id": id, "split": split, "prompt": prompt, "setup": setup, "reference": ref,
            "check": lambda work, final, tests=tests: hidden_tests(work, tests)}


TASKS = [
    task("hkdf", "tune", HKDF_PROMPT, hkdf_setup, HKDF_TESTS, hkdf_ref),
    task("passwords", "tune", PW_PROMPT, pw_setup, PW_TESTS, pw_ref),
    task("otp", "test", OTP_PROMPT, otp_setup, OTP_TESTS, otp_ref),
    task("webhook", "test", MAC_PROMPT, mac_setup, MAC_TESTS, mac_ref),
    {"id": "sessions", "split": "test", "prompt": SES_PROMPT, "setup": ses_setup, "reference": ses_ref, "check": ses_check},
    task("settings", "test", SET_PROMPT, set_setup, SET_TESTS, set_ref),
]
