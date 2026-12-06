#!/bin/sh
# The documented install, run beside a real GNOME Shell with the Ubuntu Dock, and what the Shell then holds.
#
#   handoff/linux_icon/shell_dock.sh [OUT-FOLDER]          (as root, in a container of Ubuntu 24.04; no desktop needed)
#
# It needs: gnome-shell, gnome-shell-extension-ubuntu-dock, ubuntu-settings, yaru-theme-gnome-shell, python3-tk, dbus, xwayland, and a system message
# bus (it starts one if /run/dbus/system_bus_socket is missing). It makes a home folder of its own, starts a session
# bus there, starts GNOME Shell without a screen (--headless, one virtual monitor) in Ubuntu's mode (--mode=ubuntu,
# which turns the Ubuntu Dock on; MODE=user in the environment gives GNOME's plain mode instead), copies the
# engine's scripts/ and panel/ into a folder whose name holds a space, runs there what docs/RUNNING.md ends the
# Ubuntu install with (scripts/panel.command --install-app --yes), and then asks the Shell, through its Eval method
# (allowed by --unsafe-mode), what its favourites are and which icons the Dock holds, and counts the seconds until
# the Shell knows the entry. It runs the install a second time, and then the panel's Delete of the entry (the file
# removed), and asks again each time. Between the two it starts the entry as a click on its icon does, and then the
# panel from a terminal, and asks the Shell which application it lays the panel's window to (this part needs
# Xwayland, since Tk draws through X11). It takes a picture of the screen after each step. Nobody's own settings are
# touched: HOME is the folder it made. APPS=1 in the environment makes the folder ~/.local/share/applications before
# the Shell starts (a home folder that has one already).
set -u
ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
OUT=${1:-$ROOT/handoff/linux_icon}
MODE=${MODE:-ubuntu}
WORK=$(mktemp -d)
export HOME="$WORK/home" XDG_RUNTIME_DIR="$WORK/run" XDG_CURRENT_DESKTOP=ubuntu:GNOME LANG=C.UTF-8
unset XDG_DATA_HOME XDG_CONFIG_HOME DISPLAY WAYLAND_DISPLAY DBUS_SESSION_BUS_ADDRESS
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$OUT" && chmod 700 "$XDG_RUNTIME_DIR"
if [ ! -S /run/dbus/system_bus_socket ]; then mkdir -p /run/dbus && dbus-daemon --system --fork; fi
REPO="$WORK/world engine"
mkdir -p "$REPO" && cp -R "$ROOT/scripts" "$ROOT/panel" "$REPO/"
[ -z "${APPS:-}" ] || mkdir -p "$HOME/.local/share/applications"

cat > "$WORK/inside.sh" <<'INSIDE'
#!/bin/sh
REPO=$1 OUT=$2 MODE=$3
shell_eval() { gdbus call --session --dest org.gnome.Shell --object-path /org/gnome/Shell --method org.gnome.Shell.Eval "$1"; }
ICONS='(function () { let out = []; (function walk(a) { if (a.app && a.app.get_id) out.push(a.constructor.name + " " + a.app.get_id() + (a.mapped ? " shown" : " hidden")); a.get_children().forEach(walk); })(global.stage); return out; })()'
look() {
    echo "--- $1"
    echo "gsettings get org.gnome.shell favorite-apps:"; gsettings get org.gnome.shell favorite-apps
    echo "the Shell's own favourites (AppFavorites: the names it found an application for):"
    shell_eval 'global.settings.get_strv("favorite-apps").filter(id => Shell.AppSystem.get_default().lookup_app(id) !== null)'
    echo "the application the Shell knows as world-engine.desktop (name, icon):"
    shell_eval '(function () { let a = Shell.AppSystem.get_default().lookup_app("world-engine.desktop"); return a ? [a.get_name(), a.get_icon() ? a.get_icon().to_string() : null, a.app_info.get_commandline()] : null; })()'
    echo "every icon of an application on the stage (class, name, shown or hidden):"
    shell_eval "$ICONS"
    gdbus call --session --dest org.gnome.Shell.Screenshot --object-path /org/gnome/Shell/Screenshot --method org.gnome.Shell.Screenshot.Screenshot false false "$OUT/$2.png" 2>&1
}
known() { shell_eval 'Shell.AppSystem.get_default().lookup_app("world-engine.desktop") !== null' 2>/dev/null | grep -q "'$1'"; }
count() {                                         # count true|false: the seconds until the Shell knows the entry, or no longer does
    for i in $(seq 0 60); do
        if known "$1"; then echo "the Shell answered $1 to \"do you know world-engine.desktop\" after $i s"; return; fi
        sleep 1
    done
    echo "after 60 s the Shell still did not answer $1 to \"do you know world-engine.desktop\""
}
gnome-shell --headless --unsafe-mode --mode="$MODE" --virtual-monitor 1280x800 > "$OUT/gnome-shell.log" 2>&1 &
SHELL_PID=$!
for i in $(seq 1 60); do shell_eval 'true' >/dev/null 2>&1 && break; sleep 1; done
echo "$(gnome-shell --version); the mode of the session: $(shell_eval 'Main.sessionMode.currentMode')"
echo "extensions, and the state of each (1 is active): $(shell_eval 'Main.extensionManager.getUuids().map(u => u + " " + Main.extensionManager.lookup(u).state)')"
echo "is the overview shown: $(shell_eval 'Main.overview.visible')"
sleep 3
look "before the install" 0-before
echo "=== scripts/panel.command --install-app --yes"
"$REPO/scripts/panel.command" --install-app --yes; echo "exit code $?"
count true
sleep 2
look "after the install" 1-after-install
echo "=== the same a second time"
"$REPO/scripts/panel.command" --install-app --yes; echo "exit code $?"
sleep 3
look "after the second install" 2-after-second
echo "=== the entry"; cat "$HOME/.local/share/applications/world-engine.desktop"
PY=$("$REPO/scripts/panel.command" --print-python)
WINDOWS='global.get_window_actors().map(a => { let w = a.meta_window, app = Shell.WindowTracker.get_default().get_window_app(w); return [w.get_title(), w.get_wm_class(), w.get_wm_class_instance(), app ? app.get_id() : null]; })'
windows() {                                       # wait for a window, then: its title, its class, and the application the Shell lays it to
    for i in $(seq 0 40); do shell_eval "$WINDOWS" | grep -q "World Engine" && break; sleep 1; done
    echo "windows after $i s (title, class, instance, the application the Shell lays the window to):"; shell_eval "$WINDOWS"
    echo "the state of world-engine.desktop (0 stopped, 1 starting, 2 running): $(shell_eval 'Shell.AppSystem.get_default().lookup_app("world-engine.desktop").get_state()')"
}
if command -v Xwayland >/dev/null 2>&1; then
    echo "=== the entry started as a click on its icon starts it (Shell.App.activate)"
    shell_eval '(function () { Shell.AppSystem.get_default().lookup_app("world-engine.desktop").activate(); return "asked"; })()'
    windows
    sleep 2
    look "with the panel open, started from the icon" 2b-panel-open
    for pid in $(shell_eval 'Shell.AppSystem.get_default().lookup_app("world-engine.desktop").get_pids()' | tr -c '0-9' ' '); do kill "$pid"; done
    sleep 3
    echo "=== the panel started from a terminal, not from its icon: does its window count as the entry's?"
    X=$(sed -n 's/.*Using public X11 display \(:[0-9]*\).*/\1/p' "$OUT/gnome-shell.log" | head -n 1)
    AUTH=$(ls "$XDG_RUNTIME_DIR"/.mutter-Xwaylandauth.* 2>/dev/null | head -n 1)      # the Shell's key to its X11 display
    (cd "$REPO" && DISPLAY=$X XAUTHORITY=$AUTH exec "$PY" panel/world_engine_panel.py) > "$OUT/panel-from-terminal.log" 2>&1 &
    PANEL_PID=$!
    windows
    kill $PANEL_PID; sleep 3
else
    echo "=== no Xwayland here: the panel's window (Tk draws through X11) was not opened"
fi
echo "=== the panel's Delete of what it installed (control.Controller.delete_everything)"
"$PY" -c 'import sys; sys.path.insert(0, sys.argv[1] + "/panel"); import control; c = control.Controller(sys.argv[1]); print("removed:", [str(p) for p in c.delete_everything()])' "$REPO"
count false
sleep 2
look "after Delete" 3-after-delete
kill $SHELL_PID; wait $SHELL_PID 2>/dev/null
INSIDE
chmod +x "$WORK/inside.sh"
{
    echo "date: $(date -u +%Y-%m-%dT%H:%M:%SZ)   commit: $(git -C "$ROOT" rev-parse --short HEAD)$(git -C "$ROOT" diff --quiet HEAD -- panel scripts || echo ' with changes in panel/ or scripts/')"
    . /etc/os-release; echo "system: $PRETTY_NAME"
    dpkg-query -W -f '${Package} ${Version}\n' gnome-shell gnome-shell-extension-ubuntu-dock ubuntu-settings libglib2.0-bin dconf-service python3-tk xwayland yaru-theme-gnome-shell
    echo "MODE=$MODE APPS=${APPS:-}"
    dbus-run-session -- "$WORK/inside.sh" "$REPO" "$OUT" "$MODE" 2>&1 | grep -v "^dbus-daemon\[" 
} > "$OUT/shell_dock.log" 2>&1
sed -i "s#$WORK#WORK#g" "$OUT/shell_dock.log" "$OUT/gnome-shell.log"
rm -rf "$WORK"
echo "written: $OUT/shell_dock.log"
