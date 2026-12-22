# showPortsWidget

A small desktop window that lists every network port your Linux machine is listening on, who can reach it, which program owns it and what it is for. A second tab lists the services that exist only inside Kubernetes (no real port on this system). A third tab lists the web addresses that answer on this machine, with an icon to open each one in your browser and a column for your own notes. It does not change your system: the only thing it writes is your notes file, and it only sends plain web requests to your own local addresses to see which ones answer.

| Column | Meaning |
|---|---|
| Port, Proto | Port number and protocol (tcp or udp) |
| Reachable from | This machine only, all networks, Tailscale network only, and so on |
| Program | The program that owns the port (some owners need admin rights to be visible) |
| Purpose | Found from Docker containers, Kubernetes services, your own notes, a built-in table of well-known ports, or the program name, in that order |

## Install (Ubuntu and other Debian-based systems)

Three steps. You need your administrator password once.

**Tested on:** Ubuntu 24.04 (ARM64).

**Made for:** Linux systems that use `apt`, such as Ubuntu and other Debian-based systems. apt installs what is missing: `python3`, `python3-gi` and `gir1.2-gtk-3.0` (the window), `iproute2` (the port list), `gawk`, `coreutils`, `util-linux`, `procps` (basic tools) and `libnotify-bin` (the popups); shows you the list before one confirms.

| Step | What to do |
|---|---|
| 1. Download | Open the [Releases page](https://github.com/kodati3shrini3/showPortsWidget/releases), pick the newest release and download the file `showportswidget_<version>_all.deb` (and, if you want to check it, the `.sha256` file next to it). The same file works on ARM64 and x86. |
| 2. Install | Open a terminal in the folder of the download and run `sudo apt install ./showportswidget_<version>_all.deb` (keep the `./`). apt shows what it adds and asks for a Y. Missing parts such as `python3-gi` come from the official Ubuntu archive. |
| 3. Use | Open **Show Ports** in the application menu, or run `showportswidget` in a terminal. |

**Desktop icon:** when you start the installed tool for the first time, it asks whether you want one. **Yes** creates it, **No** is remembered, and closing the question asks again next time. It never replaces an existing file. To add it later: `/usr/share/showportswidget/showPortsWidgetDesktopIcon.sh add`. Removing the package does not remove the icon; delete it from your Desktop yourself.

Optional check before step 2: put the `.deb` and the `.sha256` file in one folder and run `sha256sum -c showportswidget_<version>_all.deb.sha256`; it must print `OK`.

Optional popups for new port conflicts, every 5 minutes while you are logged in (no admin rights needed):

    showportswidget-watch on     # starts the quiet background check
    showportswidget-watch test   # shows one harmless test popup
    showportswidget-watch log    # shows what the check did
    showportswidget-watch off    # stops it

To remove the tool: run `showportswidget-watch off` first (if you switched it on), then `sudo apt remove showportswidget`. Your own files stay in your home folder: the register in `~/.config/showPortsWidget/`, the notes in `~/.local/share/showPortsWidget/myData/` and the log in `~/.local/state/showPortsWidget/`. Delete them yourself if you want them gone.

If something does not work:

| What you see | What to do |
|---|---|
| `Unable to locate package` or `Unsupported file` | The `./` in front of the file name is missing, or you are not in the folder of the download. |
| apt says the download is "unsandboxed" or the file cannot be accessed by the `_apt` user | A harmless notice when the file is in your home folder. The install still works. |
| The window does not open | Run `showportswidget` in a terminal and read the last lines. Check that `python3-gi` and `gir1.2-gtk-3.0` are installed: `dpkg -l python3-gi gir1.2-gtk-3.0`. |
| The Docker or Kubernetes names are missing | Docker and `kubectl` are optional. Without access to them the tool still shows the ports. For Docker, your user needs to be allowed to use it. |
| Some programs show "hidden (needs admin)" | Linux hides the owner of ports of other users. This is normal. |
| No popup appears | Run `showportswidget-watch test`. If it shows nothing, install `libnotify-bin` (`sudo apt install libnotify-bin`) and use a desktop session. |
| The background check still exists after removing the tool | It skips quietly because the program is gone. Remove it with `systemctl --user disable --now showPortsWidgetWatch.service`. |

You can also run the tool straight from a clone of this repository, without installing anything: see [Use](#use) and [Requirements](#requirements).

To build the package yourself from a clone: commit your work, then run `packaging/buildDeb.sh` (needs `dpkg-deb`). The result is in `dist/`.

## The three tabs

| Tab | What it lists | Visible to the operating system? |
|---|---|---|
| Listening ports on this system | Real ports this system listens on, from Docker, Kubernetes (k3s), Tailscale and the system (columns above), in sections: This system, Docker containers, Kubernetes, Tailscale and Reserved, not listening | Yes |
| Kubernetes-only services (virtual ports) | Services with a private (virtual) address that exist only inside Kubernetes. In one section per namespace. Columns: Namespace, Service, Address, Ports, Ready backends (running copies ready to answer; 0 means nobody stands behind the service) | No, they open no real port |
| Web addresses | Addresses that answer as a web server, in sections: Docker containers, Kubernetes services, This system, and Program ports, not web pages (addresses that answer with plain text or an error instead of a web page, meant for other programs; they get a document icon instead of the browser icon). Like every tab, all sections start closed (see Sections). Columns: Section / #, URL, Open (icon that opens the address in your browser), Where (Docker, Kubernetes or This system), Application, Edit (pencil), My Notes | Both kinds |

Rest the mouse on a column title, a tab name, a browser or document icon, a pencil icon, a section title, the Program ports heading, a note that is cut off or the search box for a plain-language explanation.

## Sections

Every tab is grouped in sections, and each section title shows how many rows it holds.

| Behaviour | Details |
|---|---|
| Closed at the start | On the very first start every section is closed. |
| Remembered | Open a section and it is open again after Refresh and after a restart. Close it and it stays closed. |
| Search | While you type in a search box, the sections that hold a match open and the others disappear. A section title then says how many rows match, for example `This system (2 of 37)`. When you clear the box, the sections return to what you left open. |
| Conflicts | A section that holds a conflict (a red row) is open while the conflict exists. This is not remembered. |
| Sorting | Click a column title to sort the rows inside each section. The sections keep their order. |

The choice is saved in `sectionsOpen.conf` in your own config folder (`~/.config/showPortsWidget/`), as a private file (mode 600).
It holds only the tab and the section names, never ports, addresses or notes, and it is not part of the repository.
Delete the file to close everything again.

## Use

From a clone of this repository (an installed package uses the command `showportswidget` instead):

    ./showPortsWidget.sh          # opens the window with three tabs: sortable columns (click a title), a port number search on the first two tabs (digits only, up to 65535) and a search box on the third; Refresh reads everything again
    ./showPortsWidget.sh --text   # prints the same tables in the terminal, with the list of web addresses at the end
    ./showPortsWidget.sh --urls   # prints only the web addresses, grouped in sections, in the terminal

To create a desktop icon and a menu entry for this tool only, run `./install.sh` (use `./install.sh --remove` to take them away again, `--dry-run` to see what it would do).

## Requirements

The installation package (see Install) brings the required parts with it. This list is for running from a clone.

| Software | Needed for |
|---|---|
| `ss` (iproute2), `awk`, `sort` | Required |
| `python3-gi` with GTK 3 (`gir1.2-gtk-3.0`) | The window with sorting and port search |
| `zenity` | A simpler fallback window (no sorting or search) when Python GTK is missing; without both, the table is printed in the terminal |
| `docker`, `kubectl` | Optional: container and service names as purposes, and the Kubernetes-only services tab |
| `python3` | The web address finder of the third tab |
| `notify-send` (Ubuntu: `libnotify-bin`), `systemctl` | Optional: the popups and the service of the quiet background check |

## Port register (optional)

Create `~/.config/showPortsWidget/portsRegister.conf` with one line per port: `port|owner|bind|where|status|reason`. The file stays on your machine and is never part of this repository; `portsRegister.example.conf` shows the format with made-up entries. Blank lines and lines starting with `#` are ignored.

| Field | Meaning |
|---|---|
| port | 1 to 65535 |
| owner | The app that owns the port (a container name, a service name or a program name) |
| bind | Where it should listen: `loopback` (this machine only), `all`, or a specific address |
| where | `host`, `docker` (published by Docker), `k3s-forward` (a kubectl port-forward) or `clusterip` (exists only inside Kubernetes, so it cannot clash with a host port) |
| status | `active` (in use), `reserved` (kept free for a planned use) or `retired` (free again) |
| reason | A short text |
| target | Optional seventh field, only for `k3s-forward` lines: `namespace/service:port` that the forward points to. `--register-lint` checks its form. |
| probePath, expectedWord | Optional eighth and ninth fields for the identity probe (see below); both are needed together. |

Registered ports that nothing listens on appear as grey rows in the first and the third tab, so a stopped app's port is not mistaken for a free one. `./showPortsWidget.sh --register-lint` checks the file and reports skipped lines and ports that have two owners.

## Port conflicts

The tool compares the ports that listen right now with your register and warns in three places: red rows (with the word CONFLICT), a red bar at the top of the window, and a warning dialog. The dialog opens at start and after Refresh, and the open window checks again every 60 seconds. It opens again only when the set of conflicts has changed, so the same conflict does not pop up over and over. The red rows and the bar stay until the conflict is gone.

| Kind | What it means |
|---|---|
| register | Your register gives one port to two different owners (retired and `clusterip` lines do not count) |
| owner | A Docker container or Kubernetes service listens on a port that your register gives to a different owner |
| programs | Two different programs are visible on the same port and protocol |

The tool only calls a conflict when it can name the live owner with certainty (a Docker container or a Kubernetes service). Where the owner is hidden (programs of other users need admin rights) or only a guess, it stays silent instead of raising a false alarm. A `kubectl port-forward` is not named yet, so a clash with a forward is not detected by this check.

`./showPortsWidget.sh --conflicts` prints only the conflicts, and `--text` prints them first. Both end with exit code 3 when a conflict exists, so a script can react to it.

## Safe port-forward

`./portForwardClaim.sh NAMESPACE SERVICE REMOTE_PORT HOST_PORT` starts `kubectl port-forward` only after it has checked that the host port is free and that your register does not give it to another app. It always binds the forward to the loopback address (`--address` with the IPv4 loopback value), so the forward stays on this machine, and it prints the exact command before it runs. Add `--dry-run` to run the checks and see the command without starting anything. There is no option to force it.

| Situation | Result |
|---|---|
| Something already listens on the port | Refused (exit code 3) |
| The register gives the port to another owner, or for another target | Refused (exit code 3) |
| The port is not in the register | Starts, and says that a register line would help |
| Another start already holds the port | Refused (exit code 3) |

The owner in your register must be part of `namespace/service`, the same rule the conflict check uses. While a forward runs, a small claim file in the runtime folder (`$XDG_RUNTIME_DIR`) records it; it is removed when the forward ends and is emptied at every restart. Ctrl+C stops the forward and gives the claim back. A short start line outside the repository, with your own names and ports in it, is the place for your own shortcuts.

## Every owner of a port

Each listening socket has its own row, so the IPv4 and the IPv6 door of one port can be seen separately, even when two different programs hold them.

| Column | Meaning |
|---|---|
| Address | The exact address of the door, for example `127.0.0.1`, `[::1]`, `0.0.0.0` or `[::]`. |
| Program | For a `kubectl` forward the process number is added, so two forwards can be told apart. |
| Check | `two owners`: two different known programs use the same port (shown red, with the bar and the dialog). `not in local register`: the local register on this system does not know this port, for example because its line is marked retired (a hint only). `new, added to local register`: the port was not in the local register, so it was added automatically just now (shown once). |

A forward started with `portForwardClaim.sh` shows its target in the Purpose column. The target is read from the claim file only while the process number in the file is the process that really listens; an old claim file is ignored. For other forwards only the name of the starting program is shown, never its arguments.

## The local register fills itself

The port register is a file on your own machine (the local register on this system). Each time the window opens or Refresh is pressed, every listening port that has no line in it yet is added in one pass, so you do not have to type them. The first start creates the file. The new ports show `new, added to local register` once in the Check column and are normal from the next refresh on.

| Rule | Detail |
|---|---|
| New line | `port|owner as shown|bind|where|active|first seen <date> (added automatically)` |
| Never changed | Existing lines are never edited or removed. A port that already has a line, even a retired one, is not added again. |
| Not added | A port with two different known owners is a conflict, not a new port. |
| Backup | Before every write one backup `portsRegister.conf.auto-<date>-<time>` is made next to the register. The newest 5 are kept; only files with exactly this name pattern are ever deleted. |
| Local only | The register and its backups stay on your machine and never go into this repository. The terminal modes and the quiet 60-second check of the open window never write; the optional background check does (see Quiet background check). |
| Off switch | Create an empty file named `autoAdd.off` next to the register to stop adding. |

A port that you do not know about is added as well, so look at the Check column now and then. If you do not want that, use the off switch and add lines by hand.

## Identity probe (optional)

For a port with a probe path and an expected word in the register, the window asks the app on that port one question and checks that the reply holds the word. Example line: `59902|exampleApi|loopback|host|active|reason||/health|exampleApi` (the empty seventh field means no target).

| Result in the Check column | Meaning |
|---|---|
| `identity ok` | The reply contains the expected word. |
| `wrong app` | Something answered, but without the word. Shown as a red conflict, with the bar and the dialog. |
| `no answer` | Nobody answered within 2 seconds. A hint only. |

The probe is opt-in per port and never contacts anything else. It sends one plain GET request to this machine only (`127.0.0.1` or `[::1]`), without login, cookies, proxy or redirects, and reads at most 64 KB. It runs only when the window opens or Refresh is pressed; the quiet 60-second check of the open window reuses the last result, the optional background check probes once per run (every 5 minutes), and the terminal modes never probe. Choose a path that answers without a login, because a login page that lacks the word counts as `wrong app`. A port that listens only on a Tailscale or network address is not probed.

## Tooltips

Rest the mouse on a cell, a button, the red bar or the window title and a short tip appears.
Each tip is one sentence. It says what the value means and whether you need to act.
The tip depends on the value: port 22, a port above 32767 and a grey row each get their own words.
Section titles have a tip too, and it says that open sections are remembered.
The texts live in `showPortsWidgetTips.py`; they contain no personal data.

## Quiet background check (optional)

A small background process can run the check without a window, every 5 minutes, while you are logged in.
It stays running, so you can see it in your system monitor (search for `showPortsWidgetWatch`).
If it is ended or killed there, it starts again after a few seconds. If it is frozen there ("Stop"), it is killed and started again after about a minute.
The window shows the time and result of the last check.

| What it does | Details |
|---|---|
| Looks for conflicts | The same check as the red bar, including the identity probe of the ports you opted in. |
| Warns once | A new conflict gives one critical desktop popup that stays until you close it. The same conflict does not warn again. When it is gone and comes back, it warns again. At most 3 popups per run; more are summed up in one. |
| Fills the local register | New ports are added with the same safety rules as the window (one backup before each write, newest 5 kept, private file). Each added port gets one line in the log. `autoAdd.off` switches this off here too. |
| Keeps a log | `watch.log` in `~/.local/state/showPortsWidget/` (private, at most 500 lines). It is not part of the repository. |

Switch it on, look at it, and switch it off (no admin rights needed):

    ./installWatch.sh --dry-run   # shows what would be created, changes nothing
    ./installWatch.sh             # creates a systemd user service and starts it
    ./showPortsWidgetWatch.sh --test-notify   # shows one harmless test popup
    tail ~/.local/state/showPortsWidget/watch.log   # what the check did
    ./installWatch.sh --remove    # stops the process and removes its unit file

Popups need `notify-send` (Ubuntu: package `libnotify-bin`) and a desktop session.
A systemd user service stops when you log out, unless lingering is enabled for your user (`loginctl enable-linger`); this tool does not switch that on.
Without a popup the conflict is still written to the log and shown as the red bar the next time you open the window.

## Security

Run `tests/securityTests.sh` to check that the protections are still in place. To report a problem, see [SECURITY.md](SECURITY.md).

## Your own notes (optional)

Create `~/.config/showPortsWidget/knownPorts.conf` with one line per port, `port|purpose`, for example `8080|My test web server`. This file stays on your machine.

In the Web addresses tab, click the pencil in the Edit column to write a note for an address (up to 250 characters; Enter saves, Esc cancels). A note that is longer than its column shows in full when you rest the mouse on it. Notes are saved in a `myData` folder next to the tool (when you installed the package: in `~/.local/share/showPortsWidget/myData/`) and are tied to the application name and port, so they survive when a Kubernetes address changes. The folder is excluded by `.gitignore`, so your notes never go to Git. Notes are stored as plain text: do not put passwords or other secrets in them.

## Limits

Without admin rights the Program column shows "hidden (needs admin)" for ports owned by other users. The purpose column still works for those through the other sources.

The Kubernetes-only tab reads the cluster with `kubectl` (read-only, using your own `~/.kube/config` when `KUBECONFIG` is not set). If the cluster is stopped or not reachable, the tab shows a notice instead of rows.

The web address finder only tries addresses of this machine, its containers and its Kubernetes services. Each one gets a plain web request first and, if that fails, an encrypted one without a certificate check, because local services often use self-signed certificates. A page counts as a web page when it answers with HTML or a redirect; any other valid answer goes to "Program ports, not web pages"; no answer means it is not listed. Only the main address (`/`) of each port is tried, so a web interface that answers "not found" there would also land in Program ports. For example, a management tool has a web interface (a web page) and may also have an internal agent port (a program port).

## Platforms

Linux only for now (tested on ARM64). Windows and macOS are not supported yet.

## Status

Tested on Ubuntu 24.04 (ARM64). Provided as is, without warranty (see the license).

## Logo

The logo in `assets/logo.svg` was generated with an AI tool from the author's own inputs.

## License

Apache License 2.0, see `LICENSE` and `NOTICE`.
