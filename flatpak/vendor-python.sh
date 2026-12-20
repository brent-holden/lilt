#!/usr/bin/env bash
# Download the Python wheels used by the Flatpak, using the GNOME 51 runtime's
# own Python so the native wheels match the sandbox.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/.." && pwd)"
wheels="$root/dist/flatpak-wheels"

rm -rf "$wheels"
mkdir -p "$wheels"

flatpak run --user --share=network --filesystem="$root" \
    --command=sh org.gnome.Sdk//51 -c "
set -e
python3 -m pip download --only-binary=:all: --no-deps \
    --dest '$wheels' 'faster-whisper>=1.1,<2'
python3 -m pip download --only-binary=:all: \
    --dest '$wheels' -r '$root/requirements-runtime.txt'
"

echo "Vendored Python wheels in $wheels"