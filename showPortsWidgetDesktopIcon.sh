#!/bin/bash
# Copyright 2026 Shrinivas Kodati
# SPDX-License-Identifier: Apache-2.0
# showPortsWidgetDesktopIcon.sh: offers a desktop icon to a user of the installed package and remembers the answer (no admin rights, never overwrites anything)
# usage: showPortsWidgetDesktopIcon.sh needed | add | no | ask-zenity

set -u   # a variable that was never set is an error, not an empty text
ROOT="$(dirname "$(readlink -f "$0")")"   # the folder of the program files
SRC="$(dirname "$ROOT")/applications/showportswidget.desktop"   # the menu entry of the installed package; a plain copy of the repository has none
CONF_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/showPortsWidget"   # the private settings folder of this user
ANSWER="$CONF_DIR/desktopIcon"   # remembers "yes" or "no", so the question is not repeated
DESK="$(xdg-user-dir DESKTOP 2>/dev/null)"   # the Desktop folder of this user, if the system knows it
[ -n "$DESK" ] || DESK="$HOME/Desktop"   # used when the helper program is not installed
ICON="$DESK/showportswidget.desktop"   # the desktop icon of the installed package
OTHER="$DESK/ShowPortsWidget.desktop"   # the desktop icon made by install.sh from a copy of the repository

usable() {   # true when this is the installed package and the user has a real Desktop folder
  [ -f "$SRC" ] && [ -d "$DESK" ] && [ "${DESK%/}" != "${HOME%/}" ]   # a Desktop equal to the home folder means the Desktop is switched off
}   # end of usable

taken() {   # true when something is already at either icon place, even a broken link
  [ -e "$ICON" ] || [ -L "$ICON" ] || [ -e "$OTHER" ] || [ -L "$OTHER" ]   # an existing icon or link is never replaced
}   # end of taken

needed() {   # true when the question should be shown
  usable && ! taken && [ ! -e "$ANSWER" ] && [ ! -L "$ANSWER" ]   # not yet answered and no icon yet
}   # end of needed

remember() {   # stores the answer: $1 is yes or no
  mkdir -p -m 700 "$CONF_DIR" 2>/dev/null   # creates the private folder when it is missing
  if [ ! -L "$CONF_DIR" ] && [ -O "$CONF_DIR" ]; then chmod 700 -- "$CONF_DIR" 2>/dev/null; fi   # also locks a folder that already existed, only your own real folder
  if [ -L "$ANSWER" ]; then return 1; fi   # never writes through a link
  printf '%s\n' "$1" > "$ANSWER" && chmod 600 "$ANSWER"   # readable by this user only
}   # end of remember

add() {   # creates the desktop icon
  usable || { echo "no icon: this is not the installed package, or there is no Desktop folder" >&2; return 1; }   # says why nothing happens
  if taken; then echo "no icon: a desktop icon of this tool already exists" >&2; return 1; fi   # leaves existing files alone
  ( set -C; cat -- "$SRC" > "$ICON" ) 2>/dev/null || { echo "no icon: $ICON could not be written" >&2; return 1; }   # set -C refuses to overwrite a file or follow a link
  chmod 755 "$ICON"   # a desktop icon must be executable
  gio set "$ICON" metadata::trusted true 2>/dev/null || true   # lets the icon start without a warning, where the desktop supports it
  remember yes   # the question is not repeated
  echo "created: $ICON"   # tells what was made
}   # end of add

ask_zenity() {   # the question for systems where the GTK window cannot be used
  needed && command -v zenity >/dev/null 2>&1 || return 0   # nothing to ask, or no way to ask
  local OUT RC   # the text and the exit code of the dialog
  OUT="$(zenity --question --title="Show Ports" --text="Add a desktop icon for Show Ports?" --ok-label="Yes" --cancel-label="Not now" --extra-button="No" 2>/dev/null)"; RC=$?   # three answers, so that closing the dialog is not taken as No
  if [ "$RC" -eq 0 ]; then add >/dev/null   # Yes
  elif [ "$OUT" = "No" ]; then remember no; fi   # No; "Not now" or closing asks again next time
}   # end of ask_zenity

case "${1:-}" in   # the word given to the script
  needed) needed ;;   # exit code 0 when the question should be shown
  add) add ;;   # creates the icon, also later after a No
  no) remember no ;;   # stores No
  ask-zenity) ask_zenity ;;   # asks with a Zenity dialog
  *) echo "usage: showPortsWidgetDesktopIcon.sh needed | add | no | ask-zenity" >&2; exit 2 ;;   # explains the words
esac   # end of the word list
