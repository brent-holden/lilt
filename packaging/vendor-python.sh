#!/usr/bin/env bash
# Install Lilt's Python dependencies into a private directory for native
# RPM/DEB packages. The package launchers put this directory on PYTHONPATH.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/.." && pwd)"
dest="${1:-$root/dist/native-python}"

rm -rf "$dest"
mkdir -p "$dest"

# faster-whisper's onnxruntime dependency is only for its optional VAD path,
# which Lilt disables. Install the runtime pieces it actually uses.
python3 -m pip install --no-cache-dir --no-deps \
    --target "$dest" 'faster-whisper>=1.1,<2'
python3 -m pip install --no-cache-dir --target "$dest" \
    -r "$root/requirements-runtime.txt"

# Console scripts in a --target install have build-host shebangs; Lilt only
# needs the importable modules.
rm -rf "$dest/bin"
echo "Installed private Python runtime in $dest"