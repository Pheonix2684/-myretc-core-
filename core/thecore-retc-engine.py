#!/usr/bin/env python3
import argparse, base64, hashlib, hmac, json, secrets, sys, time
from pathlib import Path

IT = 390_000

def dk(p, s):
    m = hashlib.pbkdf2_hmac("sha256", p.encode("utf-8"), s, IT, dklen=64)
    return m[:32], m[32:]

def ks(k, n, l):
    out = bytearray()
    i = 0
    while len(out) < l:
        out.extend(hmac.new(k, n + i.to_bytes(8, "big"), hashlib.sha256).digest())
        i += 1
    return bytes(out[:l])

def enc(data, p):
    s = secrets.token_bytes(16)
    n = secrets.token_bytes(16)
    ek, mk = dk(p, s)
    ct = bytes(a ^ b for a, b in zip(data, ks(ek, n, len(data))))
    tag = hmac.new(mk, s + n + ct, hashlib.sha256).digest()
    return {"app": "My+ReTRACE=VAULT", "v": 1, "utc": time.time(), "s": base64.b64encode(s).decode(), "n": base64.b64encode(n).decode(), "t": base64.b64encode(tag).decode(), "p": base64.b64encode(ct).decode()}

def dec(env, p):
    s = base64.b64decode(env["s"])
    n = base64.b64decode(env["n"])
    tag = base64.b64decode(env["t"])
    ct = base64.b64decode(env["p"])
    ek, mk = dk(p, s)
    if not hmac.compare_digest(tag, hmac.new(mk, s + n + ct, hashlib.sha256).digest()):
        raise ValueError("Wrong passphrase or tampered file")
    return bytes(a ^ b for a, b in zip(ct, ks(ek, n, len(ct))))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["encrypt", "decrypt"])
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--passphrase", required=True)
    a = ap.parse_args()
    inp = Path(a.inp)
    out = Path(a.out)
    if not inp.exists():
        print(f"Missing file: {inp}", file=sys.stderr)
        sys.exit(2)
    try:
        if a.cmd == "encrypt":
            out.write_text(json.dumps(enc(inp.read_bytes(), a.passphrase), indent=2), encoding="utf-8")
        else:
            out.write_bytes(dec(json.loads(inp.read_text(encoding="utf-8")), a.passphrase))
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
