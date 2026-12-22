#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetWatch.sh: the quiet background check of showPortsWidget (no window)
# with --loop it stays running and does one check every 5 minutes; a systemd user service starts it and restarts it
# one run: adds new ports to your local register, looks for port conflicts and shows a desktop popup for each NEW conflict
# usage: showPortsWidgetWatch.sh [--loop|--test-notify]    (no option: one check; --test-notify only shows one harmless test popup)

set -u   # a variable that was never set is an error, not an empty text
umask 077   # every file this script creates is private to the user

SELF="$(readlink -f "$0")"   # the real path of this script, also when it was started through a link
ROOT="$(dirname "$SELF")"   # the folder of the tool
MAIN="$ROOT/showPortsWidget.sh"   # the collector that does the real work
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/showPortsWidget"   # the private folder for the log and the memory of the last check
LOG="$STATE_DIR/watch.log"   # what this script did, one line per event (private, never in the repository)
LAST="$STATE_DIR/lastConflicts"   # the conflicts that were already shown in a popup: one "port kind" per line
REG="${XDG_CONFIG_HOME:-$HOME/.config}/showPortsWidget/portsRegister.conf"   # your local register
LOCK="${XDG_RUNTIME_DIR:-/tmp}/showPortsWidget-watch.lock"   # a lock file, so that two runs never overlap
STATUS="$STATE_DIR/lastCheck"   # when the last check ran and how it ended: "seconds<TAB>success or failed", read by the window
LOG_MAX=500   # the log never grows beyond this many lines
LOG_KEEP=300   # when it does, only the newest lines are kept
POPUP_MAX=3   # at most this many popups per run; more conflicts are summed up in one more popup

mkdir -p -m 700 "$STATE_DIR" 2>/dev/null || exit 0   # a private folder; without it nothing can be remembered, so stop quietly
if [ ! -L "$STATE_DIR" ] && [ -O "$STATE_DIR" ]; then chmod 700 -- "$STATE_DIR" 2>/dev/null; fi   # only your own real folder (never a link) is made private to you, also when it already existed

clean() {   # makes a text safe for a log line or a popup: no markup characters, only printable characters, not too long
  printf '%s' "$*" | tr -d '<>&' | tr -cd '[:print:]' | cut -c1-200   # drops < > & and control characters, then cuts it at 200 characters
}   # end of clean

log() {   # appends one line with the time to the log
  printf '%s %s\n' "$(date '+%F %T')" "$(clean "$*")" >> "$LOG" 2>/dev/null   # the text is cleaned first, so the log can never hold control characters
  if [ "$(wc -l < "$LOG" 2>/dev/null || echo 0)" -gt "$LOG_MAX" ]; then   # the log became too long
    tail -n "$LOG_KEEP" "$LOG" > "$LOG.tmp" 2>/dev/null && mv -f "$LOG.tmp" "$LOG"   # keeps only the newest lines
  fi   # end of the length check
}   # end of log

record() {   # remembers the time and the result of this check for the window: $1 is success or failed
  printf '%s\t%s\n' "$(date +%s)" "$1" > "$STATUS.tmp" 2>/dev/null && mv -f "$STATUS.tmp" "$STATUS" 2>/dev/null   # temporary file first, then a rename, so the window never reads half a file
}   # end of record

ping_systemd() {   # tells systemd "I am still working"; without this sign for 60 seconds systemd kills and restarts the process
  [ -n "${NOTIFY_SOCKET:-}" ] && systemd-notify WATCHDOG=1 >/dev/null 2>&1   # only when systemd started us and listens
}   # end of ping_systemd

pause() {   # waits $1 seconds in small steps and pings systemd at every step
  local END=$((SECONDS + $1))   # the moment the waiting is over
  while [ "$SECONDS" -lt "$END" ]; do ping_systemd; sleep 5; done   # five seconds at a time, so a ping is never late
}   # end of pause

keep_running() {   # the loop mode: the process stays alive and runs one check after the other
  local CHILD   # the process number of the running check
  pause "${SPW_FIRST:-60}"   # the desktop gets one minute to start after the login
  while [ -x "$SELF" ]; do   # ends when the program was removed
    timeout 240 "$SELF" & CHILD=$!   # one check as its own fresh process, never longer than four minutes
    while kill -0 "$CHILD" 2>/dev/null; do ping_systemd; sleep 1; done   # waits for the check and keeps pinging
    wait "$CHILD" || record failed   # a check that was cut off or crashed is shown as failed
    pause "${SPW_INTERVAL:-300}"   # five minutes until the next check
  done   # end of the loop
}   # end of keep_running

notify() {   # shows one critical desktop popup: $1 is the headline, $2 the text; returns 0 only when the popup was sent
  command -v notify-send >/dev/null 2>&1 || { log "popup skipped: notify-send is not installed (Ubuntu: sudo apt install libnotify-bin)"; return 1; }   # without the program there is no popup
  if [ -z "${DBUS_SESSION_BUS_ADDRESS:-}" ] && [ -S "${XDG_RUNTIME_DIR:-/nonexistent}/bus" ]; then   # a service often does not know where the desktop message bus is
    export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"   # the normal place of the user's message bus
  fi   # end of the bus lookup
  timeout 10 notify-send --urgency=critical --app-name="showPortsWidget" -- "$(clean "$1")" "$(clean "$2")" >/dev/null 2>&1   # "--" ends the options, so a text that starts with a dash is still only text; critical stays until it is closed
}   # end of notify

if [ "${1:-}" = "--test-notify" ]; then   # the user wants to see whether popups work
  if notify "showPortsWidget test" "This is only a test. Nothing is wrong."; then echo "popup sent: did you see it?"; else echo "popup could not be sent (see the log: $LOG)"; exit 1; fi   # says what happened
  exit 0   # nothing else is done in test mode
fi   # end of the test mode

if [ "${1:-}" = "--loop" ]; then   # the background service asks for the loop mode
  keep_running; exit 0   # stays here until it is ended or the program is removed
fi   # end of the loop mode

exec 9> "$LOCK" || exit 0   # opens the lock file; without it this run stops quietly
flock -n 9 || exit 0   # another run is still working: this one stops, the next check will do the work

register_ports() {   # prints the port numbers of the local register, sorted and without duplicates
  [ -f "$REG" ] && awk -F'|' '$1 ~ /^[0-9]+$/ {print $1}' "$REG" | sort -u   # only lines whose first field is a number
}   # end of register_ports

BEFORE="$(register_ports)"   # the ports in the register before this run
SPW_AUTOADD=1 SPW_PROBE=1 timeout 100 "$MAIN" --rows >/dev/null 2>&1   # a normal reading of the ports; this also adds new ports to the register (with a backup) and probes the opted-in apps
AFTER="$(register_ports)"   # the ports in the register after this run
ADDED="$(comm -13 <(printf '%s\n' "$BEFORE") <(printf '%s\n' "$AFTER") | grep -E '^[0-9]+$')"   # ports that this run added
for P in $ADDED; do   # one log line per added port
  log "added to the local register: port $P"   # so you can see what changed while you were away
done   # end of the added ports

OUT="$(SPW_PROBE=reuse timeout 100 "$MAIN" --conflicts 2>/dev/null)"; RC=$?   # the conflicts; the probe result of the reading above is reused
if [ "$RC" -ne 0 ] && [ "$RC" -ne 3 ]; then   # 0 means no conflict, 3 means at least one; anything else is a failure
  log "conflict check failed (exit code $RC); nothing was changed"   # the memory of the last check stays as it is
  record failed   # the window shows that this check did not work
  exit 0   # try again at the next check
fi   # end of the failure check

touch "$LAST" 2>/dev/null   # makes sure the memory file exists
CUR="$(printf '%s\n' "$OUT" | awk -F'\t' 'NF >= 3 && $1 ~ /^[0-9]+$/ {print $1 " " $2}' | sort -u)"   # the conflicts now: "port kind"
PREV="$(sort -u "$LAST" 2>/dev/null)"   # the conflicts that were already shown
KEEP="$(comm -12 <(printf '%s\n' "$PREV") <(printf '%s\n' "$CUR") | grep -v '^$')"   # still present and already shown: no new popup
NEW="$(comm -13 <(printf '%s\n' "$PREV") <(printf '%s\n' "$CUR") | grep -v '^$')"   # present now and not shown yet
GONE="$(comm -23 <(printf '%s\n' "$PREV") <(printf '%s\n' "$CUR") | grep -v '^$')"   # shown before and gone now
while read -r KEY; do   # one log line per conflict that is over
  [ -n "$KEY" ] && log "conflict resolved: $KEY"   # so a returning conflict is warned about again
done <<< "$GONE"   # reads the list line by line

COUNT=0   # popups sent in this run
EXTRA=0   # new conflicts without their own popup
EXTRA_KEYS=""   # the "port kind" lines of those conflicts
SHOWN="$KEEP"   # the conflicts to remember after this run
while read -r KEY; do   # each new conflict
  [ -z "$KEY" ] && continue   # skips an empty line
  PORT="${KEY%% *}"; KIND="${KEY#* }"   # splits "port kind"
  TEXT="$(printf '%s\n' "$OUT" | awk -F'\t' -v p="$PORT" -v k="$KIND" '$1 == p && $2 == k {print $3; exit}')"   # the plain-words text of this conflict
  log "new conflict: port $PORT ($KIND): $TEXT"   # always written to the log
  if [ "$COUNT" -lt "$POPUP_MAX" ]; then   # still room for a popup
    if notify "Port conflict on port $PORT" "$TEXT"; then   # the popup was sent
      SHOWN="$(printf '%s\n%s\n' "$SHOWN" "$KEY")"   # remembered, so it is not shown again
    fi   # a failed popup is not remembered, so the next run tries again
    COUNT=$((COUNT + 1))   # counts the popup
  else   # too many conflicts for one run
    EXTRA=$((EXTRA + 1))   # counted for the summary popup
    EXTRA_KEYS="$(printf '%s\n%s\n' "$EXTRA_KEYS" "$KEY")"   # remembered below, but only when the summary popup was sent
  fi   # end of the popup limit
done <<< "$NEW"   # reads the list line by line
if [ "$EXTRA" -gt 0 ]; then   # some conflicts had no popup of their own
  if notify "More port conflicts" "$EXTRA more port conflicts. Open showPortsWidget to see them."; then   # one popup that sums them up
    SHOWN="$(printf '%s\n%s\n' "$SHOWN" "$EXTRA_KEYS")"   # now they count as shown
  fi   # a failed popup is tried again at the next run
fi   # end of the summary

printf '%s\n' "$SHOWN" | grep -v '^$' | sort -u > "$LAST.tmp" 2>/dev/null; mv -f "$LAST.tmp" "$LAST" 2>/dev/null   # writes the memory safely: temporary file first, then a rename
record success   # the window shows the time of this check
exit 0   # a normal end, also when conflicts exist: a conflict is not a failure of the check
