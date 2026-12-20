#!/usr/bin/env bash
# Build the Lilt .deb into dist/.
#
# Native Python wheels must match the target distribution, so by default this
# re-runs itself in a clean Ubuntu 26.04 container when podman or docker is
# available. Set LILT_NATIVE_DEB=1 to build for the current host instead.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$here/src/lilt/__init__.py" | head -1)"
[ -n "$version" ] || { echo "could not read version" >&2; exit 1; }
revision="${DEB_REVISION:-1}"

if [[ "${LILT_NATIVE_DEB:-0}" != "1" ]]; then
    runner="$(command -v podman || command -v docker || true)"
    if [[ -n "$runner" ]]; then
        echo "==> Building in Ubuntu 26.04"
        exec "$runner" run --rm -v "$here":/src:Z -w /src \
            -e DEB_REVISION="$revision" -e LILT_NATIVE_DEB=1 \
            docker.io/library/ubuntu:26.04 bash -euo pipefail -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
    python3 python3-pip ca-certificates dpkg-dev \
    desktop-file-utils appstream >/dev/null
exec packaging/build-deb.sh'
    fi
    echo "warning: podman/docker not found; building for this host" >&2
fi

"$here/packaging/vendor-python.sh" "$here/dist/native-python"

root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
"$here/packaging/stage.sh" "$root"

rm -rf "$root/usr/share/licenses"
install -d "$root/usr/share/doc/lilt"
cat > "$root/usr/share/doc/lilt/copyright" <<'COPYRIGHT'
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Lilt
Source: https://github.com/brent-holden/lilt

Files: *
Copyright: 2026 Brent Holden
License: GPL-3.0-or-later
 On Debian systems, the full text of the GNU General Public License
 version 3 can be found in /usr/share/common-licenses/GPL-3.
COPYRIGHT
printf 'lilt (%s) unstable; urgency=medium\n\n  * Lilt %s; see https://github.com/brent-holden/lilt/releases\n\n -- Brent Holden <brent.holden@gmail.com>  %s\n' \
    "$version-$revision" "$version" "$(LC_ALL=C date -R)" \
    | gzip -9n > "$root/usr/share/doc/lilt/changelog.Debian.gz"
chmod 0644 "$root/usr/share/doc/lilt/"*

arch="$(dpkg --print-architecture)"
install -d "$root/DEBIAN"
size="$(du -sk --exclude=DEBIAN "$root" | cut -f1)"
sed -e "s/@VERSION@/$version-$revision/" \
    -e "s/@ARCH@/$arch/" \
    -e "s/@SIZE@/$size/" \
    "$here/packaging/deb/control.in" > "$root/DEBIAN/control"

mkdir -p "$here/dist"
out="$here/dist/lilt_${version}-${revision}_${arch}.deb"
dpkg-deb --build --root-owner-group -Zxz "$root" "$out" >/dev/null
echo "$out"