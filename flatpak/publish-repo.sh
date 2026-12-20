#!/usr/bin/env bash
# Publish Lilt to its own Flatpak repository on GitHub Pages
# (https://brent-holden.github.io/lilt/), so installs update with
# `flatpak update` and GNOME Software.
#
#   flatpak/publish-repo.sh     build, sign, add to the repository, push gh-pages
#
# Signing key: a dedicated, passphrase-less GPG key in
# ~/.local/share/lilt-release/gnupg (override with LILT_GNUPGHOME). Back that
# directory up; installs only accept updates signed with it.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$here/.."

APP=io.github.brent_holden.Lilt
URL=https://brent-holden.github.io/lilt
export GNUPGHOME="${LILT_GNUPGHOME:-$HOME/.local/share/lilt-release/gnupg}"
KEY=$(gpg --list-secret-keys --with-colons 2>/dev/null | awk -F: '/^fpr/{print $10; exit}')
[ -n "$KEY" ] || { echo "no signing key in $GNUPGHOME" >&2; exit 1; }
state=.flatpak-builder

if [[ ! -d dist/flatpak-wheels ]] || [[ -z "$(ls -A dist/flatpak-wheels 2>/dev/null)" ]]; then
    flatpak/vendor-python.sh
fi

echo "==> Building"
flatpak run org.flatpak.Builder --user --force-clean --state-dir="$state" \
    --repo="$state/repo" "$state/build" "flatpak/$APP.yml"
VERSION=$(grep -o '<release version="[^"]*"' \
    "$state/build/files/share/metainfo/$APP.metainfo.xml" | head -1 | cut -d'"' -f2)

PAGES=$state/pages
if [ ! -d "$PAGES/.git" ]; then
    rm -rf "$PAGES"
    if git ls-remote --exit-code origin gh-pages >/dev/null 2>&1; then
        git clone --quiet --branch gh-pages --single-branch --depth 1 \
            "$(git remote get-url origin)" "$PAGES"
    else
        mkdir -p "$PAGES" && git -C "$PAGES" init --quiet -b gh-pages
        git -C "$PAGES" remote add origin "$(git remote get-url origin)"
    fi
fi
git -C "$PAGES" config user.name "$(git config user.name)"
git -C "$PAGES" config user.email "$(git config user.email)"
[ -d "$PAGES/repo" ] || ostree init --mode=archive-z2 --repo="$PAGES/repo"

echo "==> Adding $APP ${VERSION:-?} to the repository"
flatpak build-commit-from --gpg-sign="$KEY" --src-repo="$state/repo" \
    --subject="Lilt ${VERSION:-build}" "$PAGES/repo" "app/$APP/x86_64/master"
flatpak build-update-repo --gpg-sign="$KEY" --generate-static-deltas \
    --prune --prune-depth=3 --title="Lilt" \
    --homepage=https://github.com/brent-holden/lilt \
    --default-branch=master "$PAGES/repo"

KEYDATA=$(gpg --export "$KEY" | base64 -w0)
cat > "$PAGES/lilt.flatpakrepo" <<REPO
[Flatpak Repo]
Title=Lilt
Url=$URL/repo/
Homepage=https://github.com/brent-holden/lilt
Comment=Live translation for everything you hear
DefaultBranch=master
GPGKey=$KEYDATA
REPO
cat > "$PAGES/lilt.flatpakref" <<REF
[Flatpak Ref]
Name=$APP
Branch=master
Title=Lilt
Url=$URL/repo/
SuggestRemoteName=lilt
Homepage=https://github.com/brent-holden/lilt
RuntimeRepo=https://dl.flathub.org/repo/flathub.flatpakrepo
IsRuntime=false
GPGKey=$KEYDATA
REF
cp "$PWD/site/index.html" "$PAGES/index.html"
touch "$PAGES/.nojekyll"

echo "==> Pushing gh-pages"
git -C "$PAGES" checkout --quiet --orphan gh-pages-new
git -C "$PAGES" add -A
git -C "$PAGES" commit --quiet -m "Flatpak repository: Lilt ${VERSION:-build}"
git -C "$PAGES" branch --quiet -M gh-pages
git -C "$PAGES" push --quiet --force origin gh-pages
echo "Published ${VERSION:-build} to $URL/repo/"