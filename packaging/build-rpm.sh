#!/usr/bin/env bash
# Build the Lilt .rpm into dist/.
#
# Needs: rpm-build, python3-pip, desktop-file-utils, libappstream-glib,
#        python3-gobject, gtk4, libadwaita, gstreamer1-plugins-good,
#        pipewire-pulseaudio
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$here/src/lilt/__init__.py" | head -1)"
[ -n "$version" ] || { echo "could not read version" >&2; exit 1; }

"$here/packaging/vendor-python.sh" "$here/dist/native-python"

top="$(mktemp -d)"
trap 'rm -rf "$top"' EXIT
rpmbuild -bb --quiet \
    --define "_topdir $top" \
    --define "lilt_version $version" \
    --define "lilt_src $here" \
    --define "lilt_date $(LC_ALL=C date '+%a %b %d %Y')" \
    "$here/packaging/lilt.spec"
mkdir -p "$here/dist"
find "$top/RPMS" -name '*.rpm' -exec cp {} "$here/dist/" \;
ls -1 "$here"/dist/lilt-"$version"-*.rpm