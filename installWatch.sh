#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# installWatch.sh: switches the quiet background check of showPortsWidget on or off (a systemd user service that stays running, no admin rights needed)
# usage: installWatch.sh [--dry-run] [--remove]    (--dry-run only shows what would happen)

set -u   # a variable that was never set is an error, not an empty text
ROOT="$(dirname "$(readlink -f "$0")")"   # the folder of this tool, wherever it was cloned
WATCH="$ROOT/showPortsWidgetWatch.sh"   # the script the service runs
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"   # where systemd looks for the units of one user
SERVICE="showPortsWidgetWatch.service"   # name of the service unit (the process that stays running)
TIMER="showPortsWidgetWatch.timer"   # the timer of earlier versions: only removed now
BACKUPS="${XDG_STATE_HOME:-$HOME/.local/state}/showPortsWidget/unitBackups"   # where a different existing unit is saved before it is replaced
DRY=0; REMOVE=0   # option flags: dry run, removal mode
for A in "$@"; do   # reads the options one by one
  case "$A" in --dry-run) DRY=1;; --remove) REMOVE=1;; *) echo "unknown option: $A" >&2; exit 1;; esac   # sets a flag or stops on an unknown option
done   # end of the option loop

run() {   # runs a command, or only shows it in a dry run
  if [ "$DRY" = 1 ]; then echo "would run: $*"; else "$@"; fi   # a dry run changes nothing
}   # end of run

service_text() {   # prints the content of the service unit
  printf '[Unit]\nDescription=showPortsWidget quiet port check\nConditionPathExists=%s\nStartLimitIntervalSec=0\n\n' "$WATCH"   # skipped quietly when the script is gone; restarts are never given up
  printf '[Service]\nType=simple\nExecStart="%s" --loop\nRestart=always\nRestartSec=5\n' "$WATCH"   # one process that stays running and is started again 5 seconds after it ends
  printf 'WatchdogSec=60\nWatchdogSignal=SIGKILL\nNotifyAccess=all\nTimeoutStopSec=15\nNice=10\nNoNewPrivileges=yes\n\n'   # a frozen process is killed and restarted; low priority; no way to gain extra rights
  printf '[Install]\nWantedBy=default.target\n'   # starts at every login
}   # end of service_text

drop_unit() {   # stops one unit of this tool and takes away its file, when the file exists
  local F="${UNIT_DIR:?}/${1:?}"   # the full path; the script stops if either part is empty
  [ -f "$F" ] || return 0   # nothing to do
  if [ -L "$F" ] || ! grep -q '^Description=showPortsWidget' -- "$F"; then echo "left alone (a link, or not created by this tool): $F"; return 0; fi   # never touches a foreign file
  run systemctl --user disable --now "$1" 2>/dev/null   # stops it and removes its start-up link
  echo "remove: $F (a copy is kept in $BACKUPS)"   # tells what happens
  [ "$DRY" = 1 ] || { mkdir -p "$BACKUPS" && mv -f -- "$F" "$BACKUPS/$1.removed.$(date +%Y%m%d%H%M%S)"; }   # moves the file aside instead of deleting it
}   # end of drop_unit

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user show-environment >/dev/null 2>&1; then   # systemd must be there and must serve this user
  echo "skipped: no systemd user manager is available here (a graphical login session is needed)"; exit 0   # nothing is changed
fi   # end of the systemd check

if [ "$REMOVE" = 1 ]; then   # removal mode: only this tool's own units
  drop_unit "$SERVICE"   # the background process
  drop_unit "$TIMER"   # the timer of earlier versions
  run systemctl --user daemon-reload   # tells systemd that the files are gone
  echo "done. Your register, your log and your notes were not touched."; exit 0   # finished
fi   # end of removal mode

case "$WATCH" in *[%$\"\\]*|*$'\n'*) echo "skipped: the folder path of this tool has a character that a systemd unit cannot hold safely (% \$ \" backslash or a line break). Move the tool to a plain path." >&2; exit 1;; esac   # such characters would change the meaning of the unit file
[ -x "$WATCH" ] || { echo "stopped: $WATCH is missing or not executable" >&2; exit 1; }   # the script must exist
command -v notify-send >/dev/null 2>&1 || echo "note: notify-send is not installed, so no popup can be shown (Ubuntu: sudo apt install libnotify-bin). Conflicts will still go to the log."   # a hint, not an error

[ "$DRY" = 1 ] && echo "DRY RUN: nothing will be changed"   # reminds that a dry run changes nothing
[ "$DRY" = 1 ] || mkdir -p "$UNIT_DIR"   # makes sure the unit folder exists
drop_unit "$TIMER"   # an earlier version used a timer: it is no longer needed
T="$UNIT_DIR/$SERVICE"   # the target file
if [ -L "$T" ] || { [ -f "$T" ] && ! grep -q '^Description=showPortsWidget' -- "$T"; }; then echo "stopped: $T is a link or was not created by this tool; nothing was written" >&2; exit 1; fi   # never writes through a link or over a foreign file
WANT="$(service_text)"   # the wanted content
if [ -f "$T" ] && [ "$WANT" = "$(cat "$T")" ]; then echo "unchanged: $T"; else   # already correct, or it has to be written
  if [ -f "$T" ]; then   # a different unit exists
    echo "replace: $T (the old one is saved in $BACKUPS)"   # tells what happens
    [ "$DRY" = 1 ] || { mkdir -p "$BACKUPS"; cp "$T" "$BACKUPS/$SERVICE.$(date +%Y%m%d%H%M%S)"; }   # saves the old one first
  else echo "create: $T"; fi   # a new unit
  [ "$DRY" = 1 ] || printf '%s\n' "$WANT" > "$T"   # writes the unit
fi   # end of the unit check
run systemctl --user daemon-reload   # systemd reads the new files
run systemctl --user enable "$SERVICE"   # starts it at every login
run systemctl --user restart "$SERVICE"   # starts it now, or starts it again with the new content
echo "done. The first check runs about one minute after the start. See what it does with: tail ~/.local/state/showPortsWidget/watch.log"   # tells where to look
