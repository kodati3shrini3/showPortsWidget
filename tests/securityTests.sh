#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# securityTests.sh: checks that the protections of showPortsWidget are still in place; it works only in a temporary folder
# usage: tests/securityTests.sh    (exit code 0 means every test passed)

set -u   # a variable that was never set is an error, not an empty text
ROOT="$(dirname "$(dirname "$(readlink -f "$0")")")"   # the folder of the tool, one level above this script
T="$(mktemp -d)" || exit 1   # a new empty folder for everything the tests create
trap 'rm -rf -- "${T:?}"' EXIT   # removes only that folder at the end
export HOME="$T/userDir" XDG_CONFIG_HOME="$T/userDir/.config" XDG_STATE_HOME="$T/userDir/.local/state" XDG_DATA_HOME="$T/userDir/.local/share" XDG_RUNTIME_DIR="$T/run"   # your real folders are never used
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$T/bin"; chmod 700 "$XDG_RUNTIME_DIR"   # the folders the tool expects
for C in systemctl docker kubectl gio zenity; do printf '#!/bin/bash\nexit 0\n' > "$T/bin/$C"; chmod +x "$T/bin/$C"; done   # harmless stand-ins, so the tests never touch real services
export PATH="$T/bin:$PATH"   # the stand-ins are found first
BAD=0   # number of failed tests

check() {   # $1 is the name of the test, the rest is the command that must succeed
  local NAME="$1"; shift   # keeps the name, the rest is the command
  if "$@" >/dev/null 2>&1; then echo "pass  $NAME"; else echo "FAIL  $NAME"; BAD=$((BAD + 1)); fi   # says what happened and counts failures
}   # end of check

py() { PYTHONDONTWRITEBYTECODE=1 python3 -c "import sys; sys.path.insert(0, sys.argv[1]); $1" "$ROOT"; }   # runs a short Python test against the program files

# --- input and network rules
check "web check follows no redirect" py 'import showPortsWidgetRegister as r; assert r.NoRedirect().redirect_request() is None'
check "probe path refuses spaces and queries" py 'import showPortsWidgetRegister as r; assert not r.PROBE_PATH.match("/a b") and not r.PROBE_PATH.match("/a?x=1") and r.PROBE_PATH.match("/health")'
check "probe never contacts a network address" py 'import showPortsWidgetRegister as r; assert r.probe_host({".".join(("192", "0", "2", "1"))}) is None'
check "no shell=True or os.system in Python" bash -c '! grep -nE "shell=True|os\.system" "$0"/*.py' "$ROOT"
check "no eval in shell scripts" bash -c '! grep -nE "(^|[;&|[:space:]])eval[[:space:]]" "$0"/*.sh' "$ROOT"

# --- private files
mkdir -p "$XDG_CONFIG_HOME/showPortsWidget"; chmod 775 "$XDG_CONFIG_HOME/showPortsWidget"   # a settings folder that others can open
timeout 60 "$ROOT/showPortsWidget.sh" --register-lint >/dev/null 2>&1   # any run of the tool must tighten it
check "settings folder is made private" test "$(stat -c %a "$XDG_CONFIG_HOME/showPortsWidget")" = 700
check "open-sections file is private" py 'import os,showPortsWidgetSections as s; p=os.environ["HOME"]+"/s.conf"; s.save_state({s.TABS[0]:{"x"}},p); assert os.stat(p).st_mode & 0o777 == 0o600'

# --- installers leave foreign files and links alone
APPS="$HOME/.local/share/applications"; mkdir -p "$APPS"; echo keep > "$T/victim"   # a file that must never change
ln -s "$T/victim" "$APPS/ShowPortsWidget.desktop"   # a link where the menu entry would go
"$ROOT/install.sh" --no-desktop >/dev/null 2>&1; "$ROOT/install.sh" --no-desktop --remove >/dev/null 2>&1   # install and remove
check "install.sh does not write through a link" test "$(cat "$T/victim")" = keep
check "install.sh does not remove a link it did not make" test -L "$APPS/ShowPortsWidget.desktop"
UNITS="$XDG_CONFIG_HOME/systemd/user"; mkdir -p "$UNITS"; ln -s "$T/victim" "$UNITS/showPortsWidgetWatch.service"   # a link where the service file would go
"$ROOT/installWatch.sh" >/dev/null 2>&1; "$ROOT/installWatch.sh" --remove >/dev/null 2>&1   # install and remove
check "installWatch.sh does not write through a link" test "$(cat "$T/victim")" = keep
check "installWatch.sh does not remove a link it did not make" test -L "$UNITS/showPortsWidgetWatch.service"

# --- build job
WF="$ROOT/.github/workflows/buildDeb.yml"   # the workflow file
if [ -f "$WF" ]; then   # an installed package has no workflow
  check "outside actions are pinned to a commit" bash -c '! grep -E "^[[:space:]-]*uses:" "$0" | grep -vE "@[0-9a-f]{40}([[:space:]]|$)"' "$WF"
  check "sign-in token is not saved" grep -q 'persist-credentials: false' "$WF"
  check "build job has a time limit" grep -q 'timeout-minutes:' "$WF"
fi   # end of the workflow tests

echo; if [ "$BAD" -eq 0 ]; then echo "all security tests passed"; else echo "$BAD security test(s) FAILED"; exit 1; fi   # the final answer
