#!/usr/bin/env python3
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetRegister.py: reads your local port register and prints the registered ports that are not listening right now (read-only, standard library only)
# usage: showPortsWidgetRegister.py [--rows | --lint | --conflicts | --annotate | --claim PORT NAMESPACE SERVICE REMOTE_PORT]   (--rows prints one tab-separated line per reserved port; --lint checks the register file and prints problems; --conflicts reads the live port rows from the standard input and prints one line per port conflict; --annotate reads the live port rows from the standard input and adds the Check text as a last field; --claim checks whether a kubectl port-forward may use a host port)
# file:  ~/.config/showPortsWidget/portsRegister.conf, one line per port: port|owner|bind|where|status|reason|target   (target is optional: namespace/service:port of a port-forward; blank lines and lines starting with # are ignored)
import os   # builds the file path and reads environment settings
import re   # removes control characters from the text of the register
import subprocess   # runs ss to learn which ports listen right now
import sys   # reads the command line and sets the exit code

WHERES = ("host", "docker", "k3s-forward", "clusterip")   # allowed address spaces: host = a program or service on this machine, docker = a port published by Docker, k3s-forward = a kubectl port-forward on this machine, clusterip = a port that exists only inside Kubernetes
STATUSES = ("active", "reserved", "retired")   # allowed intents: active = in use or meant to run, reserved = kept free for a planned use, retired = free again
MAX_BYTES = 1000000   # reads at most 1 MB, like the notes file
MAX_LINES = 5000   # and at most 5000 lines
DEFINITE = ("Docker container ", "Kubernetes service ")   # beginnings of a Purpose text that names the owner exactly; other texts (a guess from the port number, a program name) are too vague to call a conflict
CONFLICT_EXIT = 3   # exit code of --conflicts when at least one conflict exists
CLAIM_OTHER_OWNER = 10   # exit code of --claim: the port is registered to another owner
CLAIM_OTHER_TARGET = 11   # exit code of --claim: the port is registered for another target
CLAIM_BUSY = 12   # exit code of --claim: something listens on the port right now
CLAIM_UNKNOWN = 13   # exit code of --claim: the listening ports cannot be checked
NAME = r"[a-z0-9]([-a-z0-9.]*[a-z0-9])?"   # a Kubernetes name: lower-case letters, digits, dashes and dots
TARGET = re.compile(r"^" + NAME + "/" + NAME + r":[0-9]{1,5}$")   # the target of a port-forward: namespace/service:port
CONTROL = re.compile(r"[\x00-\x1f\x7f]")   # control characters (tab, line break and so on), removed so that a line cannot break the table format

def register_path():   # where the register lives: next to knownPorts.conf, outside the repository
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")   # the local config folder (XDG = X Desktop Group, the standard for it)
    return os.path.join(base, "showPortsWidget", "portsRegister.conf")   # the full path of the register file

def clean(text):   # makes one field safe for one table cell
    return CONTROL.sub(" ", text).strip()[:200]   # control characters become spaces; at most 200 characters

def load(path):   # reads the register; returns (entries, problems, found)
    entries = []   # the valid lines, as dictionaries
    problems = []   # (line number, message) for every line that was skipped
    try:   # the file might not exist
        with open(path, encoding="utf-8", errors="replace") as fh:   # opens the register
            lines = fh.read(MAX_BYTES).splitlines()[:MAX_LINES]   # at most 1 MB and 5000 lines
    except OSError:   # no file or no permission
        return entries, problems, False   # nothing registered
    for number, raw in enumerate(lines, 1):   # one line at a time, counted from 1
        line = raw.strip()   # without spaces at the ends
        if not line or line.startswith("#"):   # a blank line or a comment
            continue   # ignored
        f = [clean(p) for p in line.split("|")]   # the fields, cleaned
        if len(f) < 6:   # too few fields
            problems.append((number, "needs 6 fields: port|owner|bind|where|status|reason"))   # remembers the problem
            continue   # skips the line
        if not (f[0].isascii() and f[0].isdigit() and 1 <= int(f[0]) <= 65535):   # the port must be a number from 1 to 65535
            problems.append((number, "port must be a number from 1 to 65535"))   # remembers the problem
            continue   # skips the line
        if not f[1]:   # an owner is required
            problems.append((number, "owner is empty"))   # remembers the problem
            continue   # skips the line
        if f[3].lower() not in WHERES:   # where must be one of the known address spaces
            problems.append((number, "where must be one of: " + ", ".join(WHERES)))   # remembers the problem
            continue   # skips the line
        if f[4].lower() not in STATUSES:   # status must be one of the known intents
            problems.append((number, "status must be one of: " + ", ".join(STATUSES)))   # remembers the problem
            continue   # skips the line
        entries.append({"port": int(f[0]), "owner": f[1], "bind": f[2], "where": f[3].lower(), "status": f[4].lower(), "reason": f[5], "extra": f[6:], "line": number})   # a valid entry; later columns are kept for later steps
    return entries, problems, True   # the result

def listening_ports(flags="-lntu"):   # the set of port numbers that listen right now (flags choose tcp and udp, or tcp only); None when ss is not available
    try:   # ss might be missing or slow
        out = subprocess.run(["ss", "-H", flags], capture_output=True, text=True, timeout=10).stdout   # listening tcp and udp sockets, numeric, without a header line
    except (OSError, subprocess.SubprocessError):   # ss missing or too slow
        return None   # unknown
    ports = set()   # the result
    for line in out.splitlines():   # one socket per line
        f = line.split()   # splits into columns: (type,) state, two queues, local address, peer address
        if len(f) >= 5 and ":" in f[-2] and f[-2].rsplit(":", 1)[1].isdigit():   # the local address is the second to last column (the last one is the peer) and ends with :port; this holds with and without the Netid column
            ports.add(int(f[-2].rsplit(":", 1)[1]))   # remembers the port
    return ports   # hands the set back

def conflicts(entries):   # ports that the register gives to more than one owner (retired rows and ClusterIP rows cannot clash on the host)
    owners = {}   # port -> set of owners
    for e in entries:   # every valid entry
        if e["status"] != "retired" and e["where"] != "clusterip":   # only rows that can occupy a host port
            owners.setdefault(e["port"], set()).add(e["owner"])   # adds the owner of this port
    return sorted((p, sorted(o)) for p, o in owners.items() if len(o) > 1)   # only ports with two or more owners

def parse_rows(text):   # turns the tab-separated rows of showPortsWidget.sh into tuples (port, protocol, reachable from, program, purpose); further fields (address, check) are ignored here
    rows = []   # the result
    for line in text.splitlines():   # one line per listening socket
        f = line.split("\t")   # splits into cells
        if len(f) >= 5 and f[0].isascii() and f[0].isdigit():   # only complete lines with a numeric port
            rows.append((int(f[0]), f[1], f[2], f[3], f[4]))   # keeps the row
    return rows   # hands the rows back

def identity(program, purpose, reach):   # who owns a socket, as far as the widget knows for certain; None when the owner is not known (or when the socket is a Tailscale forward, which is meant to share the port number with a local app)
    if reach == "Tailscale network only" or purpose.startswith("Tailscale"):   # a tailnet forward is not a second owner
        return None   # not counted
    if program.startswith("kubectl"):   # a port-forward process: its pid and its purpose text tell two forwards apart
        return "%s: %s" % (program, purpose)   # for example "kubectl (pid 12): kubectl forward to ..."
    if purpose.startswith(DEFINITE):   # a Docker container or a Kubernetes service that the widget can name
        return purpose   # the name is the identity
    return None   # unknown owner

def two_owner_ports(rows):   # ports where two or more different, known owners listen: {port: [identities]}
    owners = {}   # (port, protocol) -> identities
    for port, proto, reach, program, purpose in rows:   # every live socket
        who = identity(program, purpose, reach)   # its owner, if known
        if who:   # only known owners count
            owners.setdefault((port, proto), set()).add(who)   # remembers it
    result = {}   # port -> identities
    for (port, proto), who in owners.items():   # every port and protocol
        if len(who) > 1:   # two or more different owners
            result.setdefault(port, set()).update(who)   # a conflict
    return {p: sorted(w) for p, w in result.items()}   # sorted lists for stable output

def find_conflicts(rows, entries):   # compares the live rows with the register; returns a sorted list of (port, kind, text); kinds: register, owner, programs
    found = set()   # a set, so the same finding is never listed twice (for example tcp and udp rows)
    for port, owners in conflicts(entries):   # the register gives one port to two owners
        found.add((port, "register", "registered to %s" % " and ".join(owners)))   # a conflict inside the register itself
    names = {}   # port -> registered owners that can occupy a host port
    for e in entries:   # every valid register entry
        if e["status"] != "retired" and e["where"] != "clusterip":   # retired rows and ClusterIP rows do not use a host port
            names.setdefault(e["port"], set()).add(e["owner"])   # remembers the owner
    programs = {}   # (port, protocol) -> program names that ss could see
    for port, proto, reach, program, purpose in rows:   # every live socket
        if program and not program.startswith("hidden"):   # a program name is only known for processes of the same user
            programs.setdefault((port, proto), set()).add(program)   # remembers it
        owners = names.get(port)   # who the register expects on this port
        if owners and purpose.startswith(DEFINITE):   # the live owner is named exactly (Docker container or Kubernetes service)
            text = (purpose + " " + program).lower()   # what the widget knows about the live owner
            if not any(o.lower() in text for o in owners):   # none of the registered owners is the live owner
                found.add((port, "owner", "registered for %s, but in use by %s" % (" or ".join(sorted(owners)), purpose)))   # a live conflict
    twos = two_owner_ports(rows)   # ports with two known owners
    for port, who in twos.items():   # each of them
        found.add((port, "owners", "used by %s" % " and by ".join(who)))   # a live conflict
    for (port, proto), progs in programs.items():   # ports with several visible programs
        if len(progs) > 1 and port not in twos:   # two or more different programs on the same port and protocol (a port that is already reported as two owners is not reported twice)
            found.add((port, "programs", "two programs on %s port %d: %s" % (proto, port, ", ".join(sorted(progs)))))   # a live conflict
    return sorted(found)   # stable order: by port, then kind

def annotate():   # reads six-field rows (port, protocol, reachable from, program, purpose, address) from the standard input and prints them with a seventh field: the Check text
    entries, problems, have = load(register_path())   # the register (it may be missing)
    lines = sys.stdin.read(MAX_BYTES).splitlines()   # the live rows
    twos = two_owner_ports(parse_rows("\n".join(lines)))   # ports with two known owners
    registered = {e["port"] for e in entries if e["status"] != "retired" and e["where"] != "clusterip"}   # host ports the register knows
    for line in lines:   # one line per socket
        f = line.split("\t")   # splits into cells
        if len(f) < 5 or not f[0].isascii() or not f[0].isdigit():   # not a port row
            continue   # skipped
        port = int(f[0])   # the port number
        notes = []   # the Check texts for this row
        if port in twos:   # two known owners use this port
            notes.append("two owners")   # the warning
        if have and port not in registered:   # a register exists, but it does not know this port
            notes.append("not in register")   # a hint, not an alarm
        print("\t".join((f + [""] * 6)[:6] + ["; ".join(notes)]))   # six fields (padded if needed) plus the Check text

def print_conflicts():   # reads the live rows from the standard input, prints one tab-separated line per conflict and returns the exit code
    entries, problems, found = load(register_path())   # the register (it may be missing; then only live findings are possible)
    result = find_conflicts(parse_rows(sys.stdin.read(MAX_BYTES)), entries)   # compares live rows and register
    for port, kind, text in result:   # one line per conflict
        print("%d\t%s\t%s" % (port, kind, clean(text)))   # port, kind, readable text
    return CONFLICT_EXIT if result else 0   # 3 when there is a conflict, otherwise 0

def claim(port, namespace, service, remote):   # decides whether a kubectl port-forward may use a host port; returns (exit code, one line of words)
    name = ("%s/%s" % (namespace, service)).lower()   # what the forward points to, as written in the Kubernetes tools
    target = "%s/%s:%s" % (namespace, service, remote)   # the full target of the forward
    entries, problems, found = load(register_path())   # the register (it may be missing)
    mine = [e for e in entries if e["port"] == port and e["status"] != "retired" and e["where"] != "clusterip"]   # the register lines that give this host port to an owner
    notes = ""   # extra words for the answer
    if mine:   # the port is registered
        fits = [e for e in mine if e["owner"].lower() in name]   # lines whose owner is this service (the same rule as the conflict check)
        if not fits:   # nobody registered here is this service
            return CLAIM_OTHER_OWNER, "port %d is registered to %s, not to %s" % (port, " or ".join(sorted({e["owner"] for e in mine})), name)   # refuses
        wanted = [e["extra"][0] for e in fits if e["extra"] and e["extra"][0]]   # targets written in the register for this owner
        if wanted and target not in wanted:   # the register says this port points somewhere else
            return CLAIM_OTHER_TARGET, "port %d is registered for target %s, but you asked for %s" % (port, " or ".join(sorted(set(wanted))), target)   # refuses
        notes = " and registered for %s" % fits[0]["owner"]   # good news for the answer
    else:   # the port is not registered
        notes = " (not in your register: consider adding a line for it)"   # a hint, not a refusal
    live = listening_ports("-lnt")   # tcp ports that listen right now
    if live is None:   # ss is not available
        return CLAIM_UNKNOWN, "the listening ports cannot be checked (ss is missing), so nothing is started"   # fails closed
    if port in live:   # something already listens
        return CLAIM_BUSY, "port %d is already listening on this machine" % port   # refuses
    return 0, "port %d is free%s" % (port, notes)   # allowed

def print_rows():   # prints the registered ports that do not listen right now, one tab-separated line each
    entries, problems, found = load(register_path())   # reads the register
    if not found:   # no register file: the feature stays silent
        return   # nothing to print
    if problems:   # some lines were skipped
        print("NOTE\t%d register line(s) skipped; run --register-lint" % len(problems))   # tells the window
    live = listening_ports()   # ports that listen right now
    if live is None:   # ss is not available
        print("NOTE\tss is not available, so reserved ports cannot be checked")   # tells the window
        return   # nothing more to print
    for e in sorted(entries, key=lambda e: (e["port"], e["owner"])):   # by port number, then owner
        if e["status"] != "retired" and e["where"] != "clusterip" and e["port"] not in live:   # registered, can use a host port, and nothing listens on it
            print("\t".join([str(e["port"]), e["owner"], e["bind"], e["where"], e["status"], e["reason"]]))   # port, owner, bind, where, status, reason

def lint():   # checks the register file and prints a report; returns the exit code (0 = clean, 1 = problems)
    path = register_path()   # the register file
    entries, problems, found = load(path)   # reads it
    if not found:   # no file
        print("No port register found at %s" % path)   # tells where it is looked for
        return 0   # not an error: the register is optional
    print("%d valid entries, %d skipped lines" % (len(entries), len(problems)))   # summary
    for number, message in problems:   # every skipped line
        print("line %d: %s" % (number, message))   # what is wrong
    bad = len(problems)   # counts the things that need attention
    for e in entries:   # the optional seventh column must look like namespace/service:port
        target = e["extra"][0] if e["extra"] else ""   # the target text, empty when not given
        if target and not (TARGET.match(target) and int(target.rsplit(":", 1)[1]) <= 65535):   # wrong format or a port above 65535
            print("line %d: target must look like namespace/service:port" % e["line"])   # says which line and what is expected
            bad += 1   # counts it
    for port, owners in conflicts(entries):   # ports with several owners
        print("conflict: port %d is registered to %s" % (port, " and ".join(owners)))   # shows the owners
        bad += 1   # counts it
    return 1 if bad else 0   # 1 when anything needs attention

if __name__ == "__main__":   # runs only when started as a program
    mode = sys.argv[1] if len(sys.argv) > 1 else "--rows"   # the mode; --rows is the default
    if mode == "--lint":   # check the file
        sys.exit(lint())   # prints the report and ends with its exit code
    elif mode == "--claim":   # may a port-forward use this host port?
        a = sys.argv[2:]   # port, namespace, service, remote port
        if len(a) != 4 or not (a[0].isascii() and a[0].isdigit() and 1 <= int(a[0]) <= 65535) or not re.fullmatch(NAME, a[1]) or not re.fullmatch(NAME, a[2]) or not (a[3].isascii() and a[3].isdigit() and 1 <= int(a[3]) <= 65535):   # wrong number or form of the arguments
            print("usage: showPortsWidgetRegister.py --claim PORT NAMESPACE SERVICE REMOTE_PORT", file=sys.stderr)   # tells the correct use
            sys.exit(2)   # exit code for a wrong command line
        code, words = claim(int(a[0]), a[1], a[2], int(a[3]))   # the decision
        print(words)   # the reason in plain words
        sys.exit(code)   # the exit code tells the answer
    elif mode == "--annotate":   # add the Check text to the live rows (standard input)
        annotate()   # prints the rows
    elif mode == "--conflicts":   # compare the live rows (standard input) with the register
        sys.exit(print_conflicts())   # prints the conflicts and ends with their exit code
    elif mode == "--rows":   # print the reserved rows
        print_rows()   # prints them
    else:   # anything else
        print("usage: showPortsWidgetRegister.py [--rows | --lint | --conflicts | --annotate | --claim PORT NAMESPACE SERVICE REMOTE_PORT]", file=sys.stderr)   # tells the correct use
        sys.exit(2)   # exit code for a wrong command line
