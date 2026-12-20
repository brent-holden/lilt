#!/usr/bin/env bash
# Build Lilt as a Flatpak and install it for the current user.
#
# Needs (once):
#   flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51
#
#   flatpak/build.sh            build + install
#   flatpak/build.sh --bundle   also write dist/lilt-<version>.flatpak
#   flatpak/build.sh --vendor   refresh the vendored Python wheels first
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(cd "$here/.." && pwd)"
state="$root/.flatpak-builder"
app="io.github.brent_holden.Lilt"
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/src/lilt/__init__.py" | head -1)"

if [[ "${1:-}" == "--vendor" ]] || [[ ! -d "$root/dist/flatpak-wheels" ]] \
    || [[ -z "$(ls -A "$root/dist/flatpak-wheels" 2>/dev/null)" ]]; then
    "$here/vendor-python.sh"
fi

cd "$here"
flatpak run org.flatpak.Builder \
    --user --install --force-clean \
    --state-dir="$state" \
    --repo="$state/repo" \
    "$state/build" \
    "$app.yml"

if [[ "${1:-}" == "--bundle" ]]; then
    mkdir -p "$root/dist"
    flatpak build-bundle \
        --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
        "$state/repo" "$root/dist/lilt-$version.flatpak" "$app"
    echo "Wrote $root/dist/lilt-$version.flatpak"
fi

echo
echo "Installed. Run it from the app grid, or:  flatpak run $app"