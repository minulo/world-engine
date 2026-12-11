#!/bin/sh
# How the real gsettings answers, which the stand-in of tests/test_linux_install.py copies and dock_step relies on.
#
#   handoff/linux_icon/gsettings_real.sh > handoff/linux_icon/gsettings_real.log 2>&1
#
# It needs gsettings (libglib2.0-bin), dconf-service, dbus and the schema of GNOME Shell (gnome-shell-common). It uses a
# home folder of its own, so nobody's settings are touched.
WORK=$(mktemp -d)
export HOME="$WORK" XDG_CONFIG_HOME="$WORK/.config" XDG_RUNTIME_DIR="$WORK/run" LANG=C.UTF-8
unset DBUS_SESSION_BUS_ADDRESS DISPLAY GSETTINGS_BACKEND
mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
dpkg-query -W -f '${Package} ${Version}\n' libglib2.0-bin dconf-service gnome-shell-common
echo "--- 1. a schema that is not installed: get"
gsettings get org.gnome.no-such-schema favorite-apps; echo "exit code $?"
echo "--- 2. no session bus: get, then set, then get again"
gsettings get org.gnome.shell favorite-apps; echo "exit code $?"
gsettings set org.gnome.shell favorite-apps "['a.desktop', 'world-engine.desktop']"; echo "exit code of set: $?"
gsettings get org.gnome.shell favorite-apps; echo "exit code $?"
echo "--- 3. with a session bus (dbus-run-session): set, get; an empty list; a name with an apostrophe; not a list"
dbus-run-session -- sh -c '
gsettings set org.gnome.shell favorite-apps "['"'"'a.desktop'"'"', '"'"'world-engine.desktop'"'"']"; echo "exit code of set: $?"
gsettings get org.gnome.shell favorite-apps
gsettings set org.gnome.shell favorite-apps "[]"; gsettings get org.gnome.shell favorite-apps
gsettings set org.gnome.shell favorite-apps "[\"it'"'"'s.desktop\", '"'"'b c.desktop'"'"']"; gsettings get org.gnome.shell favorite-apps
gsettings set org.gnome.shell favorite-apps "not a list"; echo "exit code of set: $?"
' 2>&1 | grep -v "^dbus-daemon\["
echo "--- 4. the keyfile backend, with no bus: set, get (what the test with the real gsettings uses)"
GSETTINGS_BACKEND=keyfile gsettings set org.gnome.shell favorite-apps "['k.desktop']"; echo "exit code of set: $?"
GSETTINGS_BACKEND=keyfile gsettings get org.gnome.shell favorite-apps
rm -rf "$WORK"
