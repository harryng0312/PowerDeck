#!/bin/bash
# Build out/PowerDeck_ppt.zip for Decky's "Install Plugin from ZIP File".
# Needs Docker (ryzenadj must be a Linux x86_64 binary) and Node.js.
set -euo pipefail
cd "$(dirname "$0")"

git submodule update --init RyzenAdj

docker run --rm --platform linux/amd64 -v "$PWD:/src" -w /src debian:bookworm bash -c '
  set -e
  apt-get update -qq && apt-get install -y -qq cmake g++ make libpci-dev >/dev/null
  cmake -S RyzenAdj -B out/ryzenadj-build -DCMAKE_BUILD_TYPE=Release
  cmake --build out/ryzenadj-build -j"$(nproc)"'

npx --yes pnpm@10.11.0 install
npx --yes pnpm@10.11.0 build

rm -rf out/pkg out/PowerDeck_ppt.zip
P=out/pkg/PowerDeck
mkdir -p "$P/dist" "$P/RyzenAdj/build"
cp main.py plugin.json package.json VERSION LICENSE README.md ca-certificates.crt "$P/"
rsync -a --exclude=__pycache__ powerdeck "$P/"
cp dist/index.js dist/index.js.map "$P/dist/"
cp out/ryzenadj-build/ryzenadj "$P/RyzenAdj/build/"
(cd out/pkg && zip -qrX ../PowerDeck_ppt.zip PowerDeck)
echo "OK: out/PowerDeck_ppt.zip"
