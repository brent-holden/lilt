#!/usr/bin/env bash
# Install Lilt's files into a root tree, as a system package lays them out.
# Shared by the RPM and DEB builds.
#
#   packaging/stage.sh DESTDIR
#
#   /usr/bin/lilt                         launcher
#   /usr/share/lilt/lilt/                 the Python package
#   /usr/lib/lilt/python/                 private Python dependencies
#   /usr/share/applications, metainfo, icons, license, README
set -euo pipefail

dest="${1:?usage: stage.sh DESTDIR}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
id=io.github.brent_holden.Lilt
python_dir="${LILT_PYTHON_DIR:-$here/dist/native-python}"

if [[ ! -d "$python_dir" ]]; then
    echo "error: $python_dir is missing; run packaging/vendor-python.sh first" >&2
    exit 1
fi

install -d "$dest/usr/share/lilt/lilt" "$dest/usr/lib/lilt"
install -m 0644 "$here"/src/lilt/*.py "$dest/usr/share/lilt/lilt/"
find "$dest/usr/share/lilt" -name __pycache__ -type d -prune -exec rm -rf {} +
cp -a "$python_dir" "$dest/usr/lib/lilt/python"

install -Dm755 "$here/packaging/lilt-launcher" "$dest/usr/bin/lilt"
install -Dm644 "$here/data/$id.metainfo.xml" \
    "$dest/usr/share/metainfo/$id.metainfo.xml"
install -Dm644 "$here/data/icons/$id.svg" \
    "$dest/usr/share/icons/hicolor/scalable/apps/$id.svg"
install -Dm644 "$here/LICENSE" "$dest/usr/share/licenses/lilt/LICENSE"
install -Dm644 "$here/README.md" "$dest/usr/share/doc/lilt/README.md"
install -d "$dest/usr/share/applications"
sed 's|@EXEC@|lilt|' "$here/data/$id.desktop" \
    > "$dest/usr/share/applications/$id.desktop"
chmod 0644 "$dest/usr/share/applications/$id.desktop"