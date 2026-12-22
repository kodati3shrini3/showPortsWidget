#!/usr/bin/env python3
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetWindow.py: the window of showPortsWidget (read-only tables, sortable columns, port number search, three tabs)
# usage: showPortsWidgetWindow.py /path/to/showPortsWidget.sh   (the shell script supplies the rows with --rows and --k8s-rows)
import os   # builds file paths for the logo
import subprocess   # runs the shell script that collects the ports
import sys   # reads the command line
import threading   # reads the data in the background so the window stays responsive
import time   # the current time, for the line about the background check
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # lets the window find its sibling file with the tooltip texts
import showPortsWidgetTips as cell_tips   # the short tooltip texts of the cells
import showPortsWidgetSections as grp   # the sections of the tabs and the memory of the sections that were left open
import gi   # PyGObject, the Python binding of GTK
gi.require_version("Gtk", "3.0")   # asks for GTK 3
from gi.repository import Gtk, Gdk, GLib, GdkPixbuf, Pango   # GTK widgets, the GLib main loop helpers, the image loader and the text layout helpers

SCRIPT = sys.argv[1]   # path of showPortsWidget.sh, given by the shell script
ICON_HELPER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "showPortsWidgetDesktopIcon.sh")   # decides about and creates the desktop icon
MAX_PORT = 65535   # highest valid port number
LOGO_HEIGHT = 24   # height of the logo in pixels, about the height of the capital letters of the first line
HEADERS = ["Port", "Proto", "Reachable from", "Address", "Program", "Check", "Purpose"]   # column titles of tab 1
K8S_HEADERS = ["Namespace", "Service", "Address", "Ports", "Ready backends"]   # column titles of tab 2
TIPS = [   # plain-language explanation of each column of tab 1
    "The door number a program listens on. Like a room number in a hotel.",   # Port
    "The kind of connection. tcp is a phone call (a steady, checked connection). udp is a postcard (quick, no confirmation).",   # Proto
    "Who can knock on this door: this machine only, the Tailscale network only, or all networks (anyone who can reach this computer).",   # Reachable from
    "The exact address the door is on. 127.0.0.1 is the IPv4 loopback and [::1] the IPv6 loopback (both this machine only); 0.0.0.0 and [::] mean every address. One port can have separate IPv4 and IPv6 doors, and they may belong to different programs.",   # Address
    "The program that has opened this door. hidden (needs admin) means Linux shows the name only to an administrator. A kubectl forward shows its process number.",   # Program
    "A note for this door. two owners: two different known programs use this port. wrong app: the app on this port did not give the expected answer. no answer: the identity probe got no reply. identity ok: the expected answer came. not in local register: the local register on this system does not know this port (for example it is retired there). new, added to local register: this port was not in the local register on this system, so it was added automatically just now; it is a normal port from the next refresh on.",   # Check
    "What the door is used for: a Docker container, a Kubernetes service, a well-known service or your own note.",   # Purpose
]   # end of the tab 1 explanations
K8S_TIPS = [   # plain-language explanation of each column of tab 2
    "A folder inside Kubernetes that groups related things, for example monitoring or one model.",   # Namespace
    "The name that other programs inside Kubernetes use to reach an app, like an entry in an address book.",   # Service
    "The private number of the service. It works only inside Kubernetes. headless (no address) means there is no single number; callers find the individual pods directly.",   # Address
    "The doors of the service, written as number/type, for example 80/TCP.",   # Ports
    "How many running copies of the app (pods) are ready to answer. 0 means nobody is behind this service, for example when a model is stopped.",   # Ready backends
]   # end of the tab 2 explanations
TAB_TIPS = [   # explanation of the two tab names and the search box
    "Real ports this system is listening on, from Docker, Kubernetes (k3s), Tailscale and the operating system. The Reachable from column shows who can connect.",   # tab 1
    "Services that exist only inside Kubernetes. Each has a private (virtual) address and ports, but no real port is opened on this system, so nothing outside the cluster can reach them.",   # tab 2
    "Type a port number. Only digits are accepted, from 0 to 65535. The first two tabs show only ports that start with these digits.",   # search box
]   # end of the other explanations
URL_HEADERS = ["Section / #", "URL", "Open", "Where", "Application", "Edit", "My Notes"]   # column titles of tab 3
URL_MODEL_COLS = [0, 1, 5, 9, 2, 8, 7]   # which data column feeds each shown column (the Open column shows an icon whose name is in data column 5; My Notes shows data column 7)
OPEN_ICONS = ["web-browser-symbolic", "external-link-symbolic", "document-open-symbolic", "go-next-symbolic"]   # candidate icon names for the Open column, best first
HERE = os.path.dirname(os.path.realpath(__file__))   # the folder of the program files
STATUS_FILE = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "showPortsWidget", "lastCheck")   # written by the background check after each run
NOTES_FILE = os.path.join(grp.notes_folder(HERE, os.access(HERE, os.W_OK), os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")), "myNotes.txt")   # your own notes, one line each: key, a tab, the note; the myData folder is ignored by Git and blocked by the pre-push check
NOTE_MAX = 250   # most characters a note may have
NOTE_ICONS = ["document-edit-symbolic", "accessories-text-editor-symbolic", "text-editor-symbolic", "gtk-edit"]   # candidate icon names for the edit button, best first
NOTES_EDIT_TIP = "Edit note (up to 250 characters). Click to type; Enter saves, Esc cancels."   # tooltip of the pencil
PORTS_TITLE = "Program ports, not web pages"   # start of the title of the section for addresses that answer but are not web pages; must match the finder
TEXT_ICONS = ["text-x-generic-symbolic", "text-x-generic", "document-properties-symbolic", "dialog-information-symbolic"]   # candidate icon names for program ports (a document), best first
TIP_PAGE = "Open in your browser"   # tooltip of the Open icon of a web page
TIP_PORT = "Opens in your browser, but this address answers with text or an error, not a web page."   # tooltip of the Open icon of a program port
TIP_SECTION = "Addresses that answer with text or an error instead of a web page. They are meant for other programs, not for you. You can still open one, but expect text or an error."   # tooltip of the program ports heading
URL_WIDTHS = [260, 340, 70, 120, 300, 60, 300]   # starting widths of the seven columns of tab 3 (Where is wider now)
RESERVED_TITLE = "Reserved, not listening"   # start of the title of the section of registered ports that do not listen; must match the text built in fill_urls
RESERVED_WHERE = {"host": "This system", "docker": "Docker", "k3s-forward": "K3s forward"}   # words for the Where column of a registered port
GREY = "#8a8a8a"   # text colour of the rows of registered ports that do not listen
RED = "#e53935"   # text colour of the rows that belong to a port conflict
CHECK_SECONDS = 60   # how often the open window quietly checks for port conflicts
CONFLICT_WORD = "\u26a0 CONFLICT: "   # written in front of the Purpose of every row of a conflicting port, so the warning does not depend on colour alone
CONFLICT_TITLE = "Port conflicts, check now"   # start of the title of the conflict section of tab 3; must match the text built in fill_urls
BAR_MAX = 4   # most conflicts named in the red bar
BAR_CSS = b".conflictbar, .conflictbar * { background-image: none; background-color: #b71c1c; } .conflictbar label { color: #ffffff; font-weight: bold; }"   # style rules: solid red bar with white bold text, so the bar stands out in every desktop theme
TIP_CONFLICT = "Two apps want the same port, or an app uses a port that your register gives to another app. Fix this before you start the app that fails. The affected rows are red in the other lists."   # tooltip of the conflict heading

def colour(code):   # turns "#rrggbb" into a colour object that a table cell can use
    rgba = Gdk.RGBA()   # an empty colour
    rgba.parse(code)   # fills it from the text
    return rgba   # hands it back

GREY_RGBA = colour(GREY)   # grey as a colour object
RED_RGBA = colour(RED)   # red as a colour object

def parse_conflicts(text):   # turns the tab-separated output of --conflicts into a list of (port, kind, text)
    found = []   # the result
    for line in text.splitlines():   # one line per conflict
        f = line.split("\t")   # splits into cells
        if len(f) == 3 and f[0].isascii() and f[0].isdigit():   # only complete lines with a numeric port
            found.append((int(f[0]), f[1], f[2]))   # keeps the conflict
    return found   # hands the list back

def url_port(url):   # the port written in an address, or 0 when there is none
    host = url.split("://", 1)[-1].split("/")[0]   # host and port part of the address
    tail = host.rsplit(":", 1)[-1]   # what follows the last colon
    return int(tail) if ":" in host and tail.isdigit() else 0   # the number, or 0
TIP_RESERVED = "Ports from your own port register (portsRegister.conf) that nothing listens on right now. They are kept for a stopped or planned app, so do not give them to another app."   # tooltip of the reserved heading
URL_TIPS = [   # plain-language explanation of each column of tab 3
    "A section title with the number of addresses in it, or the running number of an address. Click the arrow at the left of a title to open or close the section.",   # Section / #
    "The address to type into a browser on this machine. localhost means this machine. A number such as 10.x.x.x is a private Kubernetes address that works only here. https means the page needs a secure connection, so the browser may warn about its certificate.",   # URL
    "Click the icon in a row to open that address in your browser. It opens in the browser on this computer. The browser icon marks a web page; the document icon marks a program port, which still opens but shows text or an error.",   # Open
    "Where this address runs: Docker (a container), Kubernetes (a service in the cluster) or This system (a program on this machine).",   # Where
    "What is behind the address: a Docker container name, a Kubernetes namespace and service, or a short description of the program.",   # Application
    "Click the pencil to write or change the note of this row (up to 250 characters). Enter saves, Esc cancels.",   # Edit
    "Your own note for this address, up to 250 characters (about 120 fit on one line). Click the pencil in the Edit column to write or change it. Notes are saved on this computer only, in the myData folder, and never go to GitHub.",   # My Notes
]   # end of the tab 3 explanations
URL_TAB_TIP = "Web pages and web services you can open in a browser on this machine. Each listening port and each Kubernetes service is tried once. Web pages come first; program ports, which answer with text or an error and are meant for other programs, are closed at the end."   # explains tab 3
URL_SEARCH_TIP = "Type part of a name, an address or a note. Only matching addresses are shown, and sections without a match are hidden."   # explains the search box of tab 3

class PortsWindow(Gtk.Window):   # the one window of the tool
    def __init__(self):   # builds the window
        super().__init__(title="Ports in use")   # window with a first title
        self.set_default_size(1280, 620)   # starting size, wide enough for all column titles
        self.connect("destroy", Gtk.main_quit)   # closing the window ends the program
        self.header = Gtk.HeaderBar()   # the title bar, drawn by the program so that the logo can sit at its left
        self.header.set_show_close_button(True)   # keeps the close, minimize and maximize buttons
        self.header.set_title("Ports in use")   # the first title
        logo = self.load_logo()   # the small logo, or None when no logo file exists
        if logo is not None:   # only when a logo was found
            self.header.pack_start(logo)   # logo at the left of the title bar
        self.set_titlebar(self.header)   # uses this bar as the title bar of the window
        self.open_state = grp.load_state()   # the sections the user left open the last time, per tab (nothing open on the very first start)
        self.restoring = False   # True while the program itself opens or closes sections, so that this is not mistaken for a choice of the user
        self.views = {}   # the tree widget of each tab, by tab key
        self.sec_cols = {grp.TAB_PORTS: 10, grp.TAB_K8S: 7, grp.TAB_URLS: 3}   # the data column that marks a section row, in each tab
        self.title_cols = {grp.TAB_PORTS: 9, grp.TAB_K8S: 0, grp.TAB_URLS: 0}   # the data column that holds the title of a section row, in each tab
        self.forced = {t: set() for t in grp.TABS}   # sections that must stay open now because a conflict (red row) is inside, per tab
        self.total = 0   # number of port rows read (tab 1)
        self.total_k8s = 0   # number of Kubernetes service rows read (tab 2)
        self.total_reserved = 0   # number of registered ports that do not listen, shown grey in tab 1
        self.conflicts = []   # the port conflicts found at the last check: (port, kind, text)
        self.conflict_dialog = None   # the warning dialog that is open right now, if any
        self.shown_key = frozenset()   # the conflicts the user was last warned about by a dialog
        self.checking = False   # True while a quiet background check runs
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)   # vertical layout
        box.set_border_width(10)   # space around the content
        self.add(box)   # puts the layout into the window
        self.bar = Gtk.InfoBar()   # a coloured bar at the top of the window
        self.bar.set_message_type(Gtk.MessageType.ERROR)   # the red style of the desktop theme
        self.bar.set_no_show_all(True)   # stays hidden until a conflict exists
        css = Gtk.CssProvider()   # holds the style rules
        css.load_from_data(BAR_CSS)   # reads the rules
        self.bar.get_style_context().add_class("conflictbar")   # marks this bar, so only it gets the rules
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)   # applies the rules to this window
        self.bar_label = Gtk.Label(label="", xalign=0)   # the text of the bar
        self.bar_label.set_line_wrap(True)   # long texts continue on the next line
        self.bar_label.show()   # the text is visible as soon as the bar is
        self.bar.get_content_area().add(self.bar_label)   # puts the text into the bar
        box.pack_start(self.bar, False, False, 0)   # the bar sits above everything else, so it cannot be overlooked
        info = Gtk.Label(label="Read-only lists in sections. Click the arrow of a section to open it; the window remembers which ones you left open. Click a column title to sort. Type a port number to search (first two tabs; the Web addresses tab has its own search).", xalign=0)   # instruction line
        box.pack_start(info, False, False, 0)   # adds it at the top
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)   # row for the search box
        box.pack_start(row, False, False, 0)   # adds it below the instruction
        row.pack_start(Gtk.Label(label="Port number:"), False, False, 0)   # label before the box
        self.entry = Gtk.Entry()   # the search box
        self.entry.set_max_length(5)   # a port has at most 5 digits
        self.entry.set_width_chars(8)   # small box
        self.entry.set_tooltip_text(TAB_TIPS[2])   # explains what the box accepts
        self.entry.set_placeholder_text("digits only")   # hint inside the empty box
        self.entry.set_input_purpose(Gtk.InputPurpose.DIGITS)   # tells touch keyboards to show digits
        self.entry.connect("insert-text", self.on_insert)   # filters what may be typed or pasted
        self.entry.connect("changed", self.on_changed)   # re-filters the tables after every change
        row.pack_start(self.entry, False, False, 0)   # adds the box to the row
        row.pack_start(Gtk.Label(label="(0 to %d; shows ports that start with these digits)" % MAX_PORT), False, False, 0)   # explains the limit
        self.notebook = Gtk.Notebook()   # the two tabs
        box.pack_start(self.notebook, True, True, 0)   # the tabs take all free space
        self.store = Gtk.TreeStore(int, str, str, str, str, bool, Gdk.RGBA, str, str, str, bool)   # tab 1 data: the port as a number, four texts, a flag for a grey (registered but not listening) row, the text colour of the row (grey, red or none), the address, the check text, the title of a section row and a flag that marks a section row
        self.filter, page1 = self.make_table(self.store, HEADERS, [0, 1, 2, 7, 3, 8, 4], self.visible, TIPS, 6, [0, 1, 2, 7, 3, 8, 4], cell_tips.tab1_tip, grp.TAB_PORTS, grp.TAB1_ORDER)   # tab 1 table, sort by the shown columns; column 5 of the data switches the grey text on
        tab1 = Gtk.Label(label="Listening ports on this system")   # title of tab 1
        tab1.set_tooltip_text(TAB_TIPS[0])   # explains tab 1
        self.notebook.append_page(page1, tab1)   # first tab
        self.kstore = Gtk.TreeStore(str, str, str, str, str, int, bool, bool)   # tab 2 data: five texts, the ready count as a number (for sorting), a flag for the notice row and a flag that marks a section row (one section per namespace)
        self.kfilter, page2 = self.make_table(self.kstore, K8S_HEADERS, [0, 1, 2, 3, 5], self.visible_k8s, K8S_TIPS, None, None, cell_tips.tab2_tip, grp.TAB_K8S, None)   # tab 2 table; the last column sorts by the number
        tab2 = Gtk.Label(label="Kubernetes-only services (virtual ports)")   # title of tab 2
        tab2.set_tooltip_text(TAB_TIPS[1])   # explains tab 2
        self.notebook.append_page(page2, tab2)   # second tab
        self.build_urls_page()   # third tab: the web addresses
        self.check_label = Gtk.Label(label="", xalign=0)   # one line about the background check
        self.check_label.set_tooltip_text("The background check runs every 5 minutes while you are logged in. Switch it on with installWatch.sh or showportswidget-watch on.")   # explains the line
        box.pack_start(self.check_label, False, False, 0)   # adds it below the tabs
        self.show_last_check()   # first text
        GLib.timeout_add_seconds(15, self.show_last_check)   # reads the status file again every 15 seconds
        buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)   # row for the two buttons
        box.pack_start(buttons, False, False, 0)   # adds it at the bottom
        close_button = Gtk.Button(label="Close")   # Close button
        close_button.set_tooltip_text(cell_tips.CLOSE_TIP)   # says what it does
        close_button.connect("clicked", lambda b: Gtk.main_quit())   # ends the program
        buttons.pack_start(close_button, True, True, 0)   # adds it
        self.refresh_button = Gtk.Button(label="Refresh")   # Refresh button
        self.refresh_button.set_tooltip_text(cell_tips.REFRESH_TIP)   # says what it does, including the adding to the local register
        self.refresh_button.connect("clicked", lambda b: self.load())   # reads everything again
        buttons.pack_start(self.refresh_button, True, True, 0)   # adds it
        self.load()   # first reading
        GLib.timeout_add_seconds(CHECK_SECONDS, self.on_timer)   # from now on a quiet conflict check runs at a fixed interval

    def show_last_check(self):   # puts the time and result of the last background check into the window
        self.check_label.set_text(grp.last_check_text(STATUS_FILE, time.time()))   # reads the status file
        return True   # keeps the timer running

    def on_cell_tip(self, view, x, y, keyboard_mode, tooltip, tip_func):   # called when the mouse rests on a table; shows a short explanation of the value under the mouse
        if keyboard_mode:   # a keyboard request has no mouse position
            return False   # no tooltip
        bx, by = view.convert_widget_to_bin_window_coords(x, y)   # turns window coordinates into coordinates inside the rows area
        hit = view.get_path_at_pos(bx, by)   # which row and column are under the mouse
        if hit is None:   # empty space
            return False   # no tooltip
        path, column, cell_x, cell_y = hit   # the row path and the column
        model = view.get_model()   # the sorted and filtered data
        row = list(model[model.get_iter(path)])   # the values of this row
        if row[self.sec_cols[view.spw_tab]]:   # a section title
            text = cell_tips.section_tip(view.spw_tab, row[self.title_cols[view.spw_tab]]) if view.get_columns().index(column) == 0 else ""   # only the first column explains the section
        else:   # an ordinary row
            text = tip_func(view.get_columns().index(column), row)   # the tip for this column and the values of this row
        if not text:   # nothing useful to say
            return False   # no tooltip
        tooltip.set_text(text)   # the sentence
        view.set_tooltip_cell(tooltip, path, column, None)   # shows it at the cell
        return True   # the tooltip is handled

    def compare_rows(self, model, a, b, data):   # the sort rule of tabs 1 and 2: sections keep a fixed order (also when sorting downwards), the rows inside a section follow the chosen column
        col, sec_col, title_col, order, srt = data   # the column to sort by, the section marker column, the title column, the fixed section order and the sorted model
        ra, rb = model[a], model[b]   # the two rows
        direction = srt.get_sort_column_id()[-1]   # the direction of the sort that is active now (the last value, whatever shape the binding returns)
        flip = -1 if direction == Gtk.SortType.DESCENDING else 1   # GTK reverses the result when sorting downwards; this undoes that for sections
        if ra[sec_col] or rb[sec_col]:   # at least one section row
            if ra[sec_col] and rb[sec_col]:   # two sections
                na, nb = grp.base_name(ra[title_col]), grp.base_name(rb[title_col])   # their names without the counts
                if order:   # a fixed order is known (tab 1)
                    ka = order.index(na) if na in order else len(order)   # position of the first
                    kb = order.index(nb) if nb in order else len(order)   # position of the second
                else:   # no fixed order: alphabetical (namespaces)
                    ka, kb = na.casefold(), nb.casefold()   # case-insensitive names
                return flip * ((ka > kb) - (ka < kb))   # smaller first, whatever the direction
            return flip * (-1 if ra[sec_col] else 1)   # a section row comes before a loose row
        va, vb = ra[col], rb[col]   # the two values of the chosen column
        if isinstance(va, str):   # texts compare without regard to upper or lower case
            va, vb = va.casefold(), vb.casefold()   # same letters, same order
        return (va > vb) - (va < vb)   # -1, 0 or 1

    def first_cell(self, column, cell, model, it, data):   # draws the first column: the bold title for a section row, the normal value for any other row
        sec_col, title_col, value_col, tab_key = data   # the section marker column, the title column, the value column and the tab of this table
        row = model[it]   # the row to draw
        if row[sec_col]:   # a section row
            cell.set_property("text", grp.search_title(row[title_col], model.iter_n_children(it)) if self.searching(tab_key) else row[title_col])   # its title; while a search is active it says how many rows match out of all
            cell.set_property("weight", 700)   # bold, like the sections of tab 3
        else:   # an ordinary row
            cell.set_property("text", str(row[value_col]))   # the normal value
            cell.set_property("weight", 400)   # normal weight

    def url_title_cell(self, column, cell, model, it, data=None):   # draws the first column of tab 3: the text of the row, and for a section the search title while a search is active
        row = model[it]   # the row to draw
        if row[3] and self.searching(grp.TAB_URLS):   # a section row while a search is active
            cell.set_property("text", grp.search_title(row[0], model.iter_n_children(it)))   # how many addresses match out of all
        else:   # any other row, or no search
            cell.set_property("text", row[0])   # the normal text

    def on_section_toggled(self, view, it, path, tab_key, opened):   # called when a section opens or closes; remembers the choice of the user
        if self.restoring:   # the program did this itself, it is not a choice
            return   # nothing to remember
        model = view.get_model()   # the data of this table
        row = model[model.get_iter(path)]   # the section that changed
        name = grp.base_name(row[self.title_cols[tab_key]])   # its name without the count
        if name in self.forced[tab_key]:   # it is open because of a conflict, not because of a choice
            return   # nothing to remember
        if opened:   # the user opened it
            self.open_state[tab_key].add(name)   # remembers that it is open
        else:   # the user closed it
            self.open_state[tab_key].discard(name)   # forgets it
        grp.save_state(self.open_state)   # writes the small private file

    def searching(self, tab_key):   # True while text is typed in the search box that belongs to this tab
        if tab_key == grp.TAB_URLS:   # tab 3 has its own box
            return self.url_entry.get_text().strip() != ""   # a search is active
        return self.entry.get_text() != ""   # tabs 1 and 2 share the port box

    def apply_sections(self, tab_key):   # opens exactly the sections that should be open: the remembered ones, the ones with a conflict, and all of them while a search is active
        view = self.views[tab_key]   # the table of this tab
        model = view.get_model()   # its data
        sec_col, title_col = self.sec_cols[tab_key], self.title_cols[tab_key]   # where to find section rows and their titles
        searching = self.searching(tab_key)   # a search shows its matches, so their sections open
        self.restoring = True   # these changes are made by the program
        try:   # the flag must be reset whatever happens
            view.collapse_all()   # everything closed first: this is the default
            it = model.get_iter_first()   # first top-level row
            while it is not None:   # all top-level rows
                row = model[it]   # the row
                if row[sec_col]:   # only sections can open
                    name = grp.base_name(row[title_col])   # name without the count
                    if searching or name in self.open_state[tab_key] or name in self.forced[tab_key]:   # remembered, in conflict, or a search is active
                        view.expand_row(model.get_path(it), False)   # opens this section
                it = model.iter_next(it)   # next section
        finally:   # always
            self.restoring = False   # later changes are the user's again

    def count_rows(self, model, skip_cols):   # counts the ordinary rows of a tab (below the sections); rows whose flag in one of skip_cols is True are not counted
        total = 0   # the counter
        it = model.get_iter_first()   # first top-level row
        while it is not None:   # goes through the top level
            row = model[it]   # the top-level row
            if model.iter_has_child(it):   # a section with rows below it
                child = model.iter_children(it)   # first row of the section
                while child is not None:   # all rows of the section
                    if not any(model[child][c] for c in skip_cols):   # counts it unless a skip flag is set
                        total += 1   # counted
                    child = model.iter_next(child)   # next row
            elif not any(row[c] for c in skip_cols):   # a loose row
                total += 1   # counted
            it = model.iter_next(it)   # next top-level row
        return total

    def make_table(self, store, headers, sort_ids, vis_func, tips, grey_col=None, cols=None, tip_func=None, tab_key=None, order=None):   # builds one filtered, sortable table; returns the filter and the scrollable widget; grey_col is the data column that holds the text colour of the row (empty means the normal colour); cols lists the data column shown in each table column (default: the first ones in order)
        flt = store.filter_new()   # a view of the data that hides rows that do not match
        flt.set_visible_func(vis_func)   # the rule for hiding rows
        srt = Gtk.TreeModelSort(model=flt)   # a sortable view on top of the filtered one
        for sort_id in sort_ids:   # every sortable column gets a rule that keeps the section rows in their fixed order
            srt.set_sort_func(sort_id, self.compare_rows, (sort_id, self.sec_cols[tab_key], self.title_cols[tab_key], order, srt))   # sections stay in their order, the rows inside them are sorted
        srt.set_sort_column_id(sort_ids[0], Gtk.SortType.ASCENDING)   # starts sorted by the first column
        view = Gtk.TreeView(model=srt)   # the table widget
        view.spw_tab = tab_key   # remembers which tab this table is, for the tooltips and the remembered sections
        self.views[tab_key] = view   # the window finds the table again by its tab key
        view.connect("row-expanded", self.on_section_toggled, tab_key, True)   # the user opened a section
        view.connect("row-collapsed", self.on_section_toggled, tab_key, False)   # the user closed a section
        view.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)   # thin lines between rows
        if tip_func is not None:   # this table explains its cells
            view.set_has_tooltip(True)   # lets the table show tooltips for its cells
            view.connect("query-tooltip", self.on_cell_tip, tip_func)   # asks for the tip when the mouse rests on a cell
        for i, title in enumerate(headers):   # one column per header
            renderer = Gtk.CellRendererText()   # draws the text of this column
            col = Gtk.TreeViewColumn(title, renderer, text=cols[i] if cols else i)   # shows the chosen model column as text
            if grey_col is not None:   # this table has coloured rows
                col.add_attribute(renderer, "foreground-rgba", grey_col)   # the text colour comes from this data column; an empty value means the normal colour
            if i == 0:   # the first column carries the arrow of the sections, so it also shows the section titles
                col.set_cell_data_func(renderer, self.first_cell, (self.sec_cols[tab_key], self.title_cols[tab_key], cols[0] if cols else 0, tab_key))   # a section row shows its bold title, any other row its normal value
                col.set_min_width(230)   # wide enough for a section title with its count
            col.set_sort_column_id(sort_ids[i])   # clicking the title sorts by this model column
            col.set_resizable(True)   # the user can drag the column width
            label = Gtk.Label(label=title)   # the visible column title
            label.set_tooltip_text(tips[i])   # the explanation shown when the mouse rests on the title
            label.show()   # makes the title visible
            col.set_widget(label)   # uses the label as the column header (clicking it still sorts)
            col.set_min_width(230 if i == 0 else 90)   # no column becomes too narrow; the first one holds the section titles
            col.set_expand(i == len(headers) - 1)   # the last column takes the spare width so its title is never cut off
            view.append_column(col)   # adds the column to the table
        scroll = Gtk.ScrolledWindow()   # makes the table scrollable
        scroll.set_vexpand(True)   # the table takes all free height
        scroll.add(view)   # puts the table inside
        return flt, scroll   # hands both back

    def set_title(self, title):   # keeps the window title and the visible title of the header bar the same
        super().set_title(title)   # the normal window title, used by the task list
        self.header.set_title(title)   # the title shown in the middle of the title bar

    def load_logo(self):   # loads assets/logo.svg, logo.svg or logo.png at a small height; returns an image widget or None
        here = os.path.dirname(os.path.realpath(__file__))   # folder of the program files
        config = os.path.join(os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")), "showPortsWidget")   # local config folder
        for folder in (here, config):   # tries the program folder first, then the local config folder
            for name in ("assets/logo.svg", "logo.svg", "logo.png"):   # the published logo first, then your own local copies; svg is preferred
                logo_path = os.path.join(folder, *name.split("/"))   # full path of the candidate file; a name with a slash becomes a sub-folder path
                if os.path.isfile(logo_path):   # only when the file exists
                    try:   # a broken file must not stop the window
                        pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(logo_path, -1, LOGO_HEIGHT, True)   # scales to the height and keeps the proportions
                    except GLib.Error:   # unreadable or unsupported file
                        continue   # tries the next candidate
                    return Gtk.Image.new_from_pixbuf(pix)   # the image widget
        return None   # no logo found: the window looks as before

    def build_urls_page(self):   # builds the third tab: a search box and a tree of web addresses
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)   # vertical layout of the tab
        page.set_border_width(6)   # space around the content
        self.open_icon = self.pick_open_icon()   # the icon name used in the Open column
        self.notes = {}   # the saved notes, filled when the rows are loaded
        self.edit_icon = self.pick_edit_icon()   # the pencil icon name used in the Edit column
        self.text_icon = self.pick_text_icon()   # the document icon name used in the Open column for program ports
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)   # row for the search box and the status text
        page.pack_start(row, False, False, 0)   # adds it at the top of the tab
        row.pack_start(Gtk.Label(label="Search:"), False, False, 0)   # label before the box
        self.url_entry = Gtk.SearchEntry()   # the search box of this tab
        self.url_entry.set_width_chars(34)   # wide enough for a part of a name
        self.url_entry.set_tooltip_text(URL_SEARCH_TIP)   # explains what the box matches
        self.url_entry.set_placeholder_text("part of a name, address or note")   # hint inside the empty box
        self.url_entry.connect("search-changed", self.on_url_search)   # applies the search after every change
        row.pack_start(self.url_entry, False, False, 0)   # adds the box to the row
        self.url_status = Gtk.Label(label="", xalign=0)   # status text next to the box
        row.pack_start(self.url_status, True, True, 0)   # takes the free width
        self.url_store = Gtk.TreeStore(str, str, str, bool, int, str, bool, str, str, str, bool, Gdk.RGBA)   # data: first column text, URL, application, flag for a section row, font weight, the name of the Open icon, whether the note can be edited, the note, the edit icon, where, a flag for a row without actions (a registered port that does not listen, or a conflict line), and the text colour of the row
        self.url_filter = self.url_store.filter_new()   # a view that hides rows that do not match the search
        self.url_filter.set_visible_func(self.visible_url)   # the rule for hiding rows
        self.url_view = Gtk.TreeView(model=self.url_filter)   # the tree widget; the arrow of a section sits at the left of its title
        self.url_view.set_grid_lines(Gtk.TreeViewGridLines.HORIZONTAL)   # thin lines between rows
        self.url_view.connect("button-press-event", self.on_url_click)   # reacts to a click on the Open word
        self.url_view.spw_tab = grp.TAB_URLS   # remembers which tab this tree is
        self.views[grp.TAB_URLS] = self.url_view   # the window finds the tree again by its tab key
        self.url_view.connect("row-expanded", self.on_section_toggled, grp.TAB_URLS, True)   # the user opened a section
        self.url_view.connect("row-collapsed", self.on_section_toggled, grp.TAB_URLS, False)   # the user closed a section
        for i, title in enumerate(URL_HEADERS):   # one column per header
            if i == 2:   # the Open column shows an icon
                col = Gtk.TreeViewColumn(title, Gtk.CellRendererPixbuf(), icon_name=URL_MODEL_COLS[i])   # the icon name comes from data column 5 (empty for section rows, so no icon there)
            elif i == 5:   # the Edit column shows a pencil icon
                col = Gtk.TreeViewColumn(title, Gtk.CellRendererPixbuf(), icon_name=URL_MODEL_COLS[i])   # the icon name comes from data column 8 (empty for section rows, so no pencil there)
            elif i == 6:   # the My Notes column can be edited
                renderer = Gtk.CellRendererText()   # draws and edits text
                renderer.set_property("ellipsize", Pango.EllipsizeMode.END)   # a note that is too long for the column ends with ...
                renderer.connect("editing-started", self.on_note_editing_started)   # sets the character limit when editing starts
                renderer.connect("edited", self.on_note_edited)   # saves the note when Enter is pressed
                renderer.connect("editing-canceled", self.on_note_edit_canceled)   # locks the cell again when Esc is pressed or the focus is lost
                col = Gtk.TreeViewColumn(title, renderer, text=URL_MODEL_COLS[i], weight=4, editable=6)   # shows data column 7; only rows that allow it can be edited
                col.add_attribute(renderer, "foreground-rgba", 11)   # the text colour comes from data column 11 (empty means the normal colour)
                self.notes_column = col   # remembered, so a click on a pencil can start editing in this column
                self.url_view.set_has_tooltip(True)   # lets the tree show tooltips for its cells
                self.url_view.connect("query-tooltip", self.on_url_tooltip)   # asks for the pencil tooltip when the mouse rests on a cell
            else:   # all other columns show text
                renderer = Gtk.CellRendererText()   # draws the text of this column
                col = Gtk.TreeViewColumn(title, renderer, text=URL_MODEL_COLS[i], weight=4)   # shows the data column as text, bold for section rows
                col.add_attribute(renderer, "foreground-rgba", 11)   # the text colour comes from data column 11 (empty means the normal colour)
                if i == 0:   # the first column carries the section titles
                    col.set_cell_data_func(renderer, self.url_title_cell)   # a section title says how many addresses match while a search is active
            col.set_resizable(True)   # the user can drag the column width
            col.set_min_width(URL_WIDTHS[i])   # a sensible starting width
            col.set_expand(i == len(URL_HEADERS) - 1)   # the last column takes the spare width
            label = Gtk.Label(label=title)   # the visible column title
            label.set_tooltip_text(URL_TIPS[i])   # the explanation shown when the mouse rests on the title
            label.show()   # makes the title visible
            col.set_widget(label)   # uses the label as the column header
            self.url_view.append_column(col)   # adds the column to the tree
        scroll = Gtk.ScrolledWindow()   # makes the tree scrollable
        scroll.set_vexpand(True)   # the tree takes all free height
        scroll.add(self.url_view)   # puts the tree inside
        page.pack_start(scroll, True, True, 0)   # adds it below the search row
        tab = Gtk.Label(label="Web addresses")   # title of tab 3
        tab.set_tooltip_text(URL_TAB_TIP)   # explains tab 3
        self.notebook.append_page(page, tab)   # third tab

    def pick_edit_icon(self):   # chooses the first edit icon name that the desktop theme really has
        theme = Gtk.IconTheme.get_default()   # the icons of the current desktop theme
        for name in NOTE_ICONS:   # tries the candidates in order
            if theme.has_icon(name):   # the theme has this one
                return name   # uses it
        return "document-edit-symbolic"   # last resort

    def lock_notes(self):   # makes every note cell read-only again
        for section in self.url_store:   # every section row
            for row in section.iterchildren():   # every address row below it
                row[6] = False   # not editable

    def start_note_edit(self, path):   # unlocks the note of one row and opens it for typing; path is a row of the filtered view
        it = self.url_filter.get_iter(path)   # the row in the filtered view
        if self.url_filter[it][3]:   # a section row has no note
            return False   # nothing to do
        child = self.url_filter.convert_iter_to_child_iter(it)   # the same row in the real data
        self.lock_notes()   # makes sure only one note is open at a time
        self.url_store[child][6] = True   # this note may be edited now
        self.url_view.set_cursor(path, self.notes_column, True)   # moves to the note cell and starts typing
        self.url_status.set_text("Type the note (up to %d characters). Enter saves, Esc cancels." % NOTE_MAX)   # tells the user
        return False   # tells the main loop not to call this again

    def on_note_edit_canceled(self, renderer):   # called when editing stops without saving
        self.lock_notes()   # locks the cells again

    def on_url_tooltip(self, view, x, y, keyboard_mode, tooltip):   # called when the mouse rests over the tree of tab 3
        bx, by = view.convert_widget_to_bin_window_coords(x, y)   # turns window coordinates into coordinates inside the rows area
        hit = view.get_path_at_pos(bx, by)   # which row and column are under the mouse
        if hit is None:   # empty space
            return False   # no tooltip
        path, column, cell_x, cell_y = hit   # the row path and the column
        title = column.get_title()   # which column the mouse is over
        row = self.url_filter[self.url_filter.get_iter(path)]   # the data of the row under the mouse
        if row[3]:   # a section row
            if title == URL_HEADERS[0] and row[0].startswith(PORTS_TITLE):   # the title of the program ports section
                tip = TIP_SECTION   # explains the section
            elif title == URL_HEADERS[0] and row[0].startswith(RESERVED_TITLE):   # the title of the reserved section
                tip = TIP_RESERVED   # explains the section
            elif title == URL_HEADERS[0] and row[0].startswith(CONFLICT_TITLE):   # the title of the conflict section
                tip = TIP_CONFLICT   # explains the section
            else:   # the other sections (Docker, Kubernetes, web pages)
                tip = cell_tips.tab3_tip(URL_HEADERS.index(title), list(row))   # a short explanation of the section
                if not tip:   # nothing to say for this column
                    return False   # no tooltip
        elif row[10] and title in (URL_HEADERS[2], URL_HEADERS[5]):   # a reserved row has nothing to open and nothing to edit
            return False   # no tooltip
        elif title == URL_HEADERS[2]:   # the Open column of an address row
            tip = TIP_PORT if row[5] == self.text_icon else TIP_PAGE   # different words for program ports and web pages
        elif title == URL_HEADERS[5]:   # the Edit column of an address row
            tip = NOTES_EDIT_TIP   # the pencil tip, including up to 250 characters
        elif title == URL_HEADERS[6]:   # the My Notes column of an address row
            note = row[7]   # the note text of this row
            if not note:   # nothing written yet
                tip = cell_tips.tab3_tip(6, list(row))   # tells how to add a note (nothing for a reserved row)
                if not tip:   # no tip for this row
                    return False   # no tooltip
            else:   # a note exists
                layout = view.create_pango_layout(note)   # a text layout in the same font, used only to measure the note
                need = layout.get_pixel_size()[0] + 16   # width of the note in pixels plus a little room for cell padding
                if need <= column.get_width():   # the whole note fits in the column
                    return False   # no tooltip is needed
                tip = note   # the full note becomes the tooltip
        else:   # the other columns: number, address, where, application
            tip = cell_tips.tab3_tip(URL_HEADERS.index(title), list(row))   # a short explanation of the value
            if not tip:   # nothing to say
                return False   # no tooltip
        tooltip.set_text(tip)   # the text chosen above
        view.set_tooltip_cell(tooltip, path, column, None)   # shows it at the pencil
        return True   # the tooltip is handled

    def note_key(self, app, url):   # the key under which a note is saved: application name and port, because Kubernetes addresses change when a service is recreated, while names and ports stay
        host = url.split("://", 1)[-1].split("/")[0]   # host and port part of the address
        tail = host.rsplit(":", 1)[-1]   # what follows the last colon
        port = tail if ":" in host and tail.isdigit() else ("443" if url.startswith("https://") else "80")   # the port written in the address, or the default one
        return "%s|%s" % (" ".join(app.split()), port)   # application and port, without tabs or line breaks

    def load_notes(self):   # reads the saved notes; returns a dictionary key -> note
        notes = {}   # result
        try:   # the file might not exist yet
            with open(NOTES_FILE, encoding="utf-8", errors="replace") as fh:   # the file in the ignored myData folder
                for line in fh.read(1000000).splitlines()[:5000]:   # at most 1 MB and 5000 lines
                    key, sep, note = line.partition("\t")   # key, a tab, then the note
                    if sep and key and not key.startswith("#"):   # only complete lines that are not comments
                        notes[key] = note.strip()[:NOTE_MAX]   # keeps the note, cut to the limit
        except OSError:   # no file or no permission
            pass   # starts with no notes
        return notes   # hands the dictionary back

    def save_notes(self):   # writes all notes to the local file safely: first a temporary file, then a rename
        try:   # the folder might be read-only
            os.makedirs(os.path.dirname(NOTES_FILE), mode=0o700, exist_ok=True)   # creates the private folder when it is missing
            tmp = NOTES_FILE + ".tmp"   # temporary file next to the real one
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)   # readable by you only
            with os.fdopen(fd, "w", encoding="utf-8") as fh:   # opens it for writing
                for key in sorted(self.notes):   # one line per note
                    fh.write("%s\t%s\n" % (key, self.notes[key]))   # key, a tab, the note
            os.replace(tmp, NOTES_FILE)   # swaps the new file in at once, so a crash cannot leave half a file
            self.url_status.set_text("Note saved on this computer (myData folder).")   # tells the user
        except OSError:   # the folder or file could not be written
            self.url_status.set_text("Could not save the note: the myData folder is not writable.")   # tells the user

    def on_note_editing_started(self, renderer, editable, path):   # called when the user starts writing in a note cell
        if isinstance(editable, Gtk.Entry):   # the editing widget is a text entry
            editable.set_max_length(NOTE_MAX)   # the entry stops accepting characters at the limit
            editable.set_placeholder_text("up to %d characters" % NOTE_MAX)   # hint inside the empty entry

    def on_note_edited(self, renderer, path, new_text):   # called when the user presses Enter in a note cell
        child = self.url_filter.convert_iter_to_child_iter(self.url_filter.get_iter(path))   # the edited row in the real data
        text = " ".join(new_text.split())[:NOTE_MAX]   # tabs and line breaks become single spaces; at most NOTE_MAX characters
        row = self.url_store[child]   # the data of the row
        row[7] = text   # shows the new note
        key = self.note_key(row[2], row[1])   # the key of this row
        if text:   # a note was written
            self.notes[key] = text   # remembers it
        else:   # the cell was emptied
            self.notes.pop(key, None)   # removes the note
        self.lock_notes()   # locks the cell again
        self.save_notes()   # writes the file

    def pick_text_icon(self):   # chooses the first document icon name that the desktop theme really has
        theme = Gtk.IconTheme.get_default()   # the icon theme of the desktop
        for name in TEXT_ICONS:   # tries the candidates in order
            if theme.has_icon(name):   # this theme has it
                return name   # use it
        return TEXT_ICONS[-1]   # last resort: the final name

    def pick_open_icon(self):   # chooses the first icon name that the desktop theme really has
        theme = Gtk.IconTheme.get_default()   # the icon theme of the desktop
        for name in OPEN_ICONS:   # tries the candidates in order
            if theme.has_icon(name):   # this theme has it
                return name   # use it
        return OPEN_ICONS[-1]   # last resort: the final name

    def on_url_click(self, view, event):   # called when the mouse is pressed in the tree of tab 3
        if event.button != 1:   # only the left button
            return False   # other buttons keep their normal behaviour
        hit = view.get_path_at_pos(int(event.x), int(event.y))   # which row and column are under the mouse
        if hit is None:   # the click was on empty space
            return False   # nothing to do
        path, column, cell_x, cell_y = hit   # the row path and the column
        title = column.get_title()   # which column was clicked
        if title not in (URL_HEADERS[2], URL_HEADERS[5]):   # only the Open and Edit columns react
            return False   # other columns keep their normal behaviour
        row = self.url_filter[self.url_filter.get_iter(path)]   # the data of the clicked row
        if row[3]:   # a section title has nothing to open
            return False   # normal behaviour
        if row[10]:   # a registered port that does not listen has nothing to open and no note of its own
            return True   # the click is handled by doing nothing
        if title == URL_HEADERS[5]:   # the pencil was clicked
            GLib.idle_add(self.start_note_edit, path.copy())   # starts editing a moment later, after this click is fully handled
            return True   # the click is handled
        self.open_url(row[1])   # opens the address of this row
        return True   # the click is handled

    def open_url(self, url):   # opens an address in the default browser; only plain http and https addresses are allowed
        if not (url.startswith("http://") or url.startswith("https://")) or any(c.isspace() or ord(c) < 32 for c in url):   # refuses other kinds of address (file:, javascript: and so on) and anything with spaces or control characters
            self.url_status.set_text("This address cannot be opened from here.")   # tells the user
            return   # nothing is opened
        try:   # the desktop might have no browser set
            opened = Gtk.show_uri_on_window(self, url, Gtk.get_current_event_time())   # asks the desktop to open it in the default browser
        except GLib.Error:   # the desktop refused
            opened = False   # treated as not opened
        if not opened:   # nothing happened
            self.url_status.set_text("Could not open the address in a browser.")   # tells the user

    def url_match(self, model, it, text):   # True when the typed text is part of the URL or of the application name
        return text in model[it][1].lower() or text in model[it][2].lower() or text in model[it][7].lower() or text in model[it][9].lower()   # case-insensitive search in the address, the application, the note and where it runs

    def visible_url(self, model, it, data):   # tab 3: decides whether a row is shown
        text = self.url_entry.get_text().strip().lower()   # what was typed so far
        if text == "":   # an empty box shows everything
            return True   # visible
        if model[it][3]:   # a section row is shown when at least one of its addresses matches
            child = model.iter_children(it)   # first address of the section
            while child is not None:   # goes through all addresses of the section
                if self.url_match(model, child, text):   # one matches
                    return True   # the section is visible
                child = model.iter_next(child)   # next address
            return False   # no address matches: the section is hidden
        return self.url_match(model, it, text)   # an address row is shown when it matches

    def on_url_search(self, entry):   # called after the search box of tab 3 changed
        self.url_filter.refilter()   # applies the search
        self.apply_sections(grp.TAB_URLS)   # while searching all sections with a match are open; otherwise only the remembered ones
        self.url_view.queue_draw()   # redraws the section titles, so they show the new counts

    def read_urls(self):   # runs in a background thread: asks the shell script for the web addresses (takes a few seconds)
        GLib.idle_add(self.url_status.set_text, "Looking for web pages ... (a few seconds)")   # tells the user to wait; window changes must happen in the window thread
        try:   # the script might fail or be slow
            uout = subprocess.run([SCRIPT, "--url-rows"], capture_output=True, text=True, timeout=90).stdout   # asks the shell script for the web address rows
        except Exception:   # any failure
            uout = ""   # shows an empty tree
        try:   # the register might be slow or missing
            rout = subprocess.run([SCRIPT, "--register-rows"], capture_output=True, text=True, timeout=20).stdout   # asks the shell script for the registered ports that do not listen
        except Exception:   # any failure
            rout = ""   # no reserved rows
        try:   # the conflict check might be slow or missing
            cout = subprocess.run([SCRIPT, "--conflicts"], capture_output=True, text=True, timeout=60, env=dict(os.environ, SPW_PROBE="1")).stdout   # asks the shell script for the port conflicts; the probe result of this refresh is shared (exit code 3 only means that one exists)
        except Exception:   # any failure
            cout = ""   # no conflicts shown
        GLib.idle_add(self.fill_urls, uout, rout, cout)   # hands the results to the window thread

    def fill_urls(self, uout, rout, cout):   # runs in the window thread: fills tab 3; uout holds the web addresses, rout the registered ports that do not listen, cout the port conflicts
        self.url_store.clear()   # removes the old rows
        self.forced[grp.TAB_URLS] = set()   # sections that must stay open because of a conflict are collected again below
        self.notes = self.load_notes()   # reads the saved notes again, so that Refresh also shows changes made by hand in the file
        groups = []   # list of [section name, list of (URL, application)] in the order received
        for line in uout.splitlines():   # one line per web address
            f = line.split("\t")   # splits into cells
            if len(f) == 4:   # only complete lines: section, URL, application, where
                if not groups or groups[-1][0] != f[0]:   # a new section starts
                    groups.append([f[0], []])   # opens a new group
                groups[-1][1].append((f[1], f[2], f[3]))   # adds the address to the current group
        found = parse_conflicts(cout)   # the port conflicts: (port, kind, text)
        bad_ports = {c[0] for c in found}   # the ports that are in conflict
        if found:   # a conflict exists: its section comes first and is open
            parent = self.url_store.append(None, ["%s (%d)" % (CONFLICT_TITLE, len(found)), "", "", True, 700, "", False, "", "", "", False, RED_RGBA])   # section row, bold, red
            self.forced[grp.TAB_URLS].add(CONFLICT_TITLE)   # this section stays open while the conflict exists
            for i, (port, kind, text) in enumerate(found, 1):   # one red row per conflict
                self.url_store.append(parent, ["C%d" % i, "port %d" % port, text, False, 700, "", False, kind, "", "\u26a0 CONFLICT", True, RED_RGBA])   # no Open icon and no pencil; the words say what is wrong
        n = 0   # running number of the addresses
        for section, items in groups:   # one section row per group
            parent = self.url_store.append(None, ["%s (%d)" % (section, len(items)), "", "", True, 700, "", False, "", "", "", False, None])   # section row, bold, with its count, nothing to open, nothing to edit, not grey
            for url, app, where in items:   # the addresses of the section
                n += 1   # counts it
                hit = where != "Kubernetes" and url_port(url) in bad_ports   # a host address on a port that is in conflict (cluster-internal addresses use other ports)
                if hit:   # an address on a port in conflict
                    self.forced[grp.TAB_URLS].add(section)   # its section stays open too
                self.url_store.append(parent, [str(n), url, app, False, 700 if hit else 400, (self.text_icon if section.startswith(PORTS_TITLE) else self.open_icon), False, self.notes.get(self.note_key(app, url), ""), self.edit_icon, where, False, RED_RGBA if hit else None])   # address row below its section, with the Open icon and its saved note
        reserved = []   # the registered ports that do not listen: port, owner, bind, where, status, reason
        notice = ""   # a notice from the register, for example skipped lines
        for line in rout.splitlines():   # one line per registered port that does not listen
            f = line.split("\t")   # splits into cells
            if f[0] == "NOTE" and len(f) >= 2:   # a notice
                notice = " " + f[1] + "."   # remembered for the status line
            elif len(f) == 6 and f[0].isdigit():   # a complete line
                reserved.append(f)   # remembers it
        if reserved:   # something is registered but nothing listens on it
            parent = self.url_store.append(None, ["%s (%d)" % (RESERVED_TITLE, len(reserved)), "", "", True, 700, "", False, "", "", "", False, None])   # section row, bold, with its count
            for i, f in enumerate(reserved, 1):   # one grey row per registered port
                kind = "Reserved" if f[4] == "reserved" else "Registered, not running"   # words for the two statuses
                if int(f[0]) in bad_ports:   # a registered port in conflict
                    self.forced[grp.TAB_URLS].add(RESERVED_TITLE)   # its section stays open
                self.url_store.append(parent, ["R%d" % i, "port %s, not listening" % f[0], f[1], False, 400, "", False, ("%s - %s" % (kind, f[5])) if f[5] else kind, "", RESERVED_WHERE.get(f[3], f[3]), True, RED_RGBA if int(f[0]) in bad_ports else GREY_RGBA])   # no Open icon and no pencil; the Notes column shows the status and the reason; grey, or red when the port is in conflict
        tail = (" %d port conflict%s at the top (red)." % (len(found), "" if len(found) == 1 else "s") if found else "") + (" %d reserved (grey) at the end." % len(reserved) if reserved else "") + notice   # extra words for the status line
        self.url_filter.refilter()   # applies the current search to the new rows
        self.on_url_search(self.url_entry)   # opens the sections the right way for the current search
        if n:   # something was found
            self.url_status.set_text("%d addresses in %d sections. Sections are closed until you open them; the window remembers the ones you leave open.%s" % (n, len(groups), tail))   # summary
        else:   # nothing was found
            self.url_status.set_text("No web addresses found." + tail)   # tells the user
        return False   # run this idle function only once

    def on_insert(self, entry, text, length, position):   # called before text is inserted into the search box
        current = entry.get_text()   # what the box holds now
        new = current[:position] + text + current[position:]   # what it would hold afterwards
        if not (text.isascii() and text.isdigit()) or int(new) > MAX_PORT:   # not only digits, or above 65535
            entry.stop_emission_by_name("insert-text")   # rejects the input

    def on_changed(self, entry):   # called after the search box changed
        self.filter.refilter()   # applies the filter to tab 1
        self.kfilter.refilter()   # applies the filter to tab 2
        self.apply_sections(grp.TAB_PORTS)   # while searching all sections with a match are open; otherwise the remembered ones
        self.apply_sections(grp.TAB_K8S)   # the same for tab 2
        self.views[grp.TAB_PORTS].queue_draw()   # redraws the section titles, so they show the new counts
        self.views[grp.TAB_K8S].queue_draw()   # the same for tab 2
        self.update_title()   # updates the counters in the title

    def visible(self, model, it, data):   # tab 1: decides whether a row is shown
        text = self.entry.get_text()   # digits typed so far
        if text == "":   # an empty box shows all
            return True   # visible
        if model[it][10]:   # a section row is shown when at least one of its ports matches
            child = model.iter_children(it)   # first port of the section
            while child is not None:   # goes through the ports of the section
                if str(model[child][0]).startswith(text):   # one matches
                    return True   # the section is visible
                child = model.iter_next(child)   # next port
            return False   # no port matches: the section is hidden
        return str(model[it][0]).startswith(text)   # the port must start with the digits

    def visible_k8s(self, model, it, data):   # tab 2: decides whether a service row is shown
        text = self.entry.get_text()   # digits typed so far
        if text == "" or model[it][6]:   # an empty box shows all, and the notice row is always shown
            return True   # visible
        if model[it][7]:   # a section row is shown when at least one of its services matches
            child = model.iter_children(it)   # first service of the section
            while child is not None:   # goes through the services of the section
                if self.k8s_match(model[child], text):   # one matches
                    return True   # the section is visible
                child = model.iter_next(child)   # next service
            return False   # no service matches: the section is hidden
        return self.k8s_match(model[it], text)   # a service row is shown when it matches

    def k8s_match(self, row, text):   # True when one of the ports of a service row starts with the typed digits
        return any(p.split("/")[0].startswith(text) for p in row[3].split(",") if p)   # a service matches when one of its ports starts with the digits

    def update_title(self):   # shows how many rows are listed in each tab, and how many port conflicts exist
        if self.entry.get_text() == "":   # no search active
            title = "Ports in use (%d listening%s, %d inside Kubernetes)" % (self.total, (", %d reserved" % self.total_reserved) if self.total_reserved else "", self.total_k8s)   # plain counts; grey rows are counted apart
        else:   # search active
            shown_k = self.count_rows(self.kfilter, (6, 7))   # matching service rows (section rows and the notice row are not counted)
            title = "Ports in use (%d of %d, %d of %d inside Kubernetes)" % (self.count_rows(self.filter, (5, 10)), self.total, shown_k, self.total_k8s)   # shown out of total
        if self.conflicts:   # at least one port conflict
            title += " - %d PORT CONFLICT%s" % (len(self.conflicts), "" if len(self.conflicts) == 1 else "S")   # the title warns too
        self.set_title(title)   # shows the title
        self.header.set_tooltip_text(cell_tips.title_tip(self.total, self.total_reserved, self.total_k8s, len(self.conflicts)))   # explains the numbers of the title

    def apply_conflicts(self, found):   # runs in the window thread: shows or hides the red bar, and opens the dialog when the conflicts are new
        self.conflicts = found   # remembers them; the title uses them
        if found:   # at least one conflict
            text = "\u26a0 PORT CONFLICT   " + "   |   ".join("port %d: %s" % (p, t) for p, k, t in found[:BAR_MAX])   # the first conflicts in plain words
            if len(found) > BAR_MAX:   # more than fit
                text += "   |   and %d more (see the Web addresses tab)" % (len(found) - BAR_MAX)   # says so
            self.bar_label.set_text(text)   # puts the words into the bar
            self.bar.set_tooltip_text(cell_tips.bar_tip({k for p, k, t in found}))   # says what to do about the kinds of conflict that exist now
            self.bar.show()   # shows the bar
        else:   # no conflict
            self.bar.hide()   # hides the bar
        key = frozenset(found)   # the set of conflicts, to see whether it changed
        if found and key != self.shown_key:   # a conflict that the user has not been warned about yet
            self.show_conflict_dialog(found)   # warns with a dialog
        self.shown_key = key   # remembers what was shown; an empty set after a clean check means that a returning conflict warns again
        self.update_title()   # the title carries the count

    def show_conflict_dialog(self, found):   # opens a warning dialog that lists the conflicts; it does not block the window
        if self.conflict_dialog is not None:   # an older dialog is still open
            self.conflict_dialog.destroy()   # replaces it
        dlg = Gtk.MessageDialog(transient_for=self, modal=False, message_type=Gtk.MessageType.WARNING, buttons=Gtk.ButtonsType.OK, text="Port conflict found")   # a warning with one OK button
        lines = ["Port %d: %s" % (p, t) for p, k, t in found[:8]]   # up to eight conflicts in plain words
        if len(found) > 8:   # more than fit
            lines.append("... and %d more" % (len(found) - 8))   # says so
        dlg.format_secondary_text("\n".join(lines) + "\n\nPress Refresh to see the rows in red. Fix the clash before you start the app that fails.")   # the explanation under the headline
        dlg.connect("response", lambda d, r: d.destroy())   # OK closes the dialog
        dlg.connect("destroy", lambda d: setattr(self, "conflict_dialog", None) if self.conflict_dialog is d else None)   # forgets it when it is gone
        self.conflict_dialog = dlg   # remembers it
        dlg.show()   # shows it

    def on_timer(self):   # called by the timer: starts a quiet conflict check unless something else is running
        if not self.checking and self.refresh_button.get_sensitive():   # no check and no full refresh is running
            self.checking = True   # blocks a second check
            threading.Thread(target=self.check_conflicts, daemon=True).start()   # runs it in the background
        return True   # keeps the timer running

    def check_conflicts(self):   # runs in a background thread: asks the shell script for the port conflicts only
        try:   # the script might fail or be slow
            cout = subprocess.run([SCRIPT, "--conflicts"], capture_output=True, text=True, timeout=60, env=dict(os.environ, SPW_PROBE="reuse")).stdout   # the conflict lines; the identity probe is not repeated, only its last result is used (exit code 3 only means that one exists)
        except Exception:   # any failure
            cout = None   # unknown: the bar stays as it is
        GLib.idle_add(self.finish_check, cout)   # hands the result to the window thread

    def finish_check(self, cout):   # runs in the window thread after a quiet check
        self.checking = False   # allows the next check
        if cout is not None and self.refresh_button.get_sensitive():   # a result, and no full refresh has started meanwhile (its result is newer)
            self.apply_conflicts(parse_conflicts(cout))   # shows the bar, the title and, when new, the dialog; the rows change at the next Refresh
        return False   # run only once

    def load(self):   # reads the data in the background
        self.refresh_button.set_sensitive(False)   # prevents a second reading at the same time
        self.set_title("Ports in use (reading ...)")   # tells the user to wait
        threading.Thread(target=self.read, daemon=True).start()   # starts the reading thread
        threading.Thread(target=self.read_urls, daemon=True).start()   # starts the web address reading in its own thread, because it takes a few seconds

    def read(self):   # runs in the background thread
        try:   # the script might fail
            out = subprocess.run([SCRIPT, "--rows"], capture_output=True, text=True, timeout=60, env=dict(os.environ, SPW_PROBE="1", SPW_AUTOADD="1")).stdout   # asks the shell script for the port rows; SPW_PROBE=1 allows the identity probe and SPW_AUTOADD=1 the adding of new ports to the local register, both only on a refresh
        except Exception:   # any failure
            out = ""   # shows an empty table
        try:   # kubectl might be slow or missing
            kout = subprocess.run([SCRIPT, "--k8s-rows"], capture_output=True, text=True, timeout=40).stdout   # asks the shell script for the Kubernetes rows
        except Exception:   # any failure
            kout = ""   # shows an empty table
        try:   # the register might be slow or missing
            rout = subprocess.run([SCRIPT, "--register-rows"], capture_output=True, text=True, timeout=20).stdout   # asks the shell script for the registered ports that do not listen
        except Exception:   # any failure
            rout = ""   # no reserved rows
        try:   # the conflict check might be slow or missing
            cout = subprocess.run([SCRIPT, "--conflicts"], capture_output=True, text=True, timeout=60, env=dict(os.environ, SPW_PROBE="1")).stdout   # asks the shell script for the port conflicts; the probe result of this refresh is shared (exit code 3 only means that one exists)
        except Exception:   # any failure
            cout = ""   # no conflicts shown
        GLib.idle_add(self.fill, out, kout, rout, cout)   # hands the results to the window thread

    def fill(self, out, kout, rout, cout):   # runs in the window thread; out holds the port rows, kout the Kubernetes rows, rout the registered ports that do not listen, cout the port conflicts
        found = parse_conflicts(cout)   # the port conflicts: (port, kind, text)
        bad_ports = {c[0] for c in found}   # the ports that are in conflict
        self.store.clear()   # removes the old port rows
        self.forced[grp.TAB_PORTS] = set()   # sections that must stay open because of a conflict are collected again below
        groups = {name: [] for name in grp.TAB1_ORDER}   # the rows of each section of tab 1
        n = 0   # port row counter
        for line in out.splitlines():   # one line per port
            f = line.split("\t")   # splits into cells
            if 5 <= len(f) <= 7 and f[0].isdigit():   # only complete lines with a numeric port: port, protocol, reachable from, program, purpose, then address and check
                hit = int(f[0]) in bad_ports   # True when this port is in conflict
                name = grp.tab1_section(f[4], f[2], False)   # the section this port belongs to (from the real purpose, before the conflict word is added)
                groups[name].append([int(f[0]), f[1], f[2], f[3], (CONFLICT_WORD + f[4]) if hit else f[4], False, RED_RGBA if hit else None, f[5] if len(f) > 5 else "", f[6] if len(f) > 6 else "", "", False])   # the row; red with a warning word when the port is in conflict
                if hit:   # a conflict inside this section
                    self.forced[grp.TAB_PORTS].add(name)   # the section stays open
                n += 1   # counts it
        self.total = n   # remembers the total
        r = 0   # counter of grey rows
        for line in rout.splitlines():   # one line per registered port that does not listen
            f = line.split("\t")   # splits into cells
            if len(f) == 6 and f[0].isdigit():   # a complete line: port, owner, bind, where, status, reason (notice lines start with NOTE and are shown in tab 3)
                kind = "Reserved for" if f[4] == "reserved" else "Registered, not running:"   # words for the two statuses
                hit = int(f[0]) in bad_ports   # True when this registered port is in conflict (for example two owners in the register)
                groups[grp.SEC_RESERVED].append([int(f[0]), "-", "not listening", "-", (CONFLICT_WORD if hit else "") + "%s %s (%s)%s" % (kind, f[1], RESERVED_WHERE.get(f[3], f[3]), (" - " + f[5]) if f[5] else ""), True, RED_RGBA if hit else GREY_RGBA, "-", "", "", False])   # a grey row; red with a warning word when the port is in conflict
                if hit:   # a conflict inside the reserved section
                    self.forced[grp.TAB_PORTS].add(grp.SEC_RESERVED)   # it stays open
                r += 1   # counts it
        self.total_reserved = r   # remembers how many grey rows there are
        for name in grp.TAB1_ORDER:   # the sections in their fixed order
            rows = groups[name]   # the rows of this section
            if not rows:   # an empty section is not shown
                continue   # next section
            red = name in self.forced[grp.TAB_PORTS]   # True when a conflict is inside
            parent = self.store.append(None, [0, "", "", "", "", False, RED_RGBA if red else None, "", "", grp.section_title(name, len(rows)), True])   # the section row with its count; red when a conflict is inside
            for row in rows:   # the ports of the section
                self.store.append(parent, row)   # below their section
        self.kstore.clear()   # removes the old Kubernetes rows
        self.forced[grp.TAB_K8S] = set()   # nothing in tab 2 can be in conflict
        spaces = {}   # namespace -> its service rows
        k = 0   # service row counter
        for line in kout.splitlines():   # one line per service
            f = line.split("\t")   # splits into cells
            if f[0] == "NOTE" and len(f) >= 2:   # a notice such as "Kubernetes is not running"
                self.kstore.append(None, ["-", f[1], "", "", "", -1, True, False])   # shows the notice in the Service column, outside any section
            elif len(f) == 5:   # a complete service line
                spaces.setdefault(f[0], []).append([f[0], f[1], f[2], f[3], f[4], int(f[4]) if f[4].isdigit() else -1, False, False])   # the row; the count is also kept as a number for sorting
                k += 1   # counts it
        for space in sorted(spaces, key=str.casefold):   # one section per namespace, in alphabetical order
            parent = self.kstore.append(None, [grp.section_title(space, len(spaces[space])), "", "", "", "", 0, False, True])   # the section row with its count
            for row in spaces[space]:   # the services of the namespace
                self.kstore.append(parent, row)   # below their section
        self.total_k8s = k   # remembers the total
        self.apply_sections(grp.TAB_PORTS)   # opens only the remembered sections and the ones with a conflict
        self.apply_sections(grp.TAB_K8S)   # the same for tab 2
        self.apply_conflicts(found)   # shows or hides the red bar, and warns with a dialog when the conflicts are new (this also updates the title)
        self.refresh_button.set_sensitive(True)   # allows the next refresh
        return False   # run this idle function only once

def offer_desktop_icon(parent):   # on the first start of the installed package, asks once whether a desktop icon is wanted
    try:   # the helper might be missing
        if subprocess.run([ICON_HELPER, "needed"], timeout=10).returncode != 0:   # already answered, icon exists, or not the installed package
            return False   # nothing to ask; False stops GLib from calling again
    except Exception:   # any failure
        return False   # the window works without the question
    dlg = Gtk.MessageDialog(transient_for=parent, modal=False, message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.YES_NO, text="Add a desktop icon for Show Ports?")   # a question with Yes and No
    def answered(dialog, response):   # runs when the user answers or closes the dialog
        dialog.destroy()   # removes the dialog
        word = {Gtk.ResponseType.YES: "add", Gtk.ResponseType.NO: "no"}.get(response)   # closing the dialog gives no word, so it asks again next time
        if word:   # Yes or No was clicked
            subprocess.run([ICON_HELPER, word], timeout=20)   # creates the icon or remembers No
    dlg.connect("response", answered)   # connects the buttons
    dlg.show()   # shows the question without blocking the window
    return False   # asked once per start

win = PortsWindow()   # creates the window
win.show_all()   # shows it
GLib.idle_add(offer_desktop_icon, win)   # asks about the desktop icon once the window is up
Gtk.main()   # runs until Close
