# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetTips.py: the short tooltip texts for the cells of the window (plain words, one sentence each, no GTK, no data leaves this file)
# every function gets the values of the row under the mouse and returns one short sentence, or "" when there is nothing useful to say

import showPortsWidgetSections as grp   # the section names, so that a tip can find the name inside a title with a count

TAB1_COLUMNS = ["port", "proto", "reach", "address", "program", "check", "purpose"]   # the meaning of the seven columns of tab 1, in the order shown

REACH_TIPS = {   # tab 1, Reachable from: the words used by the collector -> what they mean and whether to act
    "this machine only": "Only programs on this computer can reach it. This is the safest setting.",   # loopback
    "all networks": "Any device that can reach this computer can try this port. Make sure you want that.",   # open to everyone
    "Tailscale network only": "Only your own Tailscale devices can reach this port.",   # tailnet
    "local link only": "Only devices on the same network segment can reach it. Normally nothing to do.",   # IPv6 link-local
    "local network discovery (multicast)": "Programs use this to find each other on your network, for example printers. Normally nothing to do.",   # multicast
    "not listening": "Nothing listens here now. The port is only kept in your local register.",   # grey row
}   # end of the reach tips

CHECK_TIPS = {   # tab 1, Check: each note text -> what it means and whether to act
    "two owners": "Two different programs use this port. Find out which one should have it.",   # live conflict
    "wrong app": "Another program answers here than the one registered. Check before you use this port.",   # identity probe mismatch
    "no answer": "The identity probe got no reply in 2 seconds. The app may be starting or stopped.",   # identity probe silent
    "identity ok": "The app answered as registered. Nothing to do.",   # identity probe fine
    "new, added to local register": "This port was new, so it was added to your local register. Check that you expect it.",   # auto-add note
    "not in local register": "Your local register has no active line for this port. Add one if you know the app.",   # hint
}   # end of the check tips

REMEMBER = " Click the arrow to open it; open sections are remembered."   # added to every section tip

SECTION_TIPS = {   # tab 1: the name of a section -> what it holds
    grp.SEC_THIS: "Ports of programs and services on this computer.",   # this system
    grp.SEC_DOCKER: "Ports published by Docker containers.",   # docker
    grp.SEC_K8S: "Ports of Kubernetes services and kubectl forwards.",   # kubernetes
    grp.SEC_TAILSCALE: "Ports that only your Tailscale devices can reach.",   # tailscale
    grp.SEC_RESERVED: "Ports kept in your local register that nothing uses now.",   # reserved
}   # end of the section tips

def section_tip(tab, title):   # a section row: what the section holds, and that open sections are remembered
    name = grp.base_name(title)   # the name without the count
    if tab == grp.TAB_PORTS:   # tab 1
        base = SECTION_TIPS.get(name, "A group of ports.")   # the words of this section
    elif tab == grp.TAB_K8S:   # tab 2: one section per namespace
        base = "Services of this namespace."   # same words for every namespace
    else:   # anything else
        base = "A group of rows."   # general words
    return base + REMEMBER   # the whole tip

def words(text):   # counts the words of a tip (used by the tests to keep every tip short)
    return len(text.split())   # words are separated by spaces

def port_tip(port, grey):   # tab 1, Port: what kind of port number this is
    if grey:   # a registered port that nothing listens on
        return "Kept in your local register, but nothing listens on this port now."   # the grey row
    if port < 1024:   # below 1024
        return "Port %d is a system port (below 1024). Normally only system services use it." % port   # system range
    if port < 32768:   # the normal range
        return "Port %d is in the normal app range. Apps you or your services start usually use it." % port   # app range
    return "Port %d is in the random range. Programs often pick such a port themselves for a short time." % port   # random range

def proto_tip(proto):   # tab 1, Proto: the kind of connection
    if proto == "tcp":   # a checked connection
        return "tcp: a steady, checked connection. Web pages, SSH and most apps use it."   # tcp
    if proto == "udp":   # a quick connection without confirmation
        return "udp: quick messages without confirmation. DNS, discovery and streaming use it."   # udp
    return "Nothing listens now, so there is no connection type yet."   # the dash of a grey row

def reach_tip(reach):   # tab 1, Reachable from
    if reach in REACH_TIPS:   # one of the known words
        return REACH_TIPS[reach]   # its meaning
    return "Reachable only through this specific address." if reach else ""   # the collector shows a specific address as it is

def address_tip(address):   # tab 1, Address: what the exact address means
    if address in ("", "-"):   # a grey row
        return "No address, because nothing listens here now."   # nothing
    if address == "127.0.0.1" or address == "[::1]":   # the two loopback addresses
        return "%s is the loopback address: only this computer can reach it." % address   # loopback
    if address.startswith("127."):   # other loopback addresses, for example the local DNS helper
        return "A loopback address: only this computer can reach it."   # loopback
    if address == "0.0.0.0":   # every IPv4 address
        return "0.0.0.0 means every IPv4 address of this computer."   # all IPv4
    if address == "[::]":   # every IPv6 address
        return "[::] means every IPv6 address of this computer."   # all IPv6
    if address == "*":   # every address
        return "* means every address of this computer, IPv4 and IPv6."   # all
    if address.startswith("100."):   # a Tailscale IPv4 address
        return "Your Tailscale (IPv4) address. Only your Tailscale devices reach it."   # tailnet
    if address.startswith("[fd7a:"):   # a Tailscale IPv6 address
        return "Your Tailscale (IPv6) address. Only your Tailscale devices reach it."   # tailnet
    if address.startswith("[fe80:"):   # IPv6 link-local
        return "A link-local IPv6 address: only the same network segment can reach it."   # link-local
    first = address.split(".")[0]   # the first number of an IPv4 address
    if first.isdigit() and 224 <= int(first) <= 239:   # IPv4 multicast addresses are 224 to 239
        return "A multicast address: a group message on the local network."   # multicast
    return "The address this port listens on."   # anything else

def program_tip(program):   # tab 1, Program
    if program.startswith("hidden"):   # Linux hides the name
        return "Linux shows this program name only to an administrator. The Purpose column gives a hint."   # hidden
    if program.startswith("kubectl"):   # a port-forward process
        return "A kubectl port-forward process. The number is its process id."   # forward
    if program in ("", "-"):   # a grey row
        return "No program, because nothing listens here now."   # nothing
    return "The program that opened this port."   # a visible name

def check_tip(check, grey):   # tab 1, Check: one sentence per note, joined
    if not check:   # no note
        return "Nothing to check for this port." if not grey else "Nothing to check: this port is not listening."   # no warning
    parts = [CHECK_TIPS[n] for n in check.split("; ") if n in CHECK_TIPS]   # the meaning of each note
    return " ".join(parts)   # all meanings in one text

def purpose_tip(purpose, grey):   # tab 1, Purpose
    if grey or purpose.startswith("Registered, not running") or purpose.startswith("Reserved for"):   # a grey row
        return "Kept in your local register. Nothing listens now, so do not give this port to another app."   # grey
    if purpose.startswith("⚠ CONFLICT"):   # a conflict row
        return "Conflict: this port has two owners or the wrong app. Fix it before you start the app that fails."   # conflict
    if purpose.startswith("Docker container "):   # a Docker container
        return "A Docker container publishes this port."   # docker
    if purpose.startswith("Kubernetes service "):   # a Kubernetes service
        return "A Kubernetes service opens this port on this computer."   # kubernetes
    if purpose.startswith("kubectl forward"):   # a port-forward
        return "A kubectl port-forward tunnels a cluster service to this computer."   # forward
    if purpose.startswith("Tailscale serve"):   # a tailnet forward
        return "Tailscale forwards this port to your Tailscale devices."   # tailnet
    if purpose.startswith("Tailscale"):   # the Tailscale program itself
        return "Tailscale itself, the private network between your devices."   # tailscale
    if purpose.startswith("usually:"):   # a guess from the number
        return "A guess from the port number. The real program may differ."   # guess
    if purpose.startswith("used by"):   # only the program is known
        return "Linux names the program, but nothing more is known."   # program only
    if purpose.startswith("unknown"):   # nothing is known
        return "The owner is hidden without admin rights. Check the Program column or ask an administrator."   # unknown
    return "Your own note for this port."   # a note from knownPorts.conf

def tab1_tip(column, row):   # tab 1: column = index of the shown column, row = the data of the row [port, proto, reach, program, purpose, grey, colour, address, check]
    name = TAB1_COLUMNS[column]   # which column
    port, proto, reach, program, purpose, grey, _colour, address, check = row[:9]   # the values of the row
    if name == "port":   # Port
        return port_tip(port, grey)   # its tip
    if name == "proto":   # Proto
        return proto_tip(proto)   # its tip
    if name == "reach":   # Reachable from
        return reach_tip(reach)   # its tip
    if name == "address":   # Address
        return address_tip(address)   # its tip
    if name == "program":   # Program
        return program_tip(program)   # its tip
    if name == "check":   # Check
        return check_tip(check, grey)   # its tip
    return purpose_tip(purpose, grey)   # Purpose

def tab2_tip(column, row):   # tab 2: column = index (Namespace, Service, Address, Ports, Ready backends), row = [namespace, service, address, ports, ready, ready number, notice flag]
    if row[6]:   # the notice row has no meaning to explain
        return ""   # no tip
    if column == 0:   # Namespace
        return "Namespace %s: a folder that groups related Kubernetes things." % row[0]   # namespace
    if column == 1:   # Service
        return "Service %s: other programs in the cluster use this name to reach the app." % row[1]   # service
    if column == 2:   # Address
        if row[2].startswith("headless") or row[2] in ("", "None"):   # no single address
            return "Headless: there is no single address. Callers find the pods directly."   # headless
        return "A private address. It works on this computer and inside the cluster, not from other devices."   # cluster address
    if column == 3:   # Ports
        return "Cluster-internal ports, written number/type. Nothing is opened on this computer."   # ports
    if row[5] == 0:   # no ready copy
        return "0 ready copies: nobody answers behind this service. Normal when its app or model is stopped."   # not ready
    if row[5] > 0:   # some ready copies
        return "%d ready copies of the app can answer this service." % row[5]   # ready
    return ""   # unknown count

def tab3_tip(column, row):   # tab 3 (other than Open, pencil and truncated notes): column = index in URL_HEADERS, row = the data of the tree row [text, url, app, section flag, weight, icon, editable, note, pencil, where, grey flag, colour]
    if row[3]:   # a section title
        if column == 0:   # only the first column explains the section
            return "Addresses from one source." + REMEMBER   # section
        return ""   # no tip
    where = row[9]   # the Where text of the row
    if column == 0:   # Section / #
        return "The running number of this address."   # number
    if column == 1:   # URL
        if row[10] and row[9].startswith("⚠"):   # a conflict row
            return "The port that is in conflict. Fix it before you start the app that fails."   # conflict
        if row[10]:   # a reserved row
            return "A registered port that nothing listens on now, so there is nothing to open."   # reserved
        if row[1].startswith("https"):   # a secure address
            return "A secure page. The browser may warn if the certificate is self-made."   # https
        if row[1].startswith("http://localhost"):   # this computer
            return "Opens on this computer only. localhost means this computer."   # localhost
        if row[1].startswith("http://10."):   # a private Kubernetes address
            return "A private Kubernetes address. It works on this computer only."   # cluster
        return "The address to type into a browser on this computer."   # other
    if column == 3:   # Where
        if where.startswith("⚠"):   # a conflict row
            return "Conflict: two owners or the wrong app. See the Check column in the first tab."   # conflict
        if where == "Docker":   # a container
            return "A Docker container publishes this address."   # docker
        if where == "Kubernetes":   # a cluster service
            return "A service inside the Kubernetes cluster."   # kubernetes
        if where == "K3s forward":   # a port-forward
            return "A kubectl port-forward tunnels a cluster service to this computer."   # forward
        if where == "This system":   # a program on the machine
            return "A program on this computer."   # host
        return ""   # unknown source
    if column == 4:   # Application
        if row[10] and where.startswith("⚠"):   # a conflict row
            return "What is wrong with this port, in plain words."   # conflict
        if where == "Docker":   # a container
            return "The name of the Docker container."   # docker
        if where == "Kubernetes":   # a cluster service
            return "Namespace and name of the Kubernetes service."   # kubernetes
        return "What runs behind this address."   # other
    if column == 6 and not row[7] and not row[10]:   # My Notes with no note yet
        return "No note yet. Click the pencil to add one."   # empty note
    return ""   # nothing to say

BAR_TIPS = {   # the red bar: the kind of conflict -> what to do
    "register": "Your local register gives one port to two owners. Edit the register so each port has one owner.",   # register conflict
    "owner": "The app on this port is not the one your register names. Fix it before you start the app that fails.",   # owner conflict
    "owners": "Two different programs use one port. Stop one of them or move it to another port.",   # two owners
    "programs": "Two programs listen on one port. Stop one of them or move it to another port.",   # two programs
    "probe": "Another program answers on this port than the one registered. Check before you use it.",   # wrong app
}   # end of the bar tips

def bar_tip(kinds):   # the red bar: the advice for the kinds of conflict that exist now (at most two, in a stable order)
    parts = [BAR_TIPS[k] for k in ("probe", "owners", "owner", "register", "programs") if k in kinds]   # the matching advice
    return " ".join(parts[:2]) if parts else "A port conflict. Fix it before you start the app that fails."   # a general text when no kind matches

def title_tip(listening, reserved, k8s, conflicts):   # the title bar: what the numbers mean
    text = "%d listening ports (IPv4 and IPv6 count separately)." % listening   # the first count
    if reserved:   # grey rows exist
        text += " %d more are only in your local register (grey)." % reserved   # the second count
    text += " %d services exist only inside Kubernetes." % k8s   # the third count
    if conflicts:   # a conflict exists
        text += " A red conflict needs your attention."   # the warning
    return text   # the whole tip

REFRESH_TIP = "Read all ports again. Ports your local register does not know yet are added to it."   # the Refresh button
CLOSE_TIP = "Close this window. Nothing is changed."   # the Close button
