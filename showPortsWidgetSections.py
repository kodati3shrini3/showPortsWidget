# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetSections.py: grouping of the rows into sections and the memory of which sections the user left open (no GTK, plain Python)
# the memory is a small private text file in the user's own config folder; it is never part of the repository

import os   # builds paths and sets file permissions
import re   # removes the count from a section title
import tempfile   # writes the memory file safely through a temporary file
import time   # formats the time of the last background check

SEC_THIS = "This system"   # tab 1: programs and services of this computer
SEC_DOCKER = "Docker containers"   # tab 1: ports published by Docker
SEC_K8S = "Kubernetes"   # tab 1: ports of Kubernetes services and kubectl forwards
SEC_TAILSCALE = "Tailscale"   # tab 1: ports reachable only inside the Tailscale network
SEC_RESERVED = "Reserved, not listening"   # tab 1: registered ports that nothing listens on now
TAB1_ORDER = [SEC_THIS, SEC_DOCKER, SEC_K8S, SEC_TAILSCALE, SEC_RESERVED]   # the fixed order of the sections of tab 1

TAB_PORTS = "ports"   # key of tab 1 in the memory file
TAB_K8S = "kubernetes"   # key of tab 2 in the memory file
TAB_URLS = "urls"   # key of tab 3 in the memory file
TABS = (TAB_PORTS, TAB_K8S, TAB_URLS)   # the only tab keys that are read or written

MAX_NAME = 80   # longest section name that is remembered
MAX_LINES = 400   # most remembered sections per file; more lines are ignored
FILE_NAME = "sectionsOpen.conf"   # name of the memory file

def tab1_section(purpose, reach, grey):   # tab 1: the section of one port row, from the words the collector produced
    if grey:   # a registered port that does not listen
        return SEC_RESERVED   # the reserved section
    if reach == "Tailscale network only" or purpose.startswith("Tailscale"):   # reachable only through Tailscale
        return SEC_TAILSCALE   # the Tailscale section
    if purpose.startswith("⚠ CONFLICT: "):   # the window adds this word before the purpose of a conflict row
        purpose = purpose[len("⚠ CONFLICT: "):]   # the real purpose follows it
    if purpose.startswith("Docker container"):   # published by Docker
        return SEC_DOCKER   # the Docker section
    if purpose.startswith("Kubernetes") or purpose.startswith("kubectl forward"):   # a Kubernetes service or a kubectl forward
        return SEC_K8S   # the Kubernetes section
    return SEC_THIS   # everything else belongs to this system

def section_title(name, count):   # the visible title of a section: the name and the number of rows
    return "%s (%d)" % (name, count)   # for example: Docker containers (3)

def base_name(title):   # the name of a section without the count, so the memory still works when the count changes
    return re.sub(r"\s*\(\d+(?: of \d+)?\)\s*$", "", title)   # removes a trailing (number) or (number of number)

def search_title(title, shown):   # the title while a search is active: how many rows match out of all rows of the section
    found = re.search(r"\((\d+)\)\s*$", title)   # the total at the end of the stored title
    if not found:   # a title without a count stays as it is
        return title   # unchanged
    return "%s (%d of %s)" % (base_name(title), shown, found.group(1))   # for example: This system (2 of 37)

def clean_name(name):   # makes a section name safe for the memory file: one line, printable, not too long
    name = "".join(c for c in name if c.isprintable() and c not in "\t\r\n")   # drops control characters, tabs and line breaks
    return name.strip()[:MAX_NAME]   # trims and shortens

def notes_folder(tool_dir, tool_dir_writable, data_home):   # where the private notes folder lives: next to the tool when the user may write there (a cloned folder), else in the user's own data folder (an installed package under /usr)
    if tool_dir_writable:   # a folder the user owns
        return os.path.join(tool_dir, "myData")   # the folder next to the tool, as before
    return os.path.join(data_home, "showPortsWidget", "myData")   # the system folder is read-only, so the notes go to the user's own data folder

def state_path():   # where the memory file lives: the user's own config folder
    config = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")   # the standard config folder
    return os.path.join(config, "showPortsWidget", FILE_NAME)   # the file of this tool

def load_state(path=None):   # reads the memory file; returns {tab key: set of open section names}; a missing or damaged file means nothing was left open
    state = {t: set() for t in TABS}   # nothing is open by default
    path = path or state_path()   # the normal file unless a test gives another one
    try:   # the file might be missing or unreadable
        if os.path.getsize(path) > 64 * 1024:   # far larger than a real file
            return state   # ignored
        with open(path, encoding="utf-8") as f:   # opens the file for reading
            lines = f.read().splitlines()[:MAX_LINES]   # reads at most the allowed number of lines
    except (OSError, UnicodeDecodeError):   # missing, unreadable or not text
        return state   # all sections stay closed
    for line in lines:   # one remembered section per line: tab key, a tab, the section name
        if line.startswith("#") or "\t" not in line:   # a comment or a damaged line
            continue   # skipped
        tab, name = line.split("\t", 1)   # splits into the two parts
        name = clean_name(name)   # same cleaning as when it was written
        if tab in state and name:   # a known tab and a real name
            state[tab].add(name)   # this section was left open
    return state   # the remembered sections

def save_state(state, path=None):   # writes the memory file safely: a temporary file first, then a rename; the file is private (mode 600)
    path = path or state_path()   # the normal file unless a test gives another one
    lines = ["# showPortsWidget: sections that were left open (one per line: tab, a tab character, section name)"]   # a header line that explains the file
    for tab in TABS:   # tabs in a fixed order, so the file only changes when something changed
        for name in sorted(state.get(tab, ())):   # names in alphabetical order
            name = clean_name(name)   # safe text only
            if name:   # not empty
                lines.append("%s\t%s" % (tab, name))   # one line
    lines = lines[:MAX_LINES]   # never more than the allowed number
    folder = os.path.dirname(path)   # the folder of the file
    try:   # a read-only or missing folder must not stop the window
        os.makedirs(folder, mode=0o700, exist_ok=True)   # makes the folder private when it has to be created
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".sections-")   # a temporary file in the same folder (private by default)
        with os.fdopen(fd, "w", encoding="utf-8") as f:   # writes the text
            f.write("\n".join(lines) + "\n")   # the whole content
        os.chmod(tmp, 0o600)   # only the owner may read or write it
        os.replace(tmp, path)   # swaps it in at once, so a crash never leaves half a file
        return True   # saved
    except OSError:   # could not write
        return False   # the window keeps working; the choice is just not remembered

def last_check_text(path, now):   # the line the window shows about the background check; path is its status file, now is the current time in seconds
    try:   # the file may be missing or damaged
        with open(path, encoding="utf-8", errors="replace") as f:   # the small status file of the background check
            stamp, result = f.readline(100).rstrip("\n").split("\t")   # time in seconds, then success or failed
        stamp = int(stamp)   # a number of seconds
        when = time.localtime(stamp)   # the local date and time of the check
    except (OSError, ValueError, OverflowError):   # no file or not the expected content
        return "Last background check: none yet"   # honest: nothing is known
    if result not in ("success", "failed"):   # only the two known words are shown
        return "Last background check: none yet"   # anything else is ignored
    same_day = time.strftime("%Y-%m-%d", when) == time.strftime("%Y-%m-%d", time.localtime(now))   # was it today?
    text = "Last background check: %s, %s" % (time.strftime("%H:%M" if same_day else "%Y-%m-%d %H:%M", when), result)   # the date is added when it was not today
    if now - stamp > 660:   # older than two rounds of 5 minutes plus one minute
        text += " (overdue: is the background check running?)"   # warns instead of looking healthy
    return text   # the finished line
