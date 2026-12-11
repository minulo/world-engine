"""The Mac installer, "Install World Engine.command": a file to double-click in the Finder that finds a Python with
tkinter, makes the app World Engine with the panel's own code, puts it in the Dock once and opens it.

It is a shell script for macOS; here it runs with stand-ins for the commands of macOS that it calls (uname, sysctl,
defaults, killall, open, xcode-select, brew), which write down how they were called. The workflow runs it on a real
Mac (.github/workflows/local-run.yml)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = "Install World Engine.command"
pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("sh"), reason="a shell script for macOS")


@pytest.fixture
def mac(tmp_path):
    """A copy of what the installer uses (so that the panel's settings it writes stay in the copy), a Python that can
    import tkinter (a stand-in module), and stand-ins for the commands of macOS. Returns a function that runs the
    installer and gives back (exit code, what it printed, the calls the stand-ins saw)."""
    repo = tmp_path / "world-engine"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / INSTALLER, repo / INSTALLER)
    shutil.copy2(ROOT / "scripts" / "panel.command", repo / "scripts" / "panel.command")
    shutil.copytree(ROOT / "panel", repo / "panel", ignore=shutil.ignore_patterns("__pycache__"))
    tk = tmp_path / "tk"
    (tk / "tkinter").mkdir(parents=True)
    (tk / "tkinter" / "__init__.py").write_text("")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log, dock = tmp_path / "calls.log", tmp_path / "dock.txt"
    def stub(name, body):                       # a command that writes down how it was called, then does body
        (bin_ / name).write_text(f"#!/bin/sh\necho \"{name} $*\" >> '{log}'\n{body}\n")
        (bin_ / name).chmod(0o755)

    stub("uname", 'echo "${STUB_SYSTEM:-Darwin}"')
    stub("sysctl", 'echo "${STUB_ARM64:-1}"')
    stub("defaults", f"""case "$1" in read) cat '{dock}' 2>/dev/null ;; write) echo "$5" >> '{dock}' ;; esac""")
    stub("killall", "true")
    stub("open", "true")
    stub("xcode-select", 'exit "${STUB_NO_TOOLS:-0}"')
    nopython = bin_ / "python-without-tk"
    nopython.write_text("#!/bin/sh\nexit 1\n")
    nopython.chmod(0o755)

    def run(*args, answers="", brew=False, python=sys.executable, **env):
        if brew:
            stub("brew", "true")
        # without the folders that hold the Homebrew of the system the tests run on (the Mac runners have one), so
        # that "no Homebrew" is no Homebrew and no test installs anything
        path = [str(bin_)] + [d for d in os.environ["PATH"].split(os.pathsep) if d and not (Path(d) / "brew").exists()]
        e = {**os.environ, "PATH": os.pathsep.join(path), "HOME": str(tmp_path / "home"),
             "PYTHONPATH": str(tk), **{k: str(v) for k, v in env.items()}}
        r = subprocess.run(["sh", str(repo / INSTALLER), "--python", str(python), *args], input=answers, capture_output=True,
                           text=True, env=e, timeout=120)
        calls = log.read_text().splitlines() if log.exists() else []
        log.unlink(missing_ok=True)
        return r.returncode, r.stdout + r.stderr, calls

    run.repo, run.apps, run.nopython, run.home = repo, tmp_path / "Applications", nopython, tmp_path / "home"
    return run


def test_it_makes_the_app_puts_it_in_the_dock_once_and_opens_it(mac):
    code, said, calls = mac("--dest", mac.apps, answers="\n")                     # Return: yes, put it in the Dock
    app = mac.apps / "World Engine.app"
    assert code == 0, said
    assert (app / "Contents" / "Info.plist").exists() and (app / "Contents" / "Resources" / "world-engine.icns").exists()
    assert os.access(app / "Contents" / "MacOS" / "world-engine", os.X_OK)
    writes = [c for c in calls if c.startswith("defaults write com.apple.dock persistent-apps -array-add")]
    url = "file://" + str(app).replace(" ", "%20") + "/"                         # as the Dock writes its own entries
    assert len(writes) == 1 and f"<string>{url}</string>" in writes[0] and "<integer>15</integer>" in writes[0]
    assert "killall Dock" in calls and "World Engine is in the Dock." in said
    assert f"open {app}" in calls and "Done." in said and "is not a Git clone" in said      # (the copy is no clone)
    # the panel's settings remember the app, so that its Delete removes it too
    assert str(app) in (mac.repo / ".worldengine" / "panel.json").read_text()
    # a second time: the app is made afresh, and the Dock is left alone
    code, said, calls = mac("--dest", mac.apps, answers="\n")
    assert code == 0 and "in the Dock already" in said and not any(c.startswith("defaults write") for c in calls)


def test_the_install_of_the_running_guide_makes_the_dock_icon_and_asks_nothing(mac):
    """docs/RUNNING.md, section 1, ends its macOS commands with the installer and --yes, and says that this makes the
    app in ~/Applications, puts it in the Dock and opens it. [Found, then kept: written on 2026-12-06 with the
    installer's behaviour in view. With stand-ins for the commands of macOS, as everything in this file.]"""
    guide = (ROOT / "docs" / "RUNNING.md").read_text(encoding="utf-8")
    commands = guide.split("### macOS (Apple silicon)")[1].split("```")[1].strip().splitlines()
    assert commands[-1] == f'"./{INSTALLER}" --yes' and commands[0].startswith("brew install ") and "python-tk@3.13" in commands[0]
    # Off a Mac the panel makes the app only in a folder that is named, so the folder a Mac takes by itself is named here.
    app = mac.home / "Applications" / "World Engine.app"
    code, said, calls = mac("--yes", "--dest", app.parent, answers="")   # no answer is there to give: a question would read "no"
    assert code == 0 and f"Made {app}" in said and "[Y/n]" not in said and "Press Return" not in said, said
    assert os.access(app / "Contents" / "MacOS" / "world-engine", os.X_OK)
    writes = [c for c in calls if c.startswith("defaults write com.apple.dock persistent-apps -array-add")]
    assert len(writes) == 1 and "World%20Engine.app/</string>" in writes[0] and "killall Dock" in calls
    assert "World Engine is in the Dock." in said and f"open {app}" in calls


def test_it_asks_and_takes_no_for_an_answer(mac):
    code, said, calls = mac("--dest", mac.apps, "--no-open", answers="n\n")       # no Dock
    assert code == 0 and (mac.apps / "World Engine.app").exists()
    assert not any(c.startswith("defaults write") or c.startswith("open") for c in calls)
    code, said, calls = mac("--dest", mac.apps, "--yes", "--no-dock", "--no-open")
    assert code == 0 and not any(c.startswith(("defaults", "killall", "open")) for c in calls)


def test_on_an_intel_mac_it_says_so_and_stops_when_told_to(mac):
    code, said, calls = mac("--dest", mac.apps, answers="n\n", STUB_ARM64=0)
    assert code == 1 and "Intel processor" in said and "Docker" in said and not (mac.apps / "World Engine.app").exists()


def test_without_a_python_with_tkinter_it_points_to_one(mac):
    code, said, calls = mac("--dest", mac.apps, "--yes", python=mac.nopython)
    assert code == 1 and "python.org" in said and "open https://www.python.org/downloads/macos/" in calls
    assert not (mac.apps / "World Engine.app").exists()
    code, said, calls = mac("--dest", mac.apps, "--yes", python=mac.nopython, brew=True)   # Homebrew: it offers to install
    assert "brew install python@3.13 python-tk@3.13" in calls and code == 1 and "Still no Python with tkinter" in said


def test_it_offers_apples_tools_where_git_is_missing(mac):
    (mac.repo / ".git").mkdir()
    code, said, calls = mac("--dest", mac.apps, "--yes", "--no-dock", "--no-open", STUB_NO_TOOLS=2)
    assert code == 0 and "Git is not installed" in said and "xcode-select --install" in calls


def test_elsewhere_than_on_a_mac_it_says_what_to_run_instead(mac):
    code, said, calls = mac(STUB_SYSTEM="Linux")
    assert code == 2 and "for macOS" in said and "panel.cmd" in said and "scripts/panel.command --install-app" in said


def test_the_panel_launcher_names_its_python_for_the_installer(mac):
    r = subprocess.run(["sh", str(mac.repo / "scripts" / "panel.command"), "--python", sys.executable, "--print-python"],
                       capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(mac.repo.parent / "tk")}, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == sys.executable
