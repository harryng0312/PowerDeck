#!/bin/bash
# Build out/PowerDeck_<version>_EX.zip for Decky's "Install Plugin from ZIP File".
# Needs git, python3 and Podman or Docker. Node.js is used when present,
# otherwise the frontend is built in a container too.
set -euo pipefail
cd "$(dirname "$0")"

# Podman first: it ships with Bazzite and needs neither a daemon nor root.
ENGINE="$(command -v podman || command -v docker || true)"
[ -n "$ENGINE" ] || { echo "ERROR: Podman or Docker is required" >&2; exit 1; }
command -v python3 >/dev/null || { echo "ERROR: python3 is required" >&2; exit 1; }

# label=disable: SELinux hosts otherwise refuse access to the mounted folder.
in_container() {
    "$ENGINE" run --rm --platform linux/amd64 --security-opt label=disable \
        -v "$PWD:/src" -w /src "$@"
}

git submodule update --init RyzenAdj

# ryzenadj must be a Linux x86_64 binary, whatever this machine is.
in_container docker.io/library/debian:bookworm bash -c '
  set -e
  apt-get update -qq && apt-get install -y -qq cmake g++ make pkg-config libpci-dev >/dev/null
  cmake -S RyzenAdj -B out/ryzenadj-build -DCMAKE_BUILD_TYPE=Release
  cmake --build out/ryzenadj-build -j"$(nproc)"'

FRONTEND='npx --yes pnpm@10.11.0 install && npx --yes pnpm@10.11.0 build'
if command -v npx >/dev/null; then
    bash -c "$FRONTEND"
else
    in_container -e CI=true docker.io/library/node:22-bookworm bash -c "$FRONTEND"
fi

NAME="PowerDeck_$(tr -d '\n\r' < VERSION)"
rm -rf out/pkg out/PowerDeck_*.zip
P=out/pkg/PowerDeck
mkdir -p "$P/dist" "$P/RyzenAdj/build"
cp main.py plugin.json package.json VERSION LICENSE README.md ca-certificates.crt "$P/"
cp -R powerdeck "$P/"
find "$P" -name __pycache__ -type d -prune -exec rm -rf {} +
cp dist/index.js dist/index.js.map "$P/dist/"
cp out/ryzenadj-build/ryzenadj "$P/RyzenAdj/build/"
python3 -c 'import shutil, sys; shutil.make_archive(sys.argv[1], "zip", "out/pkg", "PowerDeck")' "out/$NAME"
echo "OK: out/$NAME.zip"
