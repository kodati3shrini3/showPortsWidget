# showPortsWidget

A small desktop window that shows which network ports your Linux machine is listening on, who can reach them, which program owns them and what they are for.

**[Install](#install)** · **[Uninstall](#uninstall)** · [Use](#use) · [Optional features](#optional-features) · [Troubleshooting](#troubleshooting) · [Security](#security)

## Install

**Made for:** Linux systems that use `apt`, such as Ubuntu and other Debian-based systems. apt installs what is missing: `python3`, `python3-gi` and `gir1.2-gtk-3.0` (the window), `iproute2` (the port list), `gawk`, `coreutils`, `util-linux`, `procps` (basic tools) and `libnotify-bin` (the popups); shows you the list before one confirms.

**Tested on:** Ubuntu 24.04 (ARM64).

| Step | What to do |
|---|---|
| 1. Download | From the [Releases page](https://github.com/kodati3shrini3/showPortsWidget/releases), download `showportswidget_<version>_all.deb` from the newest release. |
| 2. Install | In the folder of the download, run `sudo apt install ./showportswidget_<version>_all.deb` (keep the `./`). |
| 3. Open | Open **Show Ports** in the application menu, or run `showportswidget`. |

On the first start the tool asks whether you want a desktop icon.

To check the download before step 2, also download the `.sha256` file and run `sha256sum -c showportswidget_<version>_all.deb.sha256`. It must print `OK`.

To update, do the same steps with the newer file.

## Uninstall

| Step | What to do |
|---|---|
| 1. Stop the background check | `showportswidget-watch off` (do this first: the command is removed with the package) |
| 2. Remove the tool | `sudo apt remove showportswidget` |
| 3. Remove the desktop icon | If you created one, delete **Show Ports** from your Desktop. |

Your own files stay. Delete these folders only if you want them gone:

| Folder | What is in it |
|---|---|
| `~/.config/showPortsWidget/` | Port register and settings |
| `~/.local/share/showPortsWidget/` | Your notes |
| `~/.local/state/showPortsWidget/` | Log of the background check |

## Use

The window has three tabs. Click a column title to sort, use the search box to filter, and press **Refresh** to read again. Rest the mouse on an item for an explanation.

| Tab | What it lists |
|---|---|
| Listening ports on this system | Ports this machine listens on |
| Kubernetes-only services | Services that exist only inside Kubernetes |
| Web addresses | Addresses that answer in a browser, with a button to open them and a column for your notes |

In a terminal:

    showportswidget --text        # prints the tables
    showportswidget --urls        # prints only the web addresses
    showportswidget --conflicts   # prints only the port conflicts (exit code 3 if there is one)

## Optional features

### Background check

Checks every 5 minutes while you are logged in and shows a popup for each new port conflict.

    showportswidget-watch on     # start
    showportswidget-watch test   # show a test popup
    showportswidget-watch log    # show what it did
    showportswidget-watch off    # stop

### Port register

A file of your own that says which app owns which port: `~/.config/showPortsWidget/portsRegister.conf`. The tool warns when the live owner differs. One line per port:

    port|owner|bind|where|status|reason

| Field | Values |
|---|---|
| bind | `loopback`, `all` or a specific address |
| where | `host`, `docker`, `k3s-forward` or `clusterip` |
| status | `active`, `reserved` or `retired` |

[portsRegister.example.conf](portsRegister.example.conf) shows examples, including the optional fields for forwards and for checking that the right app answers.

The tool adds new ports to this file by itself and keeps a backup. To stop that, create an empty file named `autoAdd.off` in the same folder. To check the file, run `showportswidget --register-lint`.

### Your own names for ports

In `~/.config/showPortsWidget/knownPorts.conf`, write one line per port: `port|purpose`.

### Safe port-forward

`portForwardClaim.sh NAMESPACE SERVICE REMOTE_PORT HOST_PORT` starts `kubectl port-forward` on this machine only, and only if the port is free. Add `--dry-run` to see the command without running it. The installed script is in `/usr/share/showportswidget/`.

## Troubleshooting

| What you see | What to do |
|---|---|
| `Unable to locate package` or `Unsupported file` | Run the command in the folder of the download and keep the `./`. |
| apt says the download is "unsandboxed" | A harmless notice. The install still works. |
| The window does not open | Run `showportswidget` in a terminal and read the last lines. |
| Docker or Kubernetes names are missing | Both are optional. Your user needs permission to use them. |
| "hidden (needs admin)" | Linux hides the owner of other users' ports. This is normal. |
| No popup appears | Run `showportswidget-watch test`, and use a desktop session. |
| The background check is still there after uninstall | `systemctl --user disable --now showPortsWidgetWatch.service` |

## Security

| Topic | What the tool does |
|---|---|
| Admin rights | Needed only to install and uninstall. |
| Files written | Only in your own home folder (register, settings, notes, log, background service file), a temporary runtime folder, and the desktop icon if you ask for it. |
| Network | Sends web requests to ports on this machine and to your Kubernetes services, to see which ones answer. |
| Certificates | Not checked for these requests, because local services often use self-signed certificates. No password or cookie is sent. |
| Kubernetes | Read-only, except for a port-forward you start yourself. It uses your own kubeconfig. |
| Notes | Stored as plain text: do not put passwords in them. |

To report a problem, see [SECURITY.md](SECURITY.md).

## Run from source

For a clone of this repository. You need the programs listed under [Install](#install).

    ./showPortsWidget.sh        # open the window
    ./install.sh                # add a menu entry and desktop icon (--remove takes them away)
    ./installWatch.sh           # start the background check (--remove stops it)
    tests/securityTests.sh      # check the protections
    packaging/buildDeb.sh       # build the package from committed files (needs dpkg-deb)

## Limits

Linux only. A clash with a running `kubectl port-forward` is not detected.

## License

Apache License 2.0, see `LICENSE` and `NOTICE`. Provided as is, without warranty. The logo in `assets/logo.svg` was generated with an AI tool from the author's own inputs.
