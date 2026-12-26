#!/usr/bin/env bash
# GorecVPN: build the custom Sessions Explorer frontend for Remnawave 3.4.11.
#
# Usage:
#   ./apply.sh <output-dir> [work-dir]
#
# Result: <output-dir> contains the built frontend, ready to be mounted as
#   ./frontend-custom-3.4.11:/opt/app/frontend:ro
#
# Requirements: git, node >= 22, npm. The backend image remnawave/backend:3.4.11
# must be available locally (docker) OR a directory with the stock frontend of
# that image must be given in STOCK_FRONTEND (needed for the editor assets that
# the frontend build does not produce itself).
set -euo pipefail

OUT=${1:?usage: apply.sh <output-dir> [work-dir]}
WORK=${2:-$(mktemp -d)}
HERE=$(cd "$(dirname "$0")" && pwd)
TAG=3.4.11
IMAGE=remnawave/backend:3.4.11
EXTRA_ASSETS=(main.wasm wasm_exec.js xray.schema.json xray.schema.cn.json mihomo.schema.json singbox.schema.json)

SRC="$WORK/frontend-src"
if [ ! -d "$SRC/.git" ]; then
  git clone --quiet --depth 1 --branch "$TAG" https://github.com/remnawave/frontend.git "$SRC"
fi
cd "$SRC"
if [ "$(git describe --tags --exact-match 2>/dev/null || true)" != "$TAG" ]; then
  echo "Source checkout is not tag $TAG" >&2
  exit 1
fi
git checkout --quiet -- .
git apply --check "$HERE/sessions-explorer.patch"
git apply "$HERE/sessions-explorer.patch"

npm ci --no-audit --no-fund
npm run start:build   # tsc && vite build, output: dist/

# Editor assets (wasm + schemas) live in the image frontend but are not part of dist/.
STOCK=${STOCK_FRONTEND:-}
if [ -z "$STOCK" ]; then
  STOCK="$WORK/stock-frontend"
  rm -rf "$STOCK"; mkdir -p "$STOCK"
  cid=$(docker create "$IMAGE")
  docker cp "$cid:/opt/app/frontend" "$STOCK/frontend"
  docker rm "$cid" >/dev/null
  STOCK="$STOCK/frontend"
fi

rm -rf "$OUT"; mkdir -p "$OUT"
cp -a dist/. "$OUT/"
for a in "${EXTRA_ASSETS[@]}"; do
  cp -a "$STOCK/assets/$a" "$OUT/assets/$a"
done

echo "Built custom frontend in $OUT"
grep -l "only-over-device-limit" "$OUT"/assets/index-*.js >/dev/null && echo "Sessions Explorer patch present in bundle"
