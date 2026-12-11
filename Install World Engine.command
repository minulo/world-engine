#!/bin/sh
# Install World Engine on this Mac: double-click this file in the Finder. It opens a Terminal window and
#   1. finds a Python with tkinter, which the control panel needs (and offers to install one with Homebrew),
#   2. makes the app "World Engine" in the Applications folder of your home folder (~/Applications),
#   3. puts it in the Dock (it asks first), and
#   4. opens it: press Start in it, and the first start sets the engine up and builds the world.
# From then on open World Engine from the Dock, the Applications folder or Spotlight, like any app. It changes
# nothing else. If macOS will not open this file (a copy downloaded as a ZIP; a git clone is not asked about): on
# macOS 15 and later, System Settings, Privacy & Security, Open Anyway; before that, right-click it and choose Open.
#
#   "./Install World Engine.command"              in Terminal: the same, asking before each change
#   ... --yes            answer yes to every question (for scripts)
#   ... --no-dock        leave the Dock as it is          ... --no-open    do not open the app at the end
#   ... --dest FOLDER    make the app in FOLDER, not ~/Applications
#   ... --python EXE     use this Python (it needs tkinter)
set -u

ROOT=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
YES='' DOCK=1 OPEN=1 DEST='' PYTHON=''
while [ $# -gt 0 ]; do
    case "$1" in
        --yes) YES=1 ;;
        --no-dock) DOCK='' ;;
        --no-open) OPEN='' ;;
        --dest) DEST=${2:?--dest needs a folder}; shift ;;
        --python) PYTHON=${2:?--python needs a path}; shift ;;
        -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done

say() { printf '%s\n' "$*"; }
ask() {                                           # ask "question": 0 for yes (Return alone is yes), 1 for no
    [ -n "$YES" ] && return 0
    printf '%s [Y/n] ' "$1"
    read -r answer || return 1
    case "$answer" in ''|y|Y|yes|Yes|YES) return 0 ;; *) return 1 ;; esac
}
finish() {                                        # end; in a window of its own, keep it open until read
    if [ -z "$YES" ] && [ -t 0 ]; then printf '\nPress Return to close this window. '; read -r _ || true; fi
    exit "$1"
}

say "World Engine: installing on this Mac."
say "This makes an app called World Engine in your Applications folder and, if you agree, puts it in the Dock."
say ""
MAC=''
[ "$(uname -s)" = Darwin ] && MAC=1
if [ -z "$MAC" ] && [ -z "$DEST" ]; then
    say "This installer is for macOS. On Windows double-click scripts\\panel.cmd; on Linux run scripts/panel.command --install-app."
    finish 2
fi

# 1. The processor: the engine's packages have no build for Intel Macs (docs/RUNNING.md, section 1)
if [ -n "$MAC" ] && [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" != 1 ]; then
    say "This Mac has an Intel processor. The engine's packages have no build for it, so Start will stop with an"
    say "explanation; the engine runs there in Docker instead (docs/RUNNING.md, section 1, Docker)."
    ask "Install the app anyway?" || finish 1
fi

# 2. A Python with tkinter
find_python() { "$ROOT/scripts/panel.command" ${PYTHON:+--python "$PYTHON"} --print-python 2>/dev/null; }
PY=$(find_python)
if [ -z "$PY" ]; then
    say "No Python 3.13 (or 3.12, 3.14) with tkinter was found. The panel needs one."
    if command -v brew >/dev/null 2>&1; then
        say "Homebrew can install it: brew install python@3.13 python-tk@3.13 (a few minutes)."
        if ask "Install it now?"; then
            brew install python@3.13 python-tk@3.13 || { say "Homebrew could not install it (see above)."; finish 1; }
            PY=$(find_python)
        fi
    else
        say "Install Python 3.13 from https://www.python.org/downloads/macos/ (its installer includes tkinter),"
        say "then double-click this file again."
        if ask "Open that page now?"; then open "https://www.python.org/downloads/macos/" >/dev/null 2>&1 || true; fi
        finish 1
    fi
    if [ -z "$PY" ]; then
        say "Still no Python with tkinter. Install Python 3.13 from https://www.python.org/downloads/macos/ , then try again."
        finish 1
    fi
fi
say "Python: $PY"

# 3. Git, for the panel's Upgrade and its list of versions (a warning only: the app works without it)
if [ ! -e "$ROOT/.git" ]; then
    say ""
    say "Note: this folder is not a Git clone (was it downloaded as a ZIP?). The app works, but the panel's Upgrade"
    say "and its list of versions need one. To get one, run in Terminal, in the folder that should hold it:"
    say "  git clone https://github.com/minulo/world-engine.git"
elif [ -n "$MAC" ] && ! xcode-select -p >/dev/null 2>&1; then
    say ""
    say "Git is not installed: the panel's Upgrade and its list of versions need it. Apple's command line tools include it."
    if ask "Install them now (a window of Apple's opens)?"; then xcode-select --install >/dev/null 2>&1 || true; fi
fi

# 4. The app, made by the panel's own code (panel/control.py, install_mac_app), which the panel's Delete also removes
say ""
OUT=$("$PY" "$ROOT/panel/world_engine_panel.py" --install-app --kind app ${DEST:+--dest "$DEST"} 2>&1)
APP=$(printf '%s\n' "$OUT" | sed -n 's/^made //p' | head -n 1)
if [ -z "$APP" ] || [ ! -d "$APP" ]; then
    say "The app could not be made:"
    say "$OUT"
    finish 1
fi
say "Made $APP"

# 5. The Dock: once, and only if asked
if [ -n "$MAC" ] && [ -n "$DOCK" ] && command -v defaults >/dev/null 2>&1; then
    ENCODED=$(printf '%s' "$APP" | sed 's/%/%25/g; s/ /%20/g')       # as the Dock writes it: file:///.../World%20Engine.app/
    if defaults read com.apple.dock persistent-apps 2>/dev/null | grep -F -e "$APP" -e "$ENCODED" >/dev/null 2>&1; then
        say "World Engine is in the Dock already."
    elif ask "Put World Engine in the Dock?"; then
        if defaults write com.apple.dock persistent-apps -array-add "<dict><key>tile-data</key><dict><key>file-data</key><dict><key>_CFURLString</key><string>file://$ENCODED/</string><key>_CFURLStringType</key><integer>15</integer></dict></dict></dict>"; then
            killall Dock >/dev/null 2>&1 || true                        # the Dock starts again and reads its list
            say "World Engine is in the Dock."
        else
            say "The Dock could not be changed: drag World Engine from the Applications folder to the Dock instead."
        fi
    fi
fi

# 6. Open it
say ""
if [ -n "$MAC" ] && [ -n "$OPEN" ]; then
    open "$APP" >/dev/null 2>&1 || say "Could not open the app: open it from the Applications folder."
    say "World Engine is opening. In it, press Start: the first start sets the engine up and builds the world, which"
    say "takes a few minutes. Tick Magic first for the world with the invented magic system."
fi
say "Done. From now on open World Engine from the Dock, the Applications folder or Spotlight (type: World Engine)."
finish 0
