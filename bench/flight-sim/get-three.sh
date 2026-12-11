#!/bin/sh
# Fetch three.js from npm and lay it out the way the test expects:
#   <dir>/three.module.js  <dir>/three.core.js  <dir>/addons/
# Usage: ./get-three.sh [dir]     (default: ./three)
set -eu
VERSION="${THREE_VERSION:-0.187.0}"
OUT="${1:-three}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
( cd "$TMP" && npm pack "three@$VERSION" --silent >/dev/null && tar -xzf three-*.tgz )
cp "$TMP/package/build/three.module.js" "$TMP/package/build/three.core.js" "$TMP/package/LICENSE" "$OUT/"
rm -rf "$OUT/addons"
cp -R "$TMP/package/examples/jsm" "$OUT/addons"
echo "three.js $VERSION in $OUT"
