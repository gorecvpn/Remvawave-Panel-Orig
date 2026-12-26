#!/usr/bin/env python3
"""GorecVPN: flat VLESS outbound settings for Remnawave 3.4.11 XRAY_JSON subscriptions.

Rewrites the VLESS branch of buildProtocolSettings in the bundled backend files
/opt/app/dist/{app,processors,scheduler}.js of the image remnawave/backend:3.4.11:

    settings: { vnext: [ { address, port, users: [ { id, encryption, flow } ] } ] }
 -> settings: { address, port, id, encryption, flow }

Usage:
    python3 apply.py <dir-with-stock-bundles> <output-dir>

The stock bundles must be copied from the image itself, e.g.:
    cid=$(docker create remnawave/backend:3.4.11)
    mkdir -p stock-dist
    for f in app.js processors.js scheduler.js; do docker cp "$cid:/opt/app/dist/$f" stock-dist/; done
    docker rm "$cid"

The script refuses to write anything unless every bundle contains the original
snippet exactly once and the result is byte-identical to the files running on
the GorecVPN panel (checked by SHA-256).
"""
import hashlib
import os
import sys

FILES = ("app.js", "processors.js", "scheduler.js")

OLD = (
    'case"vless":return{vnext:[{address:(t=e).address,port:t.port,'
    'users:[{id:t.protocolOptions.id,encryption:t.protocolOptions.encryption||"none",'
    'flow:t.protocolOptions.flow}]}]};'
)
NEW = (
    'case"vless":return{address:(t=e).address,port:t.port,id:t.protocolOptions.id,'
    'encryption:t.protocolOptions.encryption||"none",flow:t.protocolOptions.flow};'
)

STOCK_SHA256 = {
    "app.js": "d178d4702f1943ab5ac9a9db442807c35427ddc4edb759b6f39b47b18110fc45",
    "processors.js": "0f91589eb2962816c91cc7d339d5cff699dd6b6ee04a543eeafb067286be55fa",
    "scheduler.js": "6e14d763c58570f9bb960f0376b755fd48f87282fdbdea9103d3617a737d0074",
}
PATCHED_SHA256 = {
    "app.js": "64e8dc10c10ae51244c41f130029dac0d129fa36999df2a9a83c90a08631badf",
    "processors.js": "abb3d08a2882b0817f8f1856eda2202cca9705a308b5c4a4ca8d025536c29a91",
    "scheduler.js": "1588cb16109216ba0ddf0ccbe52e9027b58602739ccaed728b57195bee0765be",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src, dst = sys.argv[1], sys.argv[2]
    results = {}
    for name in FILES:
        raw = open(os.path.join(src, name), "rb").read()
        digest = sha256(raw)
        if digest == PATCHED_SHA256[name]:
            print(f"{name}: already patched")
            results[name] = raw
            continue
        if digest != STOCK_SHA256[name]:
            print(f"{name}: unexpected input SHA-256 {digest}; this is not the stock 3.4.11 bundle", file=sys.stderr)
            return 1
        text = raw.decode("utf-8")
        count = text.count(OLD)
        if count != 1:
            print(f"{name}: expected 1 occurrence of the VLESS snippet, found {count}", file=sys.stderr)
            return 1
        patched = text.replace(OLD, NEW).encode("utf-8")
        if b"vnext" in patched:
            print(f"{name}: 'vnext' still present after patching", file=sys.stderr)
            return 1
        out_digest = sha256(patched)
        if out_digest != PATCHED_SHA256[name]:
            print(f"{name}: patched SHA-256 {out_digest} does not match the expected one", file=sys.stderr)
            return 1
        results[name] = patched

    os.makedirs(dst, exist_ok=True)
    for name, data in results.items():
        path = os.path.join(dst, name)
        with open(path, "wb") as fh:
            fh.write(data)
        os.chmod(path, 0o644)
        print(f"{name}: written {path} sha256={sha256(data)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
