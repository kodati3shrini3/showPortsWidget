#!/usr/bin/env python3
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetRegister.py: reads your local port register and prints the registered ports that are not listening right now (read-only, standard library only)
# usage: showPortsWidgetRegister.py [--rows | --lint | --conflicts | --annotate | --claim PORT NAMESPACE SERVICE REMOTE_PORT]   (--rows prints one tab-separated line per reserved port; --lint checks the register file and prints problems; --conflicts reads the live port rows from the standard input and prints one line per port conflict; --annotate reads the live port rows from the standard input and adds the Check text as a last field; --claim checks whether a kubectl port-forward may use a host port)
# file:  ~/.config/showPortsWidget/portsRegister.conf, one line per port: port|owner|bind|where|status|reason|target|probePath|expectedWord   (the last three are optional; target is optional: namespace/service:port of a port-forward; blank lines and lines starting with # are ignored)
import os   # builds the file path and reads environment settings
import re   # removes control characters from the text of the register
import subprocess   # runs ss to learn which ports listen right now
import sys   # reads the command line and sets the exit code
import time   # the age of the saved probe result, and the date in a backup name
import fcntl   # a lock, so that two readers of the same window do not probe twice
import urllib.request   # the identity probe: one plain GET request to this machine
import urllib.error   # the errors of that request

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
AUTO_KEEP = 5   # how many automatic backups of the register are kept
AUTO_MAX = 500   # at most 500 ports are added in one pass
AUTO_BACKUP = re.compile(r"^portsRegister\.conf\.auto-[0-9]{8}-[0-9]{6}$")   # the exact name of an automatic backup; nothing else is ever deleted
AUTO_HEADER = ("# Local port register on this system. It was created automatically by showPortsWidget, stays on this machine and never goes into the repository.\n"
               "# columns: port|owner|bind|where|status|reason|target|probePath|expectedWord\n")   # the first lines of a register that the program creates
NEW_NOTE = "new, added to local register"   # the Check text of a port that was just added
PROBE_PATH = re.compile(r"^/[A-Za-z0-9._~/-]{0,100}$")   # the probe path: starts with a slash, only simple URL characters, no query and no spaces
PROBE_WORD = re.compile(r"^[A-Za-z0-9 ._-]{1,40}$")   # the expected word: letters, digits, space, dot, underscore, dash
PROBE_SECONDS = 2   # one probe waits at most 2 seconds
PROBE_BYTES = 65536   # one probe reads at most 64 KB of the reply
PROBE_REUSE = 15   # a probe result younger than 15 seconds is reused (rows and conflicts of one refresh share it)
PROBE_MAX = 20   # at most 20 probes per refresh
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
        extra = f[6:]   # the optional later columns: target, probe path, expected word
        probe = (extra[1], extra[2]) if len(extra) >= 3 and PROBE_PATH.match(extra[1]) and PROBE_WORD.match(extra[2]) else None   # the identity probe, only when both parts are valid
        entries.append({"port": int(f[0]), "owner": f[1], "bind": f[2], "where": f[3].lower(), "status": f[4].lower(), "reason": f[5], "extra": extra, "probe": probe, "line": number})   # a valid entry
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

class NoRedirect(urllib.request.HTTPRedirectHandler):   # a probe never follows a redirect, so it can not be sent to another host
    def redirect_request(self, *args, **kwargs):   # called for every redirect
        return None   # none is followed; the redirect reply itself is judged

def probe_one(host, port, path):   # asks one app one question; returns the reply (headers and the start of the page) as text, or None when nobody answers
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())   # no proxy and no redirects
    request = urllib.request.Request("http://%s:%d%s" % (host, port, path), method="GET", headers={"User-Agent": "showPortsWidget-probe"})   # a plain GET, no login, no cookies
    try:   # the app may not answer
        with opener.open(request, timeout=PROBE_SECONDS) as reply:   # sends the request
            return str(reply.headers) + reply.read(PROBE_BYTES).decode("utf-8", "replace")   # the headers and the first 64 KB
    except urllib.error.HTTPError as err:   # an error page (401, 404, a redirect) is still an answer from some app
        try:   # reading the page can fail too
            return str(err.headers) + err.read(PROBE_BYTES).decode("utf-8", "replace")   # the headers and the first 64 KB
        except Exception:   # reading failed
            return str(err.headers)   # at least the headers
    except Exception:   # refused, timed out, reset, invalid reply
        return None   # nobody answered

def probe_host(addresses):   # which loopback address can reach a port; None when it listens only on other addresses (then nothing is contacted)
    if addresses & {"127.0.0.1", "0.0.0.0", "*"}:   # reachable over IPv4 loopback
        return "127.0.0.1"   # the IPv4 loopback
    if addresses & {"[::1]", "[::]"}:   # reachable over IPv6 loopback
        return "[::1]"   # the IPv6 loopback
    return None   # only a Tailscale or network address: not contacted

def cache_file():   # where the last probe result is kept (private folder of this user)
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"   # the runtime folder, like the claim files
    folder = os.path.join(base, "showPortsWidget")   # the widget's folder
    try:   # the folder may not be usable
        os.makedirs(folder, mode=0o700, exist_ok=True)   # creates it private
        if os.stat(folder).st_uid != os.getuid():   # it belongs to somebody else
            return None   # not used
    except OSError:   # no access
        return None   # not used
    return os.path.join(folder, "probe.cache")   # the cache file

def read_cache(path):   # reads the saved results: {port: (result, time)}
    saved = {}   # the result
    try:   # the file may not exist
        if os.stat(path).st_uid != os.getuid():   # somebody else's file is ignored
            return saved   # empty
        with open(path, encoding="utf-8") as fh:   # opens it
            for line in fh.read(100000).splitlines():   # one line per port: port|result|seconds
                f = line.split("|")   # the fields
                if len(f) == 3 and f[0].isdigit() and f[1] in ("ok", "wrong app", "no answer") and f[2].isdigit():   # only well-formed lines
                    saved[int(f[0])] = (f[1], int(f[2]))   # remembers it
    except OSError:   # no file
        pass   # empty
    return saved   # the saved results

def write_cache(path, results, now):   # saves the results (private file, replaced in one step)
    try:   # writing may fail
        tmp = path + ".%d" % os.getpid()   # a temporary name
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # a private file
        with os.fdopen(fd, "w", encoding="utf-8") as fh:   # opens it for writing
            for port, result in sorted(results.items()):   # one line per port
                fh.write("%d|%s|%d\n" % (port, result, now))   # port, result, time
        os.replace(tmp, path)   # replaces the old file at once
    except OSError:   # no access
        pass   # the result is still used, only not saved

def run_probes(text, entries):   # probes the opted-in ports; the mode comes from SPW_PROBE: 1 = probe now (or reuse a fresh result), reuse = only the last saved result, anything else = nothing
    mode = os.environ.get("SPW_PROBE", "")   # set by the window only
    if mode not in ("1", "reuse"):   # a terminal run never probes
        return {}   # nothing
    wanted = {e["port"]: e for e in entries if e["probe"] and e["status"] == "active" and e["where"] != "clusterip"}   # opted-in, active, host ports only
    addresses = {}   # port -> addresses on which it listens over tcp
    for line in text.splitlines():   # the live rows
        f = line.split("\t")   # the cells
        if len(f) >= 6 and f[0].isascii() and f[0].isdigit() and f[1] == "tcp":   # a tcp row with an address
            addresses.setdefault(int(f[0]), set()).add(f[5])   # remembers the address
    wanted = {p: e for p, e in wanted.items() if p in addresses}   # a port that does not listen is not probed (it is a grey row)
    if not wanted:   # nothing to do
        return {}   # nothing
    path = cache_file()   # the cache file, or None
    now = int(time.time())   # the time now
    if mode == "reuse":   # the quiet check: only what the last refresh found
        saved = read_cache(path) if path else {}   # saved results
        return {p: saved[p][0] for p in wanted if p in saved}   # only for ports that are still opted in and listening
    lock = None   # the lock handle
    try:   # the lock makes the second reader wait for the first
        if path:   # a cache folder exists
            lock = open(path + ".lock", "a")   # the lock file
            fcntl.flock(lock, fcntl.LOCK_EX)   # waits until nobody else is probing
        saved = read_cache(path) if path else {}   # saved results
        if all(p in saved and now - saved[p][1] <= PROBE_REUSE for p in wanted):   # all fresh
            return {p: saved[p][0] for p in wanted}   # reused
        results = {}   # new results
        for port, e in sorted(wanted.items())[:PROBE_MAX]:   # at most 20 ports
            host = probe_host(addresses[port])   # which address to ask
            if host is None:   # not reachable on loopback: nothing is contacted
                continue   # skipped
            reply = probe_one(host, port, e["probe"][0])   # asks the app
            if reply is None:   # nobody answered
                results[port] = "no answer"   # a hint
            elif e["probe"][1].lower() in reply.lower():   # the reply holds the expected word
                results[port] = "ok"   # the app is the expected one
            else:   # an answer without the word
                results[port] = "wrong app"   # another app listens here
        if path:   # saves for the other readers
            write_cache(path, results, now)   # private file
        return results   # the result
    finally:   # always
        if lock:   # a lock was opened
            lock.close()   # releases it

def safe_text(text):   # makes a text fit one register field: no pipe, no control characters, at most 60 characters
    return clean(text.replace("|", "/"))[:60] or "unknown"   # a pipe would split the field

def owner_text(program, purpose):   # the owner of a live port, as the window shows it
    for prefix in DEFINITE:   # a Docker container or a Kubernetes service is named exactly
        if purpose.startswith(prefix):   # for example "Docker container pgadmin"
            return safe_text(purpose[len(prefix):].split(" ")[0])   # the name after the prefix
    if program.startswith("kubectl"):   # a port-forward
        return "kubectl"   # its program
    if purpose.startswith("Tailscale"):   # a Tailscale door
        return "tailscale"   # the program behind it
    if purpose.startswith("usually: "):   # a well-known port
        return safe_text(purpose[len("usually: "):])   # for example "SSH remote login"
    if program and not program.startswith("hidden"):   # a visible program name
        return safe_text(program)   # the program
    return "unknown"   # nothing is known

def bind_text(addresses):   # where a port listens: loopback, all, or a specific address
    if addresses & {"0.0.0.0", "[::]", "*"}:   # every address
        return "all"   # open to all networks
    if addresses <= {"127.0.0.1", "[::1]"} or all(a.startswith("127.") for a in addresses):   # only loopback
        return "loopback"   # this machine only
    return safe_text(sorted(addresses)[0])   # a specific address

def auto_off():   # True when the user switched automatic adding off (an empty file named autoAdd.off next to the register)
    return os.path.exists(os.path.join(os.path.dirname(register_path()), "autoAdd.off"))   # the switch

def rotate_backups(folder):   # keeps the newest AUTO_KEEP automatic backups and deletes older ones; touches only files with the exact automatic name
    names = sorted(n for n in os.listdir(folder) if AUTO_BACKUP.match(n))   # the date is in the name, so name order is time order
    for old in names[:-AUTO_KEEP] if len(names) > AUTO_KEEP else []:   # all but the newest ones
        full = os.path.join(folder, old)   # the full path
        if os.path.isfile(full) and not os.path.islink(full):   # a real file, not a link
            os.remove(full)   # deletes it

def auto_add(text, entries):   # adds every live port that the local register does not know; returns {port: owner} of the added ports (empty when nothing was added or writing failed)
    if auto_off():   # switched off by the user
        return {}   # nothing
    live = {}   # port -> list of (protocol, reach, program, purpose, address)
    for line in text.splitlines():   # the live rows
        f = line.split("\t")   # the cells
        if len(f) >= 6 and f[0].isascii() and f[0].isdigit() and int(f[0]) > 0:   # a row with a port and an address
            live.setdefault(int(f[0]), []).append((f[1], f[2], f[3], f[4], f[5]))   # remembers the row
    if not live:   # nothing listens
        return {}   # nothing
    path = register_path()   # the register file
    folder = os.path.dirname(path)   # its folder
    lock = None   # the lock handle
    cache = cache_file()   # a private folder for the lock
    try:   # any problem means: add nothing
        if cache:   # two programs must not write at the same time
            lock = open(os.path.join(os.path.dirname(cache), "register.lock"), "a")   # the lock file
            fcntl.flock(lock, fcntl.LOCK_EX)   # waits for the other writer
        entries, problems, found = load(path)   # reads the register again, inside the lock
        old = ""   # the old file text
        if found:   # a register exists
            if os.path.getsize(path) > MAX_BYTES:   # larger than the program reads: never rewrite a file that is only partly read
                return {}   # nothing
            with open(path, encoding="utf-8", errors="replace") as fh:   # opens it
                old = fh.read()   # the whole text
            if len(old.splitlines()) > MAX_LINES:   # more lines than the program reads
                return {}   # nothing
        known = {e["port"] for e in entries if e["where"] != "clusterip"}   # host ports that have a line (any status, so a retired port is not added again)
        twos = two_owner_ports([(int(p), r[0], r[1], r[2], r[3]) for p, rs in live.items() for r in rs])   # ports with two known owners are a conflict, not a new port
        missing = sorted(p for p in live if p not in known and p not in twos)[:AUTO_MAX]   # the ports to add
        if not missing:   # nothing new
            return {}   # nothing written, no backup
        os.makedirs(folder, mode=0o700, exist_ok=True)   # the register folder
        stamp = time.strftime("%Y%m%d-%H%M%S")   # date and time for the backup name
        if found and old:   # an old register is backed up first
            backup = os.path.join(folder, "portsRegister.conf.auto-" + stamp)   # the backup name
            if not os.path.exists(backup):   # one backup per second is enough
                fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)   # a private file
                with os.fdopen(fd, "w", encoding="utf-8") as fh:   # opens it for writing
                    fh.write(old)   # the copy
        added = {}   # port -> owner
        new_lines = ""   # the lines to append
        for port in missing:   # every new port
            rows = sorted(live[port], key=lambda r: r[0] != "tcp")   # tcp rows first
            proto, reach, program, purpose, address = rows[0]   # the row that describes the port
            owner = owner_text(program, purpose)   # who it is
            where = "docker" if purpose.startswith("Docker container ") else ("k3s-forward" if program.startswith("kubectl") else "host")   # which address space
            bind = bind_text({r[4] for r in rows})   # where it listens
            new_lines += "%d|%s|%s|%s|active|first seen %s (added automatically)\n" % (port, owner, bind, where, time.strftime("%Y-%m-%d"))   # one register line
            added[port] = owner   # remembers it
        body = old if (old == "" or old.endswith("\n")) else old + "\n"   # the old text, ending with a line break
        tmp = path + ".%d.tmp" % os.getpid()   # a temporary name
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # a private file
        with os.fdopen(fd, "w", encoding="utf-8") as fh:   # opens it for writing
            fh.write((body if found else AUTO_HEADER) + new_lines)   # the old text (or a header for a new register) plus the new lines
        os.replace(tmp, path)   # replaces the register at once
        os.chmod(path, 0o600)   # private
        rotate_backups(folder)   # keeps only the newest backups
        return added   # the result
    except OSError:   # no access, disk full and so on
        return {}   # nothing was added
    finally:   # always
        if lock:   # a lock was opened
            lock.close()   # releases it

def find_conflicts(rows, entries, probes=None):   # compares the live rows with the register; returns a sorted list of (port, kind, text); kinds: register, owner, programs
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
    for port, result in (probes or {}).items():   # the identity probe results
        if result == "wrong app":   # the reply did not hold the expected word
            who = " or ".join(sorted(names.get(port, {"?"})))   # the registered owner
            found.add((port, "probe", "wrong app on this port: the reply does not match what is registered for %s" % who))   # a live conflict
    for (port, proto), progs in programs.items():   # ports with several visible programs
        if len(progs) > 1 and port not in twos:   # two or more different programs on the same port and protocol (a port that is already reported as two owners is not reported twice)
            found.add((port, "programs", "two programs on %s port %d: %s" % (proto, port, ", ".join(sorted(progs)))))   # a live conflict
    return sorted(found)   # stable order: by port, then kind

def annotate():   # reads six-field rows (port, protocol, reachable from, program, purpose, address) from the standard input and prints them with a seventh field: the Check text
    entries, problems, have = load(register_path())   # the register (it may be missing)
    lines = sys.stdin.read(MAX_BYTES).splitlines()   # the live rows
    twos = two_owner_ports(parse_rows("\n".join(lines)))   # ports with two known owners
    probes = run_probes("\n".join(lines), entries)   # identity probe results (empty unless the window asked for them)
    added = auto_add("\n".join(lines), entries) if os.environ.get("SPW_AUTOADD") == "1" else {}   # ports added to the local register now (only when the window asked for it)
    if added:   # the register has changed
        entries, problems, have = load(register_path())   # reads it again
    registered = {e["port"] for e in entries if e["status"] != "retired" and e["where"] != "clusterip"}   # host ports the register knows
    for line in lines:   # one line per socket
        f = line.split("\t")   # splits into cells
        if len(f) < 5 or not f[0].isascii() or not f[0].isdigit():   # not a port row
            continue   # skipped
        port = int(f[0])   # the port number
        notes = []   # the Check texts for this row
        if port in twos:   # two known owners use this port
            notes.append("two owners")   # the warning
        if port in added:   # this port was just added to the local register
            notes.append(NEW_NOTE)   # a visible note, shown once
        elif have and port not in registered:   # a register exists, but it does not know this port
            notes.append("not in local register")   # a hint, not an alarm
        if f[1] == "tcp" and port in probes:   # the identity probe ran for this port
            notes.append({"ok": "identity ok", "wrong app": "wrong app", "no answer": "no answer"}[probes[port]])   # its result as text
        print("\t".join((f + [""] * 6)[:6] + ["; ".join(notes)]))   # six fields (padded if needed) plus the Check text

def print_conflicts():   # reads the live rows from the standard input, prints one tab-separated line per conflict and returns the exit code
    entries, problems, found = load(register_path())   # the register (it may be missing; then only live findings are possible)
    text = sys.stdin.read(MAX_BYTES)   # the live rows
    result = find_conflicts(parse_rows(text), entries, run_probes(text, entries))   # compares live rows and register, with the identity probe results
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
    for e in entries:   # the optional probe columns: probe path and expected word, always together
        extra = e["extra"]   # the optional columns of this line
        if len(extra) >= 2 and (extra[1] or (len(extra) >= 3 and extra[2])):   # a probe path or word is given
            if len(extra) < 3 or not extra[1] or not extra[2]:   # one half is missing
                print("line %d: a probe needs both a path and an expected word" % e["line"])   # explains
                bad += 1   # counts it
            elif not PROBE_PATH.match(extra[1]) or not PROBE_WORD.match(extra[2]):   # wrong characters
                print("line %d: probe path must start with / (letters, digits and . _ ~ - only); expected word may hold letters, digits, space and . _ - (up to 40)" % e["line"])   # explains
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
