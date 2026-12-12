#!/usr/bin/env python3
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetUrls.py: finds the web addresses on this machine; prints section, URL, application and where it runs, one tab-separated line each (read-only)
# usage: showPortsWidgetUrls.py /path/to/showPortsWidget.sh   (the shell script supplies the ports with --rows and the Kubernetes services with --k8s-rows)
import concurrent.futures   # runs the probes in parallel so the list is quick
import http.client   # plain HTTP client of the standard library
import re   # pattern for an IPv4 address
import subprocess   # runs the shell script
import ssl   # TLS support, for web pages that need HTTPS
import sys   # reads the command line

SCRIPT = sys.argv[1]   # path of showPortsWidget.sh
IPV4 = re.compile(r"^[0-9]{1,3}(\.[0-9]{1,3}){3}$")   # an IPv4 number made of four parts, the form of a Kubernetes service address
REDIRECTS = (301, 302, 303, 307, 308)   # HTTP answers that send the browser to another page
PORTS = "Program ports, not web pages"   # name of the section for addresses that answer over HTTP but not with a web page
WHERE = {"Docker containers": "Docker", "Kubernetes services": "Kubernetes", "This system": "This system"}   # where an address runs, taken from the section it was found in
ORDER = ["Docker containers", "Kubernetes services", "This system", PORTS]   # order of the sections
LOCAL_TLS = ssl.create_default_context()   # TLS settings for the local probes
LOCAL_TLS.check_hostname = False   # local services use self-signed certificates, so the name cannot match
LOCAL_TLS.verify_mode = ssl.CERT_NONE   # the certificate is not checked; only local addresses are probed and nothing secret is sent

def rows(flag):   # asks the shell script for tab-separated lines
    try:   # the script might fail or be slow
        out = subprocess.run([SCRIPT, flag], capture_output=True, text=True, timeout=60).stdout   # runs it without a shell
    except Exception:   # any failure
        return []   # no lines
    return [line.split("\t") for line in out.splitlines()]   # one list of cells per line

def candidates():   # builds the addresses to try: (section, shown URL, application, host to connect to, port)
    found = []   # result list
    seen = set()   # ports already taken, because IPv4 and IPv6 listeners repeat
    for f in rows("--rows"):   # one line per listening port
        if len(f) < 5 or not f[0].isdigit() or f[1] != "tcp" or f[2] not in ("this machine only", "all networks") or f[0] in seen:   # only complete tcp lines (five to seven fields) that answer on this machine, once per port
            continue   # skips the line
        seen.add(f[0])   # remembers the port
        purpose = f[4]   # what the port is used for
        url = "http://localhost:" + f[0]   # how the user types it in a browser
        if purpose.startswith("Docker container "):   # published by a Docker container
            found.append(("Docker containers", url, purpose[len("Docker container "):], "localhost", int(f[0])))   # application = container name
        elif purpose.startswith("Kubernetes service "):   # exposed by a Kubernetes service on the host
            found.append(("Kubernetes services", url, purpose[len("Kubernetes service "):], "localhost", int(f[0])))   # application = namespace/service
        else:   # anything else on this system
            found.append(("This system", url, purpose, "localhost", int(f[0])))   # application = purpose text
    for f in rows("--k8s-rows"):   # one line per Kubernetes service
        if len(f) != 5 or not IPV4.match(f[2]) or not f[4].isdigit() or int(f[4]) == 0:   # only services with a real address and at least one ready pod
            continue   # skips headless services, notices and stopped services
        for p in f[3].split(","):   # one entry per port such as 80/TCP
            num, _, kind = p.partition("/")   # splits number and type
            if num.isdigit() and kind == "TCP":   # only tcp ports can be web pages
                shown = "http://" + f[2] + ("" if num == "80" else ":" + num)   # port 80 is left out like in a browser
                found.append(("Kubernetes services", shown, f[0] + "/" + f[1], f[2], int(num)))   # application = namespace/service
    return found   # hands the list back

def fetch(scheme, host, port):   # sends one read-only request; returns (status, content type, first 2 KB of the body)
    if scheme == "https":   # for ports that speak TLS
        conn = http.client.HTTPSConnection(host, port, timeout=2, context=LOCAL_TLS)   # gives up after 2 seconds
    else:   # for plain HTTP
        conn = http.client.HTTPConnection(host, port, timeout=2)   # gives up after 2 seconds
    try:   # the connection is always closed afterwards
        conn.request("GET", "/", headers={"User-Agent": "showPortsWidget", "Accept": "text/html"})   # one read-only request for the front page
        resp = conn.getresponse()   # reads the answer headers
        return resp.status, (resp.getheader("Content-Type") or "").lower(), resp.read(2048)   # reads at most 2 KB of the body
    finally:   # always
        conn.close()   # closes the connection

def probe(item):   # tries one address; returns (section, URL, application, where) or None
    section, url, app, host, port = item   # unpacks the candidate
    scheme = "http"   # first try without TLS
    try:   # network errors are normal here
        result = fetch("http", host, port)   # plain HTTP attempt
    except (ConnectionRefusedError, TimeoutError):   # nothing listens, or too slow
        return None   # not listed
    except (OSError, http.client.HTTPException):   # reset or not HTTP: maybe the port speaks TLS
        result = None   # decided below
    if result is None or (result[0] == 400 and b"https" in result[2].lower()):   # the port probably needs HTTPS
        try:   # second attempt with TLS
            result = fetch("https", host, port)   # HTTPS attempt (certificate not checked, local addresses only)
            scheme = "https"   # remembers that this address needs HTTPS
        except (OSError, http.client.HTTPException):   # not TLS either
            if result is None:   # and plain HTTP gave nothing usable
                return None   # not listed
    if scheme == "https":   # shows the address the way a browser needs it
        url = "https://" + url[len("http://"):]   # swaps the prefix
        url = url[:-4] if url.endswith(":443") else url   # port 443 is left out like in a browser
    status, ctype, body = result   # unpacks the answer
    html = "text/html" in ctype or body.lstrip()[:15].lower().startswith((b"<!doctype html", b"<html"))   # does the answer look like a web page
    if status in REDIRECTS or (status == 200 and html):   # a redirect or a page: a web page
        return (section, url, app, WHERE[section])   # listed in its own section, with where it runs
    return (PORTS, url, app, WHERE[section])   # a valid HTTP answer that is not a page: a program port, still marked with where it runs

with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:   # up to 16 probes at the same time
    results = [r for r in pool.map(probe, candidates()) if r]   # keeps only the addresses that answered with HTTP
results.sort(key=lambda r: (ORDER.index(r[0]), r[2].lower(), r[1]))   # by section, then application name, then URL
for r in results:   # one line per address
    print("\t".join(r))   # section, URL, application, where
