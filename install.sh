#!/usr/bin/env bash
# Install Lilt for the current user: a `lilt` command, an app-menu launcher,
# and the icon. Re-run any time; --uninstall removes them.
set -euo pipefail

APP_ID="io.github.brent_holden.Lilt"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$HOME/.local/bin/lilt"
DESKTOP="$HOME/.local/share/applications/$APP_ID.desktop"
METAINFO="$HOME/.local/share/metainfo/$APP_ID.metainfo.xml"
ICON="$HOME/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg"
VENV="$REPO_DIR/.venv"

# A stale icon-theme.cache keeps pointing GTK at a removed or replaced icon.
refresh_icon_cache() {
    if command -v gtk4-update-icon-cache >/dev/null; then
        gtk4-update-icon-cache -q -t -f "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
    else
        gtk-update-icon-cache -q -t -f "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
    fi
}

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -f "$BIN" "$DESKTOP" "$METAINFO" "$ICON"
    update-desktop-database -q "$HOME/.local/share/applications" 2>/dev/null || true
    refresh_icon_cache
    echo "Removed Lilt's launcher, desktop entry, metadata, and icon."
    echo "The Python environment and downloaded models were left in place."
    exit 0
fi

command -v uv >/dev/null || {
    echo "error: uv is required to install Lilt's Python dependencies" >&2
    echo "       https://docs.astral.sh/uv/" >&2
    exit 1
}
command -v pactl >/dev/null || {
    echo "error: pactl not found (sudo dnf install pipewire-pulseaudio)" >&2
    exit 1
}
python3 -c "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')" 2>/dev/null || {
    echo "error: GTK4/libadwaita Python bindings missing" >&2
    echo "       sudo dnf install python3-gobject gtk4 libadwaita" >&2
    exit 1
}

uv venv --system-site-packages --allow-existing "$VENV"
uv pip install --python "$VENV/bin/python" \
    --overrides "$REPO_DIR/requirements-overrides.txt" \
    --editable "$REPO_DIR"

install -d "$(dirname "$BIN")" "$(dirname "$DESKTOP")" \
    "$(dirname "$METAINFO")" "$(dirname "$ICON")"
ln -sfn "$VENV/bin/lilt" "$BIN"
sed "s|@EXEC@|$BIN|" "$REPO_DIR/data/$APP_ID.desktop" > "$DESKTOP"
install -m 0644 "$REPO_DIR/data/$APP_ID.metainfo.xml" "$METAINFO"
install -m 0644 "$REPO_DIR/data/icons/$APP_ID.svg" "$ICON"
chmod 0644 "$DESKTOP"
update-desktop-database -q "$(dirname "$DESKTOP")" 2>/dev/null || true
refresh_icon_cache

echo
echo "Installed Lilt:"
echo "  $BIN -> $VENV/bin/lilt"
echo "  $DESKTOP"
echo "Launch 'Lilt' from the app grid, or run: lilt"