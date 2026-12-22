#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# buildDeb.sh: builds the installation package (a .deb file) of showPortsWidget from the committed files of this repository
# usage: packaging/buildDeb.sh    (the result is dist/showportswidget_<version>_all.deb with a .sha256 file next to it)

set -eu   # stops at the first error; a variable that was never set is an error
ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"   # the folder of the repository
PKG="showportswidget"   # the package name
VERSION="$(sed -n 's/^Version: //p' "$ROOT/packaging/control")"   # the version is written in one place only: the control file
OUT="$ROOT/dist"   # where the finished package goes (ignored by Git)
PROGRAMS="showPortsWidget.sh portForwardClaim.sh installWatch.sh showPortsWidgetWatch.sh showPortsWidgetDesktopIcon.sh"   # files that must be executable
MODULES="showPortsWidgetWindow.py showPortsWidgetK8s.py showPortsWidgetRegister.py showPortsWidgetSections.py showPortsWidgetTips.py showPortsWidgetUrls.py portsRegister.example.conf showPortsWidgetIcon.svg assets/logo.svg"   # files that are only read
DOCS="README.md NOTICE"   # files for the documentation folder

command -v dpkg-deb >/dev/null 2>&1 || { echo "stopped: dpkg-deb is not installed (Ubuntu: sudo apt install dpkg-dev)" >&2; exit 1; }   # the one tool that builds the package
[ -n "$VERSION" ] || { echo "stopped: no Version line in packaging/control" >&2; exit 1; }   # a package needs a version

for F in $PROGRAMS $MODULES $DOCS packaging/control packaging/copyright packaging/showportswidget-watch packaging/showportswidget.desktop; do   # every file that goes into the package
  git -C "$ROOT" ls-files --error-unmatch -- "$F" >/dev/null 2>&1 || { echo "stopped: $F is not tracked by Git, so it does not belong in the package" >&2; exit 1; }   # only files of the repository are packaged, never private extras
  git -C "$ROOT" diff --quiet HEAD -- "$F" || { echo "stopped: $F has changes that are not committed; commit first, so the package matches the repository" >&2; exit 1; }   # the package must equal the committed state
done   # end of the file check

STAGE="$(mktemp -d)"   # a new empty working folder
trap 'rm -rf "$STAGE"' EXIT   # removes only this working folder at the end, whatever happens
chmod 755 "$STAGE"   # mktemp makes a private folder; the top folder of the package must be readable by everyone
APP="$STAGE/usr/share/$PKG"   # where the program files go on the target system
install -d -m 755 "$APP/assets" "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/doc/$PKG" "$STAGE/usr/share/icons/hicolor/scalable/apps" "$STAGE/DEBIAN"   # the folder tree of the package

for F in $PROGRAMS; do install -m 755 "$ROOT/$F" "$APP/$F"; done   # the scripts, executable
for F in $MODULES; do install -m 644 "$ROOT/$F" "$APP/$F"; done   # the other files, read-only for everyone
ln -s "../share/$PKG/showPortsWidget.sh" "$STAGE/usr/bin/$PKG"   # the command "showportswidget" (a relative link, so it also works in an unpacked copy)
install -m 755 "$ROOT/packaging/showportswidget-watch" "$STAGE/usr/bin/showportswidget-watch"   # the command that switches the background check on and off
install -m 644 "$ROOT/packaging/showportswidget.desktop" "$STAGE/usr/share/applications/$PKG.desktop"   # the entry in the application menu
install -m 644 "$ROOT/showPortsWidgetIcon.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/$PKG.svg"   # the icon of that entry
for F in $DOCS; do install -m 644 "$ROOT/$F" "$STAGE/usr/share/doc/$PKG/$F"; done   # the README and the NOTICE
install -m 644 "$ROOT/packaging/copyright" "$STAGE/usr/share/doc/$PKG/copyright"   # the licence statement that Debian-style packages carry

EPOCH="$(git -C "$ROOT" log -1 --format=%ct)"   # the time of the last commit, so the same commit always gives the same package
find "$STAGE" -exec touch -h -d "@$EPOCH" {} +   # gives every file that time
SIZE="$(du -sk "$STAGE/usr" | cut -f1)"   # the installed size in KiB
sed "s/@SIZE@/$SIZE/" "$ROOT/packaging/control" > "$STAGE/DEBIAN/control"   # the control file with the real size
chmod 644 "$STAGE/DEBIAN/control"   # readable by everyone
(cd "$STAGE" && find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)   # a checksum list, so a damaged install can be found later
chmod 644 "$STAGE/DEBIAN/md5sums"   # readable by everyone

mkdir -p "$OUT"   # the output folder
DEB="$OUT/${PKG}_${VERSION}_all.deb"   # the name of the package file
dpkg-deb --root-owner-group --build "$STAGE" "$DEB" >/dev/null   # builds the package; every file belongs to root inside it
(cd "$OUT" && sha256sum "$(basename "$DEB")" > "$(basename "$DEB").sha256")   # the checksum file that users can check
echo "built: $DEB"   # tells where the package is
cat "$DEB.sha256"   # shows the checksum
