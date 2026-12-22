# Running the world engine on your computer

Every operation, for every system, in one place: [install](#1-install), [open](#2-open-the-app),
[close](#3-close-the-app), [upgrade](#4-upgrade), [delete](#5-delete), and [when something goes wrong](#6-when-something-goes-wrong).
A window does the same with buttons and shows whether the engine is running:
[the control panel](#the-control-panel).
Pick your system in each section. What the launcher does, the time and disk it takes, and what was tested where are
in the README, under "Run it on your computer".

| Your computer | Use |
|---|---|
| macOS on Apple silicon (M1 and later) | the app World Engine in the Dock, which the install of section 1 makes; or the launcher, `scripts/run.sh` |
| Ubuntu (or another Linux) | the icon World Engine in the Ubuntu Dock and among the applications, which the install of section 1 makes; or the launcher, `scripts/run.sh` |
| Windows 10 or 11 | the shortcut World Engine on the Desktop and in the Start menu, which the install of section 1 makes; or the launcher, `scripts\run.cmd` |
| macOS on an Intel processor | Docker: the engine's pinned packages cannot be installed there |
| Any of these, if you prefer containers | Docker |

## The control panel

The control panel is a small window, "World Engine", that shows whether the world engine is running and has a button
for each operation of this page. It is an alternative to the commands of sections 2 to 5, not a replacement: both work
on the same folder, and the panel also sees, and can stop, a server that was started from a terminal. Install the
engine first (section 1); the panel's first Start does the rest.

The panel needs Python with tkinter. The installers from python.org include it, on Windows and on macOS. Homebrew's
Python does not: add it with `brew install python-tk@3.13`. Ubuntu's Python does not either: add it with
`sudo apt install python3-tk` (section 1 does).

### Open it

| System | The first time, in the `world-engine` folder | From then on |
|---|---|---|
| Windows | The install of section 1 ends with it: `.\scripts\panel.cmd -InstallShortcut`. Or: `.\scripts\panel.cmd` in PowerShell, or double-click `panel.cmd` in the `scripts` folder, then press **Install shortcut** | "World Engine" on the Desktop or in the Start menu |
| macOS | The install of section 1 ends with it: `"./Install World Engine.command" --yes` in Terminal. Or: double-click `Install World Engine.command` in the Finder. It opens a Terminal window, finds a Python with tkinter (and offers to install one with Homebrew, or opens python.org's page), makes the app, asks whether to put it in the Dock, and opens it. Or: `scripts/panel.command` in Terminal, then press **Install app** (or run `scripts/panel.command --install-app`) | "World Engine" in the Dock, in the Applications folder of your home folder (`~/Applications`), or from Spotlight |
| Ubuntu | The install of section 1 ends with it: `scripts/panel.command --install-app --yes` in a terminal. It makes the entry World Engine among your applications and puts it in the Ubuntu Dock. Or: `scripts/panel.command`, then press **Install icon**, which asks about the Dock | "World Engine" in the Dock (the strip of icons at the left of the screen), or under **Show Apps** (the button at the Dock's foot), or by pressing the Super key and typing its name |

The shortcut, the app and the entry open the panel of the folder they were made from. If you move the folder, open the
panel from the folder's new place and install them again (on a Mac: double-click `Install World Engine.command` again;
it makes the app afresh and leaves the Dock as it is if World Engine is there already; on Ubuntu:
`scripts/panel.command --install-app` again, which does the same).

`Install World Engine.command` changes nothing else. In Terminal it takes `--yes` (answer yes to each question),
`--no-dock`, `--no-open`, `--dest FOLDER` and `--python EXE`; `--help` lists them. It is tested with stand-ins for
macOS's commands (`tests/test_mac_install.py`), and the workflow runs it on a Mac runner. That runner's Dock is no
person's: that World Engine appears in your Dock after the installer's `defaults write com.apple.dock` and a restart
of the Dock was not seen by anyone [UNVERIFIED]. If it does not appear, drag the app from `~/Applications` to the Dock.

On Ubuntu, `scripts/panel.command --install-app` does two things and changes nothing else.

1. It writes one file, `~/.local/share/applications/world-engine.desktop`: a desktop entry, the kind of file from which
   Ubuntu's desktop (GNOME) and other Linux desktops draw their list of applications. It names the panel of this
   folder, the Python that ran the install, and the icon `panel/assets/world-engine.png`. It carries a line that says
   which folder's panel made it; a file of that name without such a line is somebody else's, and the install then
   stops and leaves it alone.
2. It asks "Put World Engine in the Dock? [Y/n]" and, on yes, adds the name `world-engine.desktop` at the end of the
   Dock's list (GNOME Shell's list of favourites, which the Ubuntu Dock shows: `gsettings get org.gnome.shell
   favorite-apps`). It does not ask when the name is there already, and then changes nothing. `--yes` answers yes
   without asking; `--no-dock` leaves the Dock as it is. On a desktop that is not GNOME (no `gsettings` command, or
   none that knows GNOME Shell) it says so in one sentence and makes the entry alone: look for World Engine in that
   desktop's own list of applications.

The Dock shows the icon a few seconds after the command has ended, without logging out. What was checked, and how
[MEASURED on 2026-12-06 in a container of Ubuntu 24.04.5, not on a person's desktop; "How it knows, and what was
checked", below]: beside a real GNOME Shell 46.0 in Ubuntu's mode with the Ubuntu Dock, run without a screen, the
command of section 1 put a World Engine icon in the Dock 6 seconds later; a second run changed nothing; started from
that icon, the panel's window opened and counted as that icon's; the panel's **Delete…** took the icon out of the
Dock again. Not seen by anyone: the same on a real Ubuntu desktop, with a screen, a mouse and a person's own settings
[UNVERIFIED]. If the icon is not in the Dock half a minute after the install, read what the install printed (it says
why it left the Dock alone); or press the Super key, type World Engine, right-click it and choose **Pin to Dash**.

### The light

The panel asks the engine itself, every two seconds, whether it answers (`GET /api/world` on 127.0.0.1 at the panel's
port). The light is green only when the engine answers, whoever started it; a port that another program holds is not
taken for the engine.

| Light | Words | Meaning |
|---|---|---|
| grey | Stopped | Nothing answers on the port. |
| amber | Installing | The launcher makes `.venv` and installs the packages (the first start, or after a reset, or after an upgrade that changed `requirements.lock`). |
| amber | Building the world | The launcher builds the world: one to two minutes for the preview. |
| amber | Starting, Stopping, Working | The server is starting or stopping, or the panel is upgrading or deleting. |
| green | Running | The engine answers. Under the light are its address (click it to open the viewer), the world, the process number and how long it has run. |
| red | Error | The launcher stopped with an error, or another program holds the port. The reason is under the light; **Details** shows everything the launcher printed. |

### The buttons

Each button is greyed out when it makes no sense (Start while the engine runs, for example). Pointing at a button shows
what it does at the foot of the window.

| Button | What it does |
|---|---|
| **Start** | Runs the launcher of section 2 without a browser (`scripts/run.sh --no-browser` on macOS and Ubuntu, `scripts\run.ps1 -NoBrowser` on Windows), with the port and the world of the settings. Its output appears under **Details** and in `.worldengine/launcher.log`. |
| **Stop** | Stops the engine: it asks the server to stop, and if the server does not, it ends the process. This works for a server started from a terminal too. In the middle of a build it warns first: the world being built is thrown away, because a world is written to disk only at the very end. At most a folder `<world>.partial` is left, which the next build removes. |
| **Open in browser** | Opens the viewer. |
| **Upgrade…** | Asks first. It stops the engine if it runs and fetches the newest code of the version chosen under **Version**: of the version this copy is on already with `git pull --ff-only`, of another one by switching to it (`git fetch`, then `git checkout`). If the code changed, it deletes the default world `worlds/first.zarr`, and `worlds/first-magic.zarr`, the default world with magic, so that the next start builds it with the new engine (section 4 says why). Other worlds are kept. If Git is missing, the repository cannot be reached, or your copy has changes or commits of its own that stand in the way, it says so and changes nothing. Afterwards it offers to start; if the panel's own code changed, it offers to open the panel again instead, so that the new panel is the one you use. |
| **Rebuild world…** | Asks first. It deletes the selected world and starts, which builds the world again. |
| **Reset environment…** | Asks first. It deletes `.venv` (about 450 MB); the next start makes it again and downloads the packages. Use it when the packages are broken. |
| **Open folder** | Shows the `world-engine` folder in Explorer, the Finder or Ubuntu's file manager. |
| **Install shortcut** (Windows), **Install app** (macOS), **Install icon** (Ubuntu) | Makes the shortcuts, the app or the entry described above. On Ubuntu it then asks whether to put World Engine in the Dock. |
| **Delete…** | Asks first, with the list of what it removes: `.venv`, `worlds/`, `.worldengine/` (the panel's settings and logs) and the shortcuts, the app or the entry it installed. It does not remove the `world-engine` folder itself, Python or Git. After the panel has closed, delete the folder as section 5 says. |
| **Details**, **Copy log**, **Open log** | Show the launcher's output, copy it (to send to someone who helps), or open its file. |
| Settings: **Port**, **World** | The port (8765 unless you change it) and the world to serve: one of the worlds in `worlds/`, or a new name, which Start builds. The panel keeps them in `.worldengine/panel.json`. They can be changed while the engine is stopped. |
| Settings: **Seed**, **New world** | The seed of the world that **Start** builds: a whole number from 1 to 999,999,999, or nothing for the default world. A seed N chooses the world `worlds/preview-seedN.zarr` (with **Magic**, `worlds/preview-seedN-enchanted.zarr`), the name the launcher gives a world built from that seed, so the seed and the world follow each other: choosing such a world under **World** shows its seed. **New world** asks first, draws a seed at random whose world is not built yet, stops the engine if it runs, and starts, which builds the new planet (one to two minutes; about three with **Magic**). The world you had is kept: choose it again under **World**. On the same computer a seed gives the same planet every time; on another, the numbers differ a little (section 6). |
| Settings: **Trade** | The switch for the invented economy (the fantasy layer `economy`): a world that **Start** builds then has people where the land and the water feed them, market towns, seven goods (grain, herds, fish, timber, salt, ore, wares) each with a supply, a demand and a price in every settled cell, and trade between the towns by land, river and sea. It reads the world and changes nothing of it. A world the panel named gives way to the layer's world (`worlds/first-economy.zarr`, or a seed's `worlds/preview-seedN-economy.zarr`); with **Magic** ticked too, both are laid (`worlds/first-enchanted-economy.zarr`). The viewer then shows the towns and the ways of trade on the map (the box "Trade on the map"), and every field of the layer under **Field**, family "Economy (invented)". Every rule of it is made up, and the viewer says so. |
| Settings: **Magic** | The switch for the whole invented magic system (the fantasy layer `enchanted`, which lays `magic`, `magic-warming` and `realm` before it): a world that Start builds then has mana, and the mana changes it: its heat warms the climate, tempest mana calls water into the air over land, which falls as rain, and where mana gathers it works wonders (sky isles, crystal wastes, ember fields, rime groves, storm crowns, everbloom, glimmer sea). It also has the Realm, a second land beyond the veil made of the world's mana, which the viewer shows with the switch **World / The Realm**. Ticking the box moves the default world to `worlds/first-enchanted.zarr`; clearing it moves it back to the plain world, which stays as it was. A magic world takes about two and a half minutes to build on the preview mesh (the plain one about one and a half). All of it is invented and claims nothing about any real world. |
| Settings: **Version**, **Check for new** | The version of the engine to run: one of the branches of the repository this copy was cloned from, the newest first, each with the date of its newest commit. The line below says which version this copy is on, at which commit, and whether a newer commit is there. Choosing one changes nothing by itself: **Upgrade…** then switches to it. The panel asks the repository for its versions once when it opens (`git fetch`, which changes no file of the engine); **Check for new** asks again. Without a network the list is the one the copy had. |

### Choosing a version

A version is a branch of the repository: a line of work with a name, such as `main`, or a branch that holds a
feature that has not been merged yet. Until now, running such a feature meant typing `git fetch` and `git checkout`
in a terminal. The panel does it:

1. Open the panel. Under **Settings**, open the **Version** list (press **Check for new** first if the version you
   want is not there).
2. Choose the version. The line below shows what its newest commit says.
3. Press **Upgrade…** and confirm. The panel stops the engine, switches the folder to that version, and deletes the
   default world if the code changed.
4. If it offers to open the panel again, say yes: the new version may have a newer panel. Then press **Start**; the
   world is built again with the new engine.

The same steps bring you back to the version you had. A switch either happens as a whole or not at all: the panel
refuses, and changes nothing, when the chosen version is not in the repository (any more), when files of the engine
that you changed in the folder would be overwritten, when your copy has a branch of that name with commits of its
own, or when the repository cannot be reached. Worlds other than the default one are kept, also those that another
version built; a world built by other code is served with a warning that the engine's code has changed since.

A copy whose panel has no **Version** list yet gets it with one ordinary **Upgrade…**, if the version it is on has
the list by now; close the panel and open it again afterwards. Otherwise leave that version once by hand (section 4,
"To another version").

When you close the panel while the engine runs, it asks whether to leave it running. **Keep running** closes the window
and the engine goes on serving (open the panel again to stop it); **Stop and quit** stops it first.

### How it knows, and what was checked

While it runs, `serve` writes `.worldengine/server-<port>.json`: its process number, address, world, start time and
engine version, and a token with which the panel asks it to stop (`POST /api/stop`, which the server refuses without
that token). It removes the file when it stops on Ctrl+C, on SIGTERM, on the panel's request or at the end of
`--check`. A file left by a server that was killed is recognised (its process has gone, or nothing answers on its
port) and removed. A server of an older engine writes no such file: the panel shows it as running, but it can be
stopped only where it was started.

On Linux, where the panel was written, it ran with Tk 9.0 on a virtual screen: its self-test showed every state, and a
real Start from the window made `.venv`, built the preview world and served it; the server went on running after the
window was closed with "Keep running", and a newly opened panel then stopped it [MEASURED on 2026-11-02 with Python 3.13.14 of python-build-standalone and Tk 9.0.3 under Xvfb: Start to Installing 1 s, to Building the world 39 s, to Running 187 s; python.org and setup-python ship Tk 8.6, which was not run here]. The
workflow `.github/workflows/local-run.yml` runs the following on Windows and macOS: the self-test of the window with
setup-python's Python; Start, Running and Stop through the panel's control layer with the real launcher; the stop of a
server started as from a terminal; the shortcut on Windows (made into a folder of the runner); and on macOS the app,
whose Info.plist is checked with `plutil -lint` and which is then opened with `open`. Every one of these steps passed
on windows-latest (Tk 8.6.15, the vista theme) and macos-latest [MEASURED: GitHub Actions run 41530268296, 2026-11-02].
The first run on Windows found that a closed port of the same computer is refused only after about 2 s there, which
the panel's Stop then took for a server still running; the panel now waits long enough. Nobody has used the panel
by hand on Windows or on a Mac.

The **Version** list was checked on Linux [MEASURED on 2026-11-12: Python 3.13.14 of python-build-standalone, Tk 9.0.3
under Xvfb, git 2.43.0]. Six tests of `tests/test_panel.py` move real Git repositories to another version, on along
it, and back, and through each refusal, where they check that nothing changed. In a fresh clone of this repository the
window itself, with a later version chosen and both of its questions answered with yes, switched the folder, deleted
the default world, kept another world, and opened the later version's panel while the old window closed. The first
such run showed that the closing window still read its queue once more and printed an error; it no longer does. On
Windows and macOS the workflow runs the same tests and the self-test of the window, which shows a made-up list of
versions; nobody has chosen a version by hand there.

The icon on Ubuntu was checked in four ways, none of them a person at a desktop [all MEASURED on 2026-12-06 in a
container of Ubuntu 24.04.5 LTS; the logs, the script and the pictures are in `handoff/linux_icon/`].

- With stand-ins (`tests/test_linux_install.py`): `scripts/panel.command --install-app` runs with a made-up `gsettings`
  that records its calls, on a PATH that holds nothing else of the system's. The entry's lines; the Dock's list once
  and not twice; every "no" (the answer n, no answer at all, `--no-dock`); no `gsettings`; a `gsettings` without GNOME
  Shell's list; a file of the entry's name that somebody else made; and a `gsettings` that returns success and
  changes nothing, which is what the real one does outside a desktop session (over SSH): the install reads the list
  again and says that the Dock was not changed.
- With freedesktop.org's own tools: `desktop-file-validate` 0.27 finds nothing wrong with the entry, and `gio launch`
  (GLib 2.80.0, the code GNOME starts applications with) starts from it exactly the command meant, for folder names
  with spaces, quotes, dollar signs, backticks and backslashes. One case fails and is kept as an expected failure: if
  the Python itself stands in a folder with a percent sign in its name, GLib does not load the entry.
- With the real `gsettings` 2.80.0 and GNOME Shell's real schema, writing to a file of the test's own: the list gets
  the name once, and the second run says it is there already.
- Beside a real GNOME Shell 46.0 with the Ubuntu Dock 90ubuntu3, in Ubuntu's mode, without a screen
  (`handoff/linux_icon/shell_dock.sh`): what "Open it", above, reports. The pictures there show the globe in the Dock.

The Desktop Entry Specification of freedesktop.org, which defines the entry's lines, could not be opened from the
build environment; the lines rest on freedesktop.org's validator and on GLib, read as source and run
(`docs/BUILD_NOTES.md`, section 38). Not checked at all: Ubuntu 22.04, 25.04, 25.10 and 26.04; a desktop other than
GNOME; a click with a mouse [UNVERIFIED].

Two things about the macOS app were not checked by hand:

- Gatekeeper. macOS checks an app when it is first opened if the app carries the quarantine attribute, which the
  program that downloaded it sets [DOCUMENTED: Apple, WWDC 2019 session 701, "Advances in macOS Security"; Howard
  Oakley, "Quarantine and the quarantine flag", eclecticlight.co, 2020; both seen through a search, not read in full].
  The panel writes the app's files itself and downloads nothing, so the app should carry no such attribute and open
  without a prompt, although it is not signed [INFERRED; the workflow checks that the attribute is absent]. If macOS
  does ask, right-click the app, choose Open, and confirm once. The same holds for `Install World Engine.command`
  itself: a git clone sets no quarantine attribute, so the Finder opens it without asking; a copy downloaded as a ZIP
  file carries one. Then, on macOS 15 and later, open System Settings, Privacy & Security, and press Open Anyway; on
  earlier versions right-click the file and choose Open [UNVERIFIED: from Apple's notes on macOS 15, not tried here].
- The app runs the panel with the Python that installed it, so the Dock and the menu bar may show "Python" rather than
  "World Engine" [UNVERIFIED].

## 1. Install

You do this once. The first time you open the app (section 2) it also downloads about 100 MB of packages and builds
the default world, which takes a few minutes.

### macOS (Apple silicon)

Needs [Homebrew](https://brew.sh). `python-tk@3.13` is tkinter, the part of Python that draws the app's window;
Homebrew's Python comes without it.

```
brew install python@3.13 python-tk@3.13 git
git clone https://github.com/minulo/world-engine.git
cd world-engine
"./Install World Engine.command" --yes
```

The last line is the installer, and it is the step that makes the icon. It makes the app World Engine, with its icon, in
the Applications folder of your home folder (`~/Applications`), puts the app in the Dock, and opens it. For the Dock it
adds one entry to the Dock's own list of apps and restarts the Dock, which vanishes for a moment; World Engine then
stands last among the apps [INFERRED: the entry is added at the end of the list]. Run again, it makes the app afresh
and leaves the Dock alone if World Engine is there already. `--yes` answers yes to each of the installer's questions, of
which the Dock is one; without it the installer asks first, and `--no-dock` leaves the Dock as it is. Double-clicking
`Install World Engine.command` in the Finder does the same as the line without `--yes`: press Return at
"Put World Engine in the Dock? [Y/n]".

In the window that opens, press **Start** (section 2). From then on, click World Engine in the Dock.

Nobody has seen yet that the icon appears in a person's Dock [UNVERIFIED; "The control panel", above, says what was
checked]. If it is not there after the install, drag World Engine from `~/Applications` to the Dock.

Without Homebrew: install Python 3.13 from [python.org](https://www.python.org/downloads/macos/), whose installer
includes tkinter, and Git with Apple's command line tools (`xcode-select --install`); then run the last four lines.

### Ubuntu 25.04 or 25.10

```
sudo apt update
sudo apt install -y git python3.13 python3.13-venv python3-tk
git clone https://github.com/minulo/world-engine.git
cd world-engine
scripts/panel.command --install-app --yes
```

### Ubuntu 22.04, 24.04 or 26.04

Python 3.13 is not in these releases' own archive; the deadsnakes archive has it.

```
sudo apt update
sudo apt install -y git software-properties-common
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.13 python3.13-venv python3-tk
git clone https://github.com/minulo/world-engine.git
cd world-engine
scripts/panel.command --install-app --yes
```

On Ubuntu, any release, the last line is the step that makes the icon. It writes the entry World Engine, with its
icon, into the list of applications of your home folder (`~/.local/share/applications/world-engine.desktop`) and adds
it at the end of the Ubuntu Dock, the strip of icons at the left of the screen; it prints the file it made and
"World Engine is in the Dock." The icon appears there a few seconds later, without logging out. `--yes` answers yes
to the one question the command has, "Put World Engine in the Dock? [Y/n]"; without it the command asks first, and
`--no-dock` leaves the Dock as it is. Run again, it writes the entry afresh and leaves the Dock alone if World Engine
is there already. Unlike the Mac installer, it does not open the panel: click the new icon, then press **Start**
(section 2).

`python3-tk` is tkinter, the part of Python that draws the panel's window, for the Python that comes with Ubuntu. The
panel runs with any Python 3.13, 3.12 or 3.14 that has tkinter, and needs nothing else; the engine itself runs with
Python 3.13 in its own environment, which the first Start makes. So the panel runs with Ubuntu's own Python on 24.04
(3.12), 25.10 (3.13) and 26.04 (3.14) [MEASURED on 24.04, where the command above chose `/usr/bin/python3.12`;
for 25.10 and 26.04 DOCUMENTED only: the package lists of archive.ubuntu.com, read on 2026-12-06, hold `python3-tk`
3.13.5 and 3.14.3; 25.04 was not looked at]. On 22.04 Ubuntu's own Python is 3.10, which the panel does not take:
there install the tkinter of the deadsnakes Python as well, `sudo apt install -y python3.13-tk`, before the last line
[UNVERIFIED: that the deadsnakes archive has a package of that name; its list could not be opened from the build
environment]. If the last line says that no Python with tkinter was found, that is what is missing.

Nobody has seen this on a real Ubuntu desktop yet; it was run beside a real GNOME Shell with the Ubuntu Dock in a
container ["The control panel", above, says what was checked]. If the icon is not in the Dock after half a minute,
press the Super key, type World Engine, right-click it and choose **Pin to Dash**. On another desktop than Ubuntu's
(KDE, Xfce and others) the command makes the entry, says in one sentence that it left the Dock alone, and World Engine
should then stand in that desktop's own list of applications [INFERRED: such desktops read the same folder of
entries; none was tried].

### Windows 10 or 11 (PowerShell)

```
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
```

Close PowerShell and open a new window, so that it finds Python and Git. Then:

```
git clone https://github.com/minulo/world-engine.git
cd world-engine
.\scripts\panel.cmd -InstallShortcut
```

The last line puts World Engine, with its icon, on the Desktop and in the Start menu's list of programs; it prints the
two files it made. Open it from there (section 2).

Windows has no Dock; what comes nearest is the taskbar, the strip of icons along the bottom of the screen. The install
does not pin World Engine there, because Windows gives a program no way to pin itself without you: the one programming
interface for it shows a dialog that you must confirm, and for a desktop program Microsoft must first unlock it
[DOCUMENTED: Microsoft Learn, "Pin your app to the taskbar" and its "Taskbar pinning sample"; seen through a search on
2026-12-06, not read in full]. To pin it yourself, open the Start menu, find World Engine, right-click it and choose
**Pin to taskbar** [UNVERIFIED for this shortcut: the step is Windows's usual one, from a search's summary; nobody
tried it with World Engine].

Clone into a folder that OneDrive does not keep in step (Documents and Desktop often are), and keep the folder's path
short (under about 120 characters).

### Docker (Intel Macs, or any system)

Install Docker Desktop (macOS, Windows) or Docker Engine (Linux), then:

```
git clone https://github.com/minulo/world-engine.git
cd world-engine
docker compose build
```

If the repository is private, `git clone` asks you to sign in to GitHub: a personal access token works as the
password, or sign in first with `gh auth login` (GitHub's command-line tool).

## 2. Open the app

With the icon that the install of section 1 made:

| System | How |
|---|---|
| macOS | click World Engine in the Dock (or open it from `~/Applications`, or from Spotlight) |
| Ubuntu | click World Engine in the Dock (or press the Super key and type World Engine, or find it under **Show Apps**) |
| Windows | double-click World Engine on the Desktop, or choose it in the Start menu |

This opens the control panel, not the browser. Press **Start**; the light turns green when the engine answers, and
**Open in browser** then opens the viewer. The first time, Start makes `.venv`, installs the packages and builds
`worlds/first.zarr`, and the light shows Installing and Building the world meanwhile ("The control panel", above).

Or with a command, in the `world-engine` folder:

| System | Command |
|---|---|
| macOS, Ubuntu | `scripts/run.sh` |
| Windows, PowerShell | `.\scripts\run.cmd` |
| Windows, Explorer | double-click `run.cmd` in the `scripts` folder |
| Docker | `docker compose up` |

The browser opens the viewer at **http://127.0.0.1:8765/** (with Docker, open http://localhost:8765/ yourself).
If no browser opens, type the address in. The first time, the launcher makes `.venv`, installs the packages and
builds `worlds/first.zarr` before it serves; later it opens at once.

The viewer opens with a drawing of the world (the illustrated look); the **Data** button, or choosing a field, shows
any one field exactly as stored. Drag to turn the globe; to zoom, scroll, pinch, double-click or press the + and −
buttons on the map; click a cell for its values and its "why" answer. The day slider under "Storms and weather" steps through the days.

Options (on Windows the same with one dash and a capital: `-Port`, `-Seed`, `-World`, `-Profile`, `-Fantasy`, `-NoBrowser`):

```
scripts/run.sh --port 9000                  # another port, if 8765 is taken
scripts/run.sh --seed 7                     # another planet: built once into worlds/preview-seed7.zarr (the panel: Seed, New world)
scripts/run.sh --profile standard           # the large world: 7.2 GB of memory, 45 minutes or more to build
scripts/run.sh --fantasy economy            # the invented economy (people, towns, goods, prices, trade): worlds/first-economy.zarr
scripts/run.sh --fantasy magic              # the invented layer magic (mana), built once into worlds/first-magic.zarr
scripts/run.sh --fantasy magic-warming      # ... in which spent mana also warms the world: worlds/first-magic-warming.zarr
scripts/run.sh --no-browser                 # serve without opening a browser
scripts/run.sh --check                      # install, build, check that it serves, and stop
```

## 3. Close the app

| How you opened it | How to close it |
|---|---|
| World Engine from the Dock, the Desktop or the Start menu (the panel) | press **Stop** in the panel. Closing the panel's window alone asks whether to keep the engine running or to stop it and quit |
| `scripts/run.sh`, or `.\scripts\run.cmd` in PowerShell | press **Ctrl+C** in that terminal |
| `run.cmd` by double-click | press **Ctrl+C** in its window (answer `Y` if cmd asks "Terminate batch job"), or close the window |
| `docker compose up` | press **Ctrl+C**, or run `docker compose down` from another terminal in the folder |

Closing the browser tab does not stop the server; closing the terminal does. Nothing is lost either way: the
world is kept on disk, and the next open serves it again.

## 4. Upgrade

Close the app first. Then, in the `world-engine` folder:

### macOS, Ubuntu

```
git pull
rm -rf worlds/first.zarr
scripts/run.sh
```

### Windows (PowerShell)

```
git pull
Remove-Item -Recurse -Force worlds\first.zarr
.\scripts\run.cmd
```

### Docker

```
git pull
docker compose down -v
docker compose build
docker compose up
```

To another version (a branch), and not only to the newest code of the one you have, put these two lines in the place
of `git pull`, with the name of the version (`git branch -r` lists them after the fetch). The control panel does the
same with its **Version** list ("Choosing a version" above).

```
git fetch origin "+refs/heads/*:refs/remotes/origin/*"
git checkout -B NAME --track origin/NAME
```

`git pull` fetches the new engine. The launcher installs the packages again by itself when `requirements.lock`
has changed. It does not rebuild a world that is already there, so deleting the world (the second line) makes it
build the default world with the new engine; keep the old one instead and the viewer serves it with a warning that
the engine's code has changed since it was built. Worlds you built with `--seed` or `--world` are kept until you
delete them the same way. In Docker, `down -v` deletes the volume that holds the world.

If the upgrade went wrong, delete the environment as well and open the app again: it is made afresh.

```
rm -rf .venv                                # macOS, Ubuntu
Remove-Item -Recurse -Force .venv           # Windows
```

## 5. Delete

Everything the app made lives inside the `world-engine` folder (the environment `.venv`, about 450 MB, and the worlds
in `worlds/`, about 37 MB each), so deleting the folder removes it all, except the shortcuts, the app or the entry,
which live outside it: the panel's **Delete…** removes those too. On a Mac, a World Engine left in the Dock then shows
a question mark: drag it out of the Dock. On Ubuntu the icon leaves the Dock by itself, a few seconds after the entry
is gone [MEASURED beside a real GNOME Shell without a screen: 2 s in one run, 6 s in another]; its name stays in the Dock's list, where it shows
nothing, until you next pin or unpin anything, when GNOME Shell writes the list anew without it [DOCUMENTED:
`ui/appFavorites.js` of gnome-shell 46.0 writes back only the names it found an application for]. If you delete the
folder without the panel's **Delete…**, remove the entry yourself: `rm ~/.local/share/applications/world-engine.desktop`.
Close the app first, then from the folder that holds `world-engine`:

```
rm -rf world-engine                                 # macOS, Ubuntu
Remove-Item -Recurse -Force world-engine            # Windows (PowerShell)
```

With Docker, remove the container, its world volume and the image before deleting the folder:

```
cd world-engine
docker compose down -v --rmi all
docker volume rm worldengine-worlds                 # only if you also ran it with plain "docker run"
cd ..
rm -rf world-engine
```

Python and Git stay installed; remove them only if nothing else of yours uses them:

```
brew uninstall python@3.13                          # macOS
sudo apt remove python3.13 python3.13-venv          # Ubuntu (python3-tk too, if nothing else of yours draws windows with Python)
winget uninstall -e --id Python.Python.3.13         # Windows
```

## 6. When something goes wrong

| What you see | What to do |
|---|---|
| `No Python 3.13 (nor 3.12 or 3.14) was found` | install Python (section 1), open a new terminal, run again; or name one with `--python /path/to/python3.13` |
| `This is an Intel Mac ...` | use Docker (section 1) |
| `refused: cannot listen on 127.0.0.1 port 8765` | the app is already open in another window, or another program holds the port: close that, or use `--port 9000` |
| The browser shows nothing | open http://127.0.0.1:8765/ yourself; the terminal prints the address the server uses |
| `git clone` asks for a password | use a GitHub personal access token, or `gh auth login` first |
| Windows: the window closes at once after a double-click | open PowerShell in the folder and run `.\scripts\run.cmd` to read the message |
| Anything else after an upgrade | delete `.venv` and the world (section 4) and open the app again |
| The panel: `This Python has no tkinter` | macOS with Homebrew: `brew install python-tk@3.13`; or install Python 3.13 from python.org, which includes tkinter. Windows: run the Python installer again, choose Modify, tick "tcl/tk and IDLE". Ubuntu: `sudo apt install python3-tk` |
| Ubuntu: `The Dock is left as it is: ...` | the sentence says why: no `gsettings` or no GNOME Shell (another desktop: look for World Engine in its list of applications), or a list of favourites that could not be read |
| Ubuntu: `The Dock could not be changed: ...` | the command ran outside the desktop's own session (over SSH, for example): run `scripts/panel.command --install-app` again in a terminal of the desktop; or press the Super key, type World Engine, right-click it and choose **Pin to Dash** |
| Ubuntu: `refused: ... world-engine.desktop exists and was not made by this panel` | a file of that name by somebody else stands in `~/.local/share/applications`: move it away, then run the install again |
| Ubuntu: the icon is in the Dock, but nothing opens, or the icon has gone | the `world-engine` folder was moved, or the Python that ran the install was removed: run `scripts/panel.command --install-app` again from the folder |
| The panel shows Running, but Stop is greyed out ("started without a run file") | a server of an older engine, or of another folder: stop it with Ctrl+C where it was started |
| The panel says another program uses the port | close that program, or choose another port in the panel's settings |
| The macOS app says the folder is gone | the `world-engine` folder was moved: open the panel from its new place (`scripts/panel.command`) and press **Install app** again |

A world built on one computer opens on another, but the same seed does not give exactly the same world on different
machines: the numbers differ in many fields (README, "Worlds from another system").
