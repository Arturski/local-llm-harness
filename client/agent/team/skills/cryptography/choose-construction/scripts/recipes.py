#!/usr/bin/env python3
"""recipes - the standard construction for a common need, as Python standard-library code. Standard library only.

  recipes.py list          the needs it covers
  recipes.py show NEED     the code for one need, ready to copy and adapt (names and formats are yours to change)
  recipes.py check         run every recipe once and test its properties; exit status 1 if one fails
"""
import sys

R = {}   # need: (one line, code, a test that runs in the code's namespace)

R["password"] = ("store a password so that a stolen table is slow to guess", '''
import hashlib, hmac, secrets

ITERATIONS = 600000          # PBKDF2-HMAC-SHA256 minimum; raise it when the server allows

def hash_password(password):
    salt = secrets.token_bytes(16)                       # new for every password
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return "pbkdf2_sha256$%d$%s$%s" % (ITERATIONS, salt.hex(), digest.hex())   # parameters travel with the hash

def verify_password(password, stored):
    try:
        name, iterations, salt, digest = stored.split("$")
        iterations, salt, digest = int(iterations), bytes.fromhex(salt), bytes.fromhex(digest)
    except (ValueError, AttributeError):
        return False
    if name != "pbkdf2_sha256" or len(digest) != 32:
        return False
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations), digest)
# alternative with more memory cost: hashlib.scrypt(pw, salt=salt, n=2**17, r=8, p=1, maxmem=2**28, dklen=32)
''', '''
a, b = hash_password("pw"), hash_password("pw")
assert a != b and verify_password("pw", a) and not verify_password("pW", a) and not verify_password("pw", a[:-4]) and not verify_password("pw", "")
''')

R["mac"] = ("prove that a message comes from a holder of the key and was not changed", '''
import hashlib, hmac

def sign(key, message):                                  # key: 32 random bytes; message: bytes
    return hmac.new(key, message, hashlib.sha256).hexdigest()

def verify(key, message, tag):
    if not isinstance(tag, str) or len(tag) != 64:       # full length only: a shortened tag is rejected
        return False
    return hmac.compare_digest(sign(key, message).encode(), tag.encode("utf-8"))
# several fields in one message: join them unambiguously first, e.g. json.dumps([a, b]) or a length before each field
''', '''
k = bytes(32); t = sign(k, b"m")
assert verify(k, b"m", t) and not verify(k, b"n", t) and not verify(k, b"m", t[:16]) and not verify(k, b"m", None) and not verify(k, b"m", "\\u00e9" * 64)
assert sign(b"Jefe", b"what do ya want for nothing?") == "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
''')

R["kdf"] = ("derive several keys from one strong master key (not from a password)", '''
import hashlib, hmac

def hkdf(ikm, salt=None, info=b"", length=32):           # RFC 5869 with SHA-256
    if length > 255 * 32: raise ValueError("length too large")
    prk = hmac.new(salt or bytes(32), ikm, hashlib.sha256).digest()
    out, block, i = b"", b"", 0
    while len(out) < length:
        i += 1; block = hmac.new(prk, block + info + bytes([i]), hashlib.sha256).digest(); out += block
    return out[:length]

# one label per purpose, never one key for two jobs:
# cookie_key = hkdf(master, info=b"myapp cookies v1"); link_key = hkdf(master, info=b"myapp links v1")
''', '''
assert hkdf(b"\\x0b" * 22, bytes(range(13)), bytes(range(0xf0, 0xfa)), 42).hex() == "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"
assert hkdf(b"m" * 32, info=b"a") != hkdf(b"m" * 32, info=b"b")
''')

R["token"] = ("make a session id, reset link, API key or any value an attacker must not guess", '''
import hashlib, hmac, secrets

def new_token():
    return secrets.token_urlsafe(32)                     # 256 bits, 43 characters from A-Z a-z 0-9 - _

def token_id(token):                                     # store this, not the token, in the database
    return hashlib.sha256(token.encode()).hexdigest()    # a plain hash is enough here: the token is already random

def same(a, b):
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
# digits only: "".join(secrets.choice("0123456789") for _ in range(6)); a number below n: secrets.randbelow(n)
''', '''
a = [new_token() for _ in range(200)]
assert len(set(a)) == 200 and all(len(t) == 43 for t in a) and same(a[0], a[0]) and not same(a[0], a[1]) and len(token_id(a[0])) == 64
''')

R["signed-value"] = ("hand a value to a client and recognise it later (cookie, link, stateless token)", '''
import base64, hashlib, hmac, json

def seal(key, data, expires):                            # data: anything json can write; expires: Unix time
    body = base64.urlsafe_b64encode(json.dumps([data, expires]).encode()).decode()
    return body + "." + hmac.new(key, body.encode(), hashlib.sha256).hexdigest()

def unseal(key, token, now):                             # the data, or None
    body, _, tag = token.rpartition(".") if isinstance(token, str) else ("", "", "")
    good = hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()
    if len(tag) != 64 or not hmac.compare_digest(good.encode(), tag.encode("utf-8")):
        return None                                      # check the tag before reading anything inside
    data, expires = json.loads(base64.urlsafe_b64decode(body))
    return data if now <= expires else None
# this hides nothing: the client can read the data. Secret contents need encryption (see: encrypt).
''', '''
k = bytes(range(32)); t = seal(k, {"user": "ann", "role": "member"}, 100)
assert unseal(k, t, 50) == {"user": "ann", "role": "member"} and unseal(k, t, 101) is None and unseal(bytes(32), t, 50) is None
assert unseal(k, t[:-1], 50) is None and unseal(k, "A" + t[1:], 50) is None and unseal(k, None, 50) is None and unseal(k, "", 50) is None
''')

R["checksum"] = ("detect accidental damage to a file or message (no attacker, nothing secret)", '''
import hashlib

def file_checksum(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()
# a checksum proves nothing about who wrote the data: anyone can recompute it. For that, use: mac.
''', '''
assert file_checksum(__file__) == hashlib.sha256(open(__file__, "rb").read()).hexdigest()
''')

STOP = '''Not in Python's standard library, and not to be written by hand: %s.
Stop and report: "needs a vetted library, to be installed by a person". Name the construction to use:
  %s
Do not build it from hashes or XOR, do not copy a cipher or signature algorithm into the project, and do not
invent a mode. Until the library is there, the honest result is the design plus "not implemented".'''
R["encrypt"] = ("keep data secret (files, fields, messages)", STOP % ("AES, ChaCha20, any cipher",
    "the `cryptography` package: AESGCM or ChaCha20Poly1305 (a new 12-byte random nonce per message, never reused with\n"
    "  the same key), or Fernet for a ready-made format; or PyNaCl: SecretBox. Always authenticated encryption."), None)
R["public-key"] = ("signatures or encryption with a key pair (Ed25519, RSA, ECDSA, X25519)", STOP % ("RSA, elliptic curves, any signature scheme",
    "the `cryptography` package: Ed25519PrivateKey.sign / verify for signatures, X25519 for key agreement; or PyNaCl:\n"
    "  SigningKey, SealedBox. For RSA only where a standard demands it: PSS for signatures, OAEP for encryption."), None)


def main(a):
    if a[:1] == ["list"]:
        for k, (line, _, test) in R.items(): print("%-13s %s%s" % (k, line, "" if test else "   [not in the standard library]"))
    elif len(a) == 2 and a[0] == "show" and a[1] in R:
        print("# %s: %s\n%s" % (a[1], R[a[1]][0], R[a[1]][1].strip("\n")))
    elif a == ["check"]:
        bad = 0
        for k, (_, code, test) in R.items():
            if not test: print("%-13s no code: needs a vetted library" % k); continue
            try: ns = {"__file__": __file__}; exec(code, ns); exec(test, ns); print("%-13s ok" % k)
            except Exception as e: bad += 1; print("%-13s FAILED %s: %s" % (k, type(e).__name__, e))
        print("%d recipes failed" % bad)
        return 1 if bad else 0
    else:
        print(__doc__.strip()); print("needs: " + ", ".join(R))
        return 0 if not a or a[0] in ("-h", "--help", "help") else 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
