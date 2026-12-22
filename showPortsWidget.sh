#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidget.sh: lists every port this machine listens on, who can reach it, which program owns it and what it is for (read-only)
# usage: showPortsWidget.sh [--text | --urls | --register-lint | --conflicts]    (--text prints the tables in the terminal instead of opening a window and ends with exit code 3 when a port conflict exists; --urls prints only the web addresses; --register-lint checks your port register file; --conflicts prints only the port conflicts, exit code 3 when there is one)

CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/showPortsWidget"   # the settings folder: port register, private words, open sections
if [ -d "$CONF_DIR" ] && [ ! -L "$CONF_DIR" ] && [ -O "$CONF_DIR" ]; then chmod 700 -- "$CONF_DIR" 2>/dev/null; fi   # only your own real folder (never a link) is made private to you

for TOOL in ss awk sort; do   # checks every tool this widget needs
  if ! command -v "$TOOL" >/dev/null 2>&1; then   # a tool is missing
    MSG="Ports widget needs the program '$TOOL'. On Ubuntu: sudo apt install iproute2 (ss), gawk (awk), coreutils (sort)"   # what to install
    echo "$MSG" >&2   # prints the message in the terminal
    command -v zenity >/dev/null 2>&1 && zenity --error --title="Ports widget" --text="$MSG" 2>/dev/null   # also shows a window when possible
    exit 1   # stops here
  fi   # end of the missing-tool case
done   # end of the tool check

declare -A KNOWN=(   # well-known port -> usual purpose, used when no better source knows the port
  [22]="usually: SSH remote login"   # secure shell
  [53]="usually: DNS name lookup (systemd-resolved)"   # name resolver on this machine
  [546]="usually: DHCPv6 client (network address)"   # IPv6 address assignment
  [631]="usually: CUPS printing"   # print service
  [3350]="usually: Remote Desktop session manager (xrdp)"   # remote desktop helper
  [3389]="usually: Remote Desktop (RDP)"   # remote desktop
  [5353]="usually: mDNS device discovery"   # Bonjour / Avahi
  [6443]="usually: Kubernetes API (k3s)"   # cluster API
  [10250]="usually: Kubelet (k3s)"   # node agent of Kubernetes
  [41641]="usually: Tailscale VPN"   # Tailscale peer traffic
)

declare -A DOCKER   # host port -> name of the Docker container that publishes it
if command -v docker >/dev/null 2>&1 && timeout 5 docker ps >/dev/null 2>&1; then   # only when Docker is installed and running
  while IFS='|' read -r CNAME CPORTS; do   # one line per running container
    for HP in $(echo "$CPORTS" | grep -oE ':[0-9]+->' | tr -d ':>-' | sort -u); do DOCKER[$HP]="$CNAME"; done   # remembers each published host port
  done < <(timeout 5 docker ps --format '{{.Names}}|{{.Ports}}')   # container names with their port mappings
fi   # end of the Docker lookup

declare -A K8S   # host port -> Kubernetes service that exposes it
if command -v kubectl >/dev/null 2>&1 && timeout 6 kubectl --request-timeout=4s get nodes >/dev/null 2>&1; then   # only when Kubernetes answers
  while read -r SVC STYPE SPORTS; do   # one line per service: namespace/name type port,nodePort ...
    for PP in $SPORTS; do   # one pass per port of the service
      P="${PP%,*}"; NP="${PP#*,}"   # splits "port,nodePort"
      [ "$STYPE" = LoadBalancer ] && [ -n "$P" ] && K8S[$P]="Kubernetes service $SVC"   # LoadBalancer services listen on the host at the service port
      [ -n "$NP" ] && K8S[$NP]="Kubernetes service $SVC (NodePort)"   # NodePort services listen on the node port
    done   # end of the port loop
  done < <(kubectl --request-timeout=4s get svc -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name} {.spec.type} {range .spec.ports[*]}{.port},{.nodePort} {end}{"\n"}{end}' 2>/dev/null)   # lists all services with their ports
fi   # end of the Kubernetes lookup

declare -A LOCAL_PURPOSE   # port -> purpose written by the owner of this machine
LOCALCONF="${XDG_CONFIG_HOME:-$HOME/.config}/showPortsWidget/knownPorts.conf"   # optional local list, never part of the repository
CLAIMS="${XDG_RUNTIME_DIR:-/tmp}/showPortsWidget/claims"   # folder where portForwardClaim.sh keeps one small claim file per running forward
if [ -r "$LOCALCONF" ]; then while IFS='|' read -r LP LT; do [[ "$LP" =~ ^[0-9]+$ ]] && LOCAL_PURPOSE[$LP]="$LT"; done < "$LOCALCONF"; fi   # loads lines of the form port|purpose and ignores comments and blank lines

collect_rows() {   # prints one tab-separated line per listening socket: port, protocol, reachable from, program, purpose, address (IPv4 and IPv6 sockets of one port are separate lines)
  ss -H -lntup 2>/dev/null | while read -r NETID STATE RQ SQ LOCAL PEER PROC; do   # one pass per listening socket
    PORT="${LOCAL##*:}"; A="${LOCAL%:*}"; IFACE=""   # port number, address part, network interface name
    case "$A" in *%*) IFACE="${A#*%}"; A="${A%%\%*}";; esac   # splits an address like 127.0.0.53%lo into address and interface
    case "$A" in   # works out who can reach this port
      127.*|\[::1\]) SC="this machine only";;   # loopback addresses
      \*|0.0.0.0|\[::\]) SC="all networks";;   # wildcard addresses
      224.*|\[ff*) SC="local network discovery (multicast)";;   # multicast addresses
      \[fe80*) SC="local link only";;   # IPv6 link-local addresses
      *) SC="$A";;   # any other specific address is shown as it is
    esac   # end of the address check
    { [ "$IFACE" = tailscale0 ] || [[ "$A" == 100.* ]]; } && SC="Tailscale network only"   # addresses on the Tailscale interface
    PN=$(echo "$PROC" | grep -oE '"[^"]+"' | head -n 1 | tr -d '"')   # program name from ss, empty for root-owned ports
    PID=$(echo "$PROC" | grep -oE 'pid=[0-9]+' | head -n 1 | cut -d= -f2)   # process id from ss, empty for processes of other users
    PD="${PN:-hidden (needs admin)}"; KPU=""   # text of the Program column; purpose of a kubectl forward (empty for any other program)
    if [ "$PN" = kubectl ] && [ -n "$PID" ]; then   # a port-forward has its own row and never takes the Docker or Kubernetes name of the port
      PD="kubectl (pid $PID)"; TGT=""   # the pid tells two forwards apart
      if [ -r "$CLAIMS/$PORT.claim" ]; then IFS='|' read -r _W KP CT _H < "$CLAIMS/$PORT.claim"; [ "$KP" = "$PID" ] && [[ "$CT" =~ ^[a-z0-9.-]+/[a-z0-9.-]+:[0-9]+$ ]] && TGT="$CT"; fi   # the claim counts only when its kubectl pid is the pid that listens, so a stale claim is ignored
      if [ -n "$TGT" ]; then KPU="kubectl forward to $TGT (started by the safe script)"   # the target is known from the claim file
      elif [ -n "${LOCAL_PURPOSE[$PORT]}" ]; then KPU="${LOCAL_PURPOSE[$PORT]}"   # your own note about this port
      else PP="$(ps -o ppid= -p "$PID" 2>/dev/null | tr -d ' ')"; PPN="$(tr -cd '[:alnum:]._-' < "/proc/$PP/comm" 2>/dev/null)"; KPU="kubectl forward (started by ${PPN:-an unknown program})"; fi   # only the NAME of the parent program is shown, never its arguments
    fi   # end of the kubectl case
    if [ -n "$KPU" ]; then PU="$KPU"   # a kubectl forward
    elif [ -n "${LOCAL_PURPOSE[$PORT]}" ] && [ "$SC" = "Tailscale network only" ]; then PU="${LOCAL_PURPOSE[$PORT]}"   # local knowledge about Tailscale-only ports
    elif [ "$SC" = "Tailscale network only" ]; then PU="Tailscale (tailscaled)"   # Docker and Kubernetes lookups do not apply to Tailscale sockets
    elif [ -n "${DOCKER[$PORT]}" ]; then PU="Docker container ${DOCKER[$PORT]}"   # purpose from Docker
    elif [ -n "${K8S[$PORT]}" ]; then PU="${K8S[$PORT]}"   # purpose from Kubernetes
    elif [ -n "${LOCAL_PURPOSE[$PORT]}" ]; then PU="${LOCAL_PURPOSE[$PORT]}"   # purpose from the local list
    elif [ -n "${KNOWN[$PORT]}" ]; then PU="${KNOWN[$PORT]}"   # purpose from the well-known table
    elif [ -n "$PN" ]; then PU="used by $PN"   # purpose from the program name
    else PU="unknown (owner not visible without admin)"; fi   # nothing knows this port
    printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$PORT" "$NETID" "$SC" "$PD" "$PU" "$A"   # one output row; the last field is the listening address
  done | sort -t$'\t' -k1,1n -k2,2 -k3,3 -k6,6 | uniq   # sorts by port, protocol, reach and address; removes identical lines
}

annotated_rows() {   # prints the rows of collect_rows with a seventh field, the Check text ("two owners", "not in register")
  if [ -f "$REGPY" ] && command -v python3 >/dev/null 2>&1; then collect_rows | python3 "$REGPY" --annotate   # the helper adds the Check text
  else collect_rows | awk '{print $0 "\t"}'; fi   # without the helper the Check field stays empty
}

print_urls() {   # prints the web addresses as a numbered list, one block per section (terminal view)
  [ -f "$URLPY" ] && command -v python3 >/dev/null 2>&1 || return 0   # nothing to print without the finder or python
  python3 "$URLPY" "$SELF" | awk -F'\t' '$1!=sec{sec=$1; printf "\n%s\n%-4s %-52s %-11s %s\n", sec, "#", "URL", "WHERE", "APPLICATION"} {n++; printf "%-4s %-52s %-11s %s\n", n, $2, $4, $3}'   # numbers the rows and starts a block at each new section
}

SELF="$(readlink -f "$0")"   # full path of this script
PYGUI="$(dirname "$SELF")/showPortsWidgetWindow.py"   # the window program written in Python
K8SPY="$(dirname "$SELF")/showPortsWidgetK8s.py"   # the program that lists the cluster-internal Kubernetes services
URLPY="$(dirname "$SELF")/showPortsWidgetUrls.py"   # the program that finds the web addresses
REGPY="$(dirname "$SELF")/showPortsWidgetRegister.py"   # the program that reads your local port register
if [ "$1" = "--rows" ]; then annotated_rows; exit 0; fi   # tab-separated rows for the window program: port, protocol, reachable from, program, purpose, address, check (no lock needed)
if [ "$1" = "--k8s-rows" ]; then [ -f "$K8SPY" ] && python3 "$K8SPY"; exit 0; fi   # tab-separated Kubernetes rows for the window program
if [ "$1" = "--url-rows" ]; then [ -f "$URLPY" ] && python3 "$URLPY" "$SELF"; exit 0; fi   # tab-separated web address rows for the window program
if [ "$1" = "--register-rows" ]; then [ -f "$REGPY" ] && python3 "$REGPY" --rows; exit 0; fi   # tab-separated rows of registered ports that do not listen, for the window program
if [ "$1" = "--register-lint" ]; then [ -f "$REGPY" ] && python3 "$REGPY" --lint; exit $?; fi   # checks the port register file and reports problems
if [ "$1" = "--conflicts" ]; then   # prints the port conflicts, one tab-separated line each: port, kind, text
  if [ -f "$REGPY" ]; then collect_rows | python3 "$REGPY" --conflicts; exit "${PIPESTATUS[1]}"; fi   # the live rows are compared with the register; the exit code of the helper (3 = conflict) is passed on
  exit 0   # without the helper there is nothing to compare
fi   # end of the conflicts mode
if [ "$1" = "--urls" ]; then echo "WEB ADDRESSES (web pages first, program ports last)"; print_urls; exit 0; fi   # terminal view of the web addresses only
HAVE_PY=0   # becomes 1 when the Python window can be used
[ -f "$PYGUI" ] && python3 -c 'import gi; gi.require_version("Gtk","3.0"); from gi.repository import Gtk' >/dev/null 2>&1 && HAVE_PY=1   # needs the file and the PyGObject and GTK 3 libraries
if [ "$1" = "--text" ] || { [ "$HAVE_PY" = 0 ] && ! command -v zenity >/dev/null 2>&1; }; then   # terminal mode, or no window program available
  TEXTRC=0   # exit code of the terminal mode; becomes 3 when a port conflict exists
  if [ -f "$REGPY" ] && command -v python3 >/dev/null 2>&1; then   # the conflict table comes first, so it cannot be overlooked
    CONF="$(collect_rows | python3 "$REGPY" --conflicts)"   # one line per conflict: port, kind, text
    if [ -n "$CONF" ]; then TEXTRC=3; echo "PORT CONFLICTS - CHECK NOW"; echo "$CONF" | awk -F'\t' 'BEGIN{printf "%-6s %-9s %s\n","PORT","KIND","WHAT IS WRONG"} {printf "%-6s %-9s %s\n",$1,toupper($2),$3}'; echo; fi   # prints the table when there is at least one conflict
  fi   # end of the conflict table
  annotated_rows | awk -F'\t' 'BEGIN{printf "%-6s %-5s %-16s %-34s %-24s %-24s %s\n","PORT","PROTO","ADDRESS","REACHABLE FROM","PROGRAM","CHECK","PURPOSE"} {printf "%-6s %-5s %-16s %-34s %-24s %-24s %s\n",$1,$2,$6,$3,$4,$7,$5}'   # prints an aligned table
  if [ -f "$REGPY" ] && command -v python3 >/dev/null 2>&1; then   # extra table: ports of your register that do not listen right now
    RES="$(python3 "$REGPY" --rows | grep -v '^NOTE')"   # only the real rows, without notices
    if [ -n "$RES" ]; then echo; echo "RESERVED (in your port register, not listening now)"; echo "$RES" | awk -F'\t' 'BEGIN{printf "%-6s %-26s %-12s %-9s %s\n","PORT","OWNER","WHERE","STATUS","REASON"} {printf "%-6s %-26s %-12s %-9s %s\n",$1,$2,$4,$5,$6}'; fi   # prints the table when there is at least one row
  fi   # end of the register table
  if [ -f "$K8SPY" ] && command -v python3 >/dev/null 2>&1; then   # second table: services that exist only inside Kubernetes
    echo; echo "KUBERNETES-ONLY SERVICES (virtual ports, not reachable from outside)"   # title of the second table
    python3 "$K8SPY" | awk -F'\t' 'BEGIN{printf "%-22s %-44s %-22s %-34s %s\n","NAMESPACE","SERVICE","ADDRESS","PORTS","READY BACKENDS"} {printf "%-22s %-44s %-22s %-34s %s\n",$1,$2,$3,$4,$5}'   # prints the table
  fi   # end of the second table
  echo; echo "WEB ADDRESSES (web pages first, program ports last)"; print_urls   # third table: the same list as --urls
  exit "$TEXTRC"   # done in terminal mode; 3 when a port conflict was found, otherwise 0
fi   # end of terminal mode

LOCK="${XDG_RUNTIME_DIR:-/tmp}/showPortsWidget.lock"   # lock file: only one window at a time
exec 9>>"$LOCK"   # opens the lock file on handle 9
if ! flock -n 9; then   # another window already holds the lock
  command -v notify-send >/dev/null 2>&1 && notify-send "Ports widget" "The ports window is already open." 2>/dev/null   # tells the user instead of opening a second window
  exit 0   # no second window
fi   # end of the single-window check

if [ "$HAVE_PY" = 1 ]; then exec python3 "$PYGUI" "$SELF"; fi   # preferred window: sortable table with port search; the lock on handle 9 stays with it
ICONSH="$(dirname "$SELF")/showPortsWidgetDesktopIcon.sh"   # decides about and creates the desktop icon
[ -x "$ICONSH" ] && "$ICONSH" ask-zenity 9>&-   # without the GTK window the desktop icon question is asked with Zenity
while true; do   # window mode: repeats until Close is clicked
  mapfile -t CELLS < <(annotated_rows | tr '\t' '\n')   # turns the rows into a flat list of cells for zenity
  zenity --list --title="Ports in use ($(( ${#CELLS[@]} / 7 )) listening)" --text="Read-only list. Refresh reads the ports again; Close ends the program." --width=1150 --height=620 --column=Port --column=Proto --column="Reachable from" --column=Program --column=Purpose --column=Address --column=Check --ok-label="Refresh" --cancel-label="Close" "${CELLS[@]}" >/dev/null 2>&1   # shows the table; Refresh, Enter or a double-click on a row means OK
  [ $? -eq 0 ] || break   # only Close or the window's X ends the loop; anything else reads the ports again
done   # end of the window loop
