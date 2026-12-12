#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# portForwardClaim.sh: starts a kubectl port-forward only after checking that the host port is free and not registered to another app
# usage: portForwardClaim.sh NAMESPACE SERVICE REMOTE_PORT HOST_PORT [--dry-run]    (--dry-run runs every check and prints the command, but starts nothing)
# exit codes: 0 done, 2 wrong command line, 3 refused (port busy, registered to another app, or claimed), 4 kubectl or the register helper is missing, other numbers come from kubectl

umask 077   # every file and folder this script creates is private to you

usage() {   # prints the correct use and stops
  echo "usage: $(basename "$0") NAMESPACE SERVICE REMOTE_PORT HOST_PORT [--dry-run]" >&2   # the correct use
  exit 2   # exit code for a wrong command line
}

refuse() {   # prints why nothing was started and stops
  echo "REFUSED: $1" >&2   # the reason
  exit 3   # exit code for a refusal
}

DRY=0   # becomes 1 with --dry-run
ARGS=()   # the four positional arguments
for A in "$@"; do   # looks at every argument
  case "$A" in   # an option or a value
    --dry-run) DRY=1;;   # run the checks only
    -*) usage;;   # any other option is not allowed (there is no --force)
    *) ARGS+=("$A");;   # a positional value
  esac   # end of the argument check
done   # end of the argument loop
[ "${#ARGS[@]}" -eq 4 ] || usage   # exactly four values are needed
NS="${ARGS[0]}"; SVC="${ARGS[1]}"; RPORT="${ARGS[2]}"; HPORT="${ARGS[3]}"   # namespace, service, port inside the cluster, port on this machine

NAME_RE='^[a-z0-9]([-a-z0-9.]*[a-z0-9])?$'   # a Kubernetes name: lower-case letters, digits, dashes and dots
[[ "$NS" =~ $NAME_RE ]] && [ "${#NS}" -le 253 ] || refuse "the namespace '$NS' is not a valid Kubernetes name"   # no spaces, quotes or other tricks get through
[[ "$SVC" =~ $NAME_RE ]] && [ "${#SVC}" -le 253 ] || refuse "the service '$SVC' is not a valid Kubernetes name"   # same rule for the service
for P in "$RPORT" "$HPORT"; do   # checks both port numbers
  [[ "$P" =~ ^[0-9]{1,5}$ ]] && [ "$((10#$P))" -ge 1 ] && [ "$((10#$P))" -le 65535 ] || refuse "'$P' is not a port number from 1 to 65535"   # digits only, in range
done   # end of the port check
RPORT=$((10#$RPORT)); HPORT=$((10#$HPORT))   # removes leading zeros
[ "$HPORT" -ge 1024 ] || refuse "host ports below 1024 need admin rights; use 1024 or higher"   # a normal user cannot bind them anyway

SELF="$(readlink -f "$0")"   # full path of this script
REGPY="$(dirname "$SELF")/showPortsWidgetRegister.py"   # the helper that reads your port register
command -v python3 >/dev/null 2>&1 && [ -f "$REGPY" ] || { echo "The register helper is missing: $REGPY" >&2; exit 4; }   # the checks need it
command -v kubectl >/dev/null 2>&1 || { echo "kubectl is not installed or not in the path" >&2; exit 4; }   # nothing to start without it

MSG="$(python3 "$REGPY" --claim "$HPORT" "$NS" "$SVC" "$RPORT")"; RC=$?   # asks the register and the live ports
[ "$RC" -eq 0 ] || refuse "$MSG"   # any answer other than "free and allowed" stops here
echo "OK: $MSG"   # tells the user what was found

CMD=(kubectl port-forward -n "$NS" "svc/$SVC" "$HPORT:$RPORT" --address 127.0.0.1)   # the forward; the loopback address keeps it on this machine only
echo "Command: ${CMD[*]}"   # shows exactly what will run
if [ "$DRY" -eq 1 ]; then echo "Dry run: nothing was started."; exit 0; fi   # stops here in dry-run mode

CDIR="${XDG_RUNTIME_DIR:-/tmp}/showPortsWidget/claims"   # folder of the claim files; the runtime folder is emptied at every restart, so no stale claims survive a reboot
mkdir -p "$CDIR" && [ -O "$CDIR" ] || refuse "the claim folder $CDIR cannot be created or is not yours"   # it must be your own folder
CLAIM="$CDIR/$HPORT.claim"   # one claim file per host port
OWN=0   # becomes 1 when this script holds the claim

make_claim() {   # creates the claim file; fails when it already exists (noclobber), so two starts cannot both win
  ( set -C; printf '%s||%s/%s:%s|%s\n' "$$" "$NS" "$SVC" "$RPORT" "$HPORT" > "$CLAIM" ) 2>/dev/null   # fields: this script's PID, kubectl PID (empty yet), target, host port
}

if make_claim; then OWN=1   # the normal case: no claim exists
else   # a claim exists: is it alive or stale?
  OLD="$(cut -d'|' -f1 "$CLAIM" 2>/dev/null)"   # the PID that wrote it
  if [[ "$OLD" =~ ^[0-9]+$ ]] && kill -0 "$OLD" 2>/dev/null && tr '\0' ' ' < "/proc/$OLD/cmdline" 2>/dev/null | grep -q portForwardClaim; then   # that script is still running
    refuse "port $HPORT is already claimed by a running start (process $OLD)"   # a second start is not allowed
  fi   # end of the live check
  rm -f "$CLAIM"   # the old start is gone: removes its stale claim
  make_claim && OWN=1 || refuse "port $HPORT could not be claimed"   # tries once more
fi   # end of the claim creation

KPID=""   # PID of kubectl, known after the start
cleanup() {   # runs when the script ends for any reason
  [ -n "$KPID" ] && kill "$KPID" 2>/dev/null   # stops only the kubectl this script started, never a PID read from a file
  [ "$OWN" -eq 1 ] && rm -f "$CLAIM" "$CLAIM.tmp"   # gives the claim back
}
trap cleanup EXIT   # always clean up
trap 'exit 130' INT   # Ctrl+C ends the script (and so runs the cleanup)
trap 'exit 143' TERM   # a stop request ends the script the same way

"${CMD[@]}" &   # starts the forward in the background of this script
KPID=$!   # remembers its PID
printf '%s|%s|%s/%s:%s|%s\n' "$$" "$KPID" "$NS" "$SVC" "$RPORT" "$HPORT" > "$CLAIM.tmp" && mv -f "$CLAIM.tmp" "$CLAIM"   # the claim now also names the kubectl process

READY=0   # becomes 1 when the port listens
for I in $(seq 1 20); do   # waits up to 10 seconds
  sleep 0.5   # a short pause
  if ! kill -0 "$KPID" 2>/dev/null; then   # kubectl has already stopped
    wait "$KPID"; RC=$?; KPID=""   # collects its exit code
    echo "kubectl stopped before the forward was ready (exit code $RC). Does the service have a running pod?" >&2   # the usual reason
    [ "$RC" -ne 0 ] || RC=1   # a stop without success is an error
    exit "$RC"   # the cleanup removes the claim
  fi   # end of the early-stop check
  if ss -H -ltn 2>/dev/null | awk -v p=":$HPORT" '$4 ~ (p "$") {f=1} END{exit !f}'; then READY=1; break; fi   # the port listens now
done   # end of the waiting loop
if [ "$READY" -eq 1 ]; then echo "Forward is up: http://localhost:$HPORT   (press Ctrl+C to stop it)"   # success message
else echo "The forward is not listening yet after 10 seconds; still waiting (press Ctrl+C to stop)." >&2; fi   # slow start: keeps waiting

wait "$KPID"; RC=$?; KPID=""   # waits until kubectl ends or a signal arrives
echo "The forward ended (exit code $RC)."   # tells the user
exit "$RC"   # the cleanup removes the claim
