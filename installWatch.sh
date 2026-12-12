#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# installWatch.sh: switches the quiet background check of showPortsWidget on or off (a systemd user timer, no admin rights needed)
# usage: installWatch.sh [--dry-run] [--remove]    (--dry-run only shows what would happen)

set -u   # a variable that was never set is an error, not an empty text
ROOT="$(dirname "$(readlink -f "$0")")"   # the folder of this tool, wherever it was cloned
WATCH="$ROOT/showPortsWidgetWatch.sh"   # the script the timer starts
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"   # where systemd looks for the units of one user
SERVICE="showPortsWidgetWatch.service"   # name of the service unit (one run of the check)
TIMER="showPortsWidgetWatch.timer"   # name of the timer unit (starts the service again and again)
BACKUPS="${XDG_STATE_HOME:-$HOME/.local/state}/showPortsWidget/unitBackups"   # where a different existing unit is saved before it is replaced
DRY=0; REMOVE=0   # option flags: dry run, removal mode
for A in "$@"; do   # reads the options one by one
  case "$A" in --dry-run) DRY=1;; --remove) REMOVE=1;; *) echo "unknown option: $A" >&2; exit 1;; esac   # sets a flag or stops on an unknown option
done   # end of the option loop

run() {   # runs a command, or only shows it in a dry run
  if [ "$DRY" = 1 ]; then echo "would run: $*"; else "$@"; fi   # a dry run changes nothing
}   # end of run

service_text() {   # prints the content of the service unit
  printf '[Unit]\nDescription=showPortsWidget quiet port check\nConditionPathExists=%s\n\n[Service]\nType=oneshot\nExecStart="%s"\nNice=10\nTimeoutStartSec=150\nNoNewPrivileges=yes\n' "$WATCH" "$WATCH"   # one run of the check, skipped quietly when the script is gone (for example after the package was removed), low priority, a time limit, and no way to gain extra rights
}   # end of service_text

timer_text() {   # prints the content of the timer unit
  printf '[Unit]\nDescription=showPortsWidget quiet port check (every 5 minutes)\n\n[Timer]\nOnActiveSec=1min\nOnUnitInactiveSec=5min\nAccuracySec=30s\n\n[Install]\nWantedBy=timers.target\n'   # first run one minute after the timer starts, then five minutes after each run ended
}   # end of timer_text

if ! command -v systemctl >/dev/null 2>&1 || ! systemctl --user show-environment >/dev/null 2>&1; then   # systemd must be there and must serve this user
  echo "skipped: no systemd user manager is available here (a graphical login session is needed)"; exit 0   # nothing is changed
fi   # end of the systemd check

if [ "$REMOVE" = 1 ]; then   # removal mode: only this tool's own units
  run systemctl --user disable --now "$TIMER" 2>/dev/null   # stops the timer and removes its start-up link
  for U in "$TIMER" "$SERVICE"; do   # each unit file of this tool
    if [ -f "$UNIT_DIR/$U" ]; then   # only when it exists
      echo "remove: $UNIT_DIR/$U"   # tells what is removed
      [ "$DRY" = 1 ] || { gio trash "$UNIT_DIR/$U" 2>/dev/null || rm -f "$UNIT_DIR/$U"; }   # moves it to the Trash, or deletes it when there is no Trash
    fi   # end of the exists check
  done   # end of the removal loop
  run systemctl --user daemon-reload   # tells systemd that the files are gone
  echo "done. Your register, your log and your notes were not touched."; exit 0   # finished
fi   # end of removal mode

case "$WATCH" in *[%$\"\\]*|*$'\n'*) echo "skipped: the folder path of this tool has a character that a systemd unit cannot hold safely (% \$ \" backslash or a line break). Move the tool to a plain path." >&2; exit 1;; esac   # such characters would change the meaning of the unit file
[ -x "$WATCH" ] || { echo "stopped: $WATCH is missing or not executable" >&2; exit 1; }   # the script must exist
command -v notify-send >/dev/null 2>&1 || echo "note: notify-send is not installed, so no popup can be shown (Ubuntu: sudo apt install libnotify-bin). Conflicts will still go to the log."   # a hint, not an error

[ "$DRY" = 1 ] && echo "DRY RUN: nothing will be changed"   # reminds that a dry run changes nothing
[ "$DRY" = 1 ] || mkdir -p "$UNIT_DIR"   # makes sure the unit folder exists
CHANGED=0   # becomes 1 when a unit file is written
for U in "$SERVICE" "$TIMER"; do   # each unit to create
  if [ "$U" = "$SERVICE" ]; then WANT="$(service_text)"; else WANT="$(timer_text)"; fi   # the wanted content of this unit
  T="$UNIT_DIR/$U"   # the target file
  if [ -f "$T" ] && [ "$WANT" = "$(cat "$T")" ]; then echo "unchanged: $T"; continue; fi   # already correct, nothing to do
  if [ -f "$T" ]; then   # a different unit exists
    echo "replace: $T (the old one is saved in $BACKUPS)"   # tells what happens
    [ "$DRY" = 1 ] || { mkdir -p "$BACKUPS"; cp "$T" "$BACKUPS/$U.$(date +%Y%m%d%H%M%S)"; }   # saves the old one first
  else echo "create: $T"; fi   # a new unit
  [ "$DRY" = 1 ] || { printf '%s\n' "$WANT" > "$T"; CHANGED=1; }   # writes the unit
done   # end of the unit loop
[ "$CHANGED" = 1 ] && run systemctl --user daemon-reload   # systemd reads the new files
run systemctl --user enable --now "$TIMER"   # starts the timer now and at every login
echo "done. The first check runs about one minute after the start. See what it does with: tail ~/.local/state/showPortsWidget/watch.log"   # tells where to look
