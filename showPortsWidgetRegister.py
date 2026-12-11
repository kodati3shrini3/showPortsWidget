#!/usr/bin/env python3
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetRegister.py: reads your local port register and prints the registered ports that are not listening right now (read-only, standard library only)
# usage: showPortsWidgetRegister.py [--rows | --lint]   (--rows prints one tab-separated line per reserved port; --lint checks the register file and prints problems)
# file:  ~/.config/showPortsWidget/portsRegister.conf, one line per port: port|owner|bind|where|status|reason   (blank lines and lines starting with # are ignored)
import os   # builds the file path and reads environment settings
import re   # removes control characters from the text of the register
import subprocess   # runs ss to learn which ports listen right now
import sys   # reads the command line and sets the exit code

WHERES = ("host", "docker", "k3s-forward", "clusterip")   # allowed address spaces: host = a program or service on this machine, docker = a port published by Docker, k3s-forward = a kubectl port-forward on this machine, clusterip = a port that exists only inside Kubernetes
STATUSES = ("active", "reserved", "retired")   # allowed intents: active = in use or meant to run, reserved = kept free for a planned use, retired = free again
MAX_BYTES = 1000000   # reads at most 1 MB, like the notes file
MAX_LINES = 5000   # and at most 5000 lines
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
        entries.append({"port": int(f[0]), "owner": f[1], "bind": f[2], "where": f[3].lower(), "status": f[4].lower(), "reason": f[5], "extra": f[6:]})   # a valid entry; later columns are kept for later steps
    return entries, problems, True   # the result

def listening_ports():   # the set of port numbers that listen right now; None when ss is not available
    try:   # ss might be missing or slow
        out = subprocess.run(["ss", "-H", "-lntu"], capture_output=True, text=True, timeout=10).stdout   # listening tcp and udp sockets, numeric, without a header line
    except (OSError, subprocess.SubprocessError):   # ss missing or too slow
        return None   # unknown
    ports = set()   # the result
    for line in out.splitlines():   # one socket per line
        f = line.split()   # splits into columns: type, state, two queues, local address, peer address
        if len(f) >= 5 and ":" in f[4] and f[4].rsplit(":", 1)[1].isdigit():   # the local address is column 5 and ends with :port
            ports.add(int(f[4].rsplit(":", 1)[1]))   # remembers the port
    return ports   # hands the set back

def conflicts(entries):   # ports that the register gives to more than one owner (retired rows and ClusterIP rows cannot clash on the host)
    owners = {}   # port -> set of owners
    for e in entries:   # every valid entry
        if e["status"] != "retired" and e["where"] != "clusterip":   # only rows that can occupy a host port
            owners.setdefault(e["port"], set()).add(e["owner"])   # adds the owner of this port
    return sorted((p, sorted(o)) for p, o in owners.items() if len(o) > 1)   # only ports with two or more owners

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
    for port, owners in conflicts(entries):   # ports with several owners
        print("conflict: port %d is registered to %s" % (port, " and ".join(owners)))   # shows the owners
        bad += 1   # counts it
    return 1 if bad else 0   # 1 when anything needs attention

if __name__ == "__main__":   # runs only when started as a program
    mode = sys.argv[1] if len(sys.argv) > 1 else "--rows"   # the mode; --rows is the default
    if mode == "--lint":   # check the file
        sys.exit(lint())   # prints the report and ends with its exit code
    elif mode == "--rows":   # print the reserved rows
        print_rows()   # prints them
    else:   # anything else
        print("usage: showPortsWidgetRegister.py [--rows | --lint]", file=sys.stderr)   # tells the correct use
        sys.exit(2)   # exit code for a wrong command line
