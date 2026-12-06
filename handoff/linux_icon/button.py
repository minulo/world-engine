"""The panel's button "Install icon", pressed on a virtual screen: does it make the entry, ask about the Dock, and say
what happened?

    xvfb-run -a python3.12 handoff/linux_icon/button.py            (a Python with tkinter; Ubuntu's python3-tk)

It copies panel/ into a folder of its own, gives the panel a home folder of its own and a PATH that holds only a
stand-in for gsettings (which keeps the list in a file and writes down its calls), so that nobody's settings are
touched. The window's own dialogs are replaced by functions that write down what they were asked and answer: first
"no" to the Dock's question, then "yes", then the button a third time (the entry is in the list already). No test of
the suite holds this: the suite's Python on the build machine has no tkinter.
"""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
work = Path(tempfile.mkdtemp())
repo, home, bin_ = work / "world engine", work / "home", work / "bin"
shutil.copytree(ROOT / "panel", repo / "panel", ignore=shutil.ignore_patterns("__pycache__"))
home.mkdir()
bin_.mkdir()
favs, log = work / "favourites.txt", work / "calls.log"
favs.write_text("['firefox_firefox.desktop', 'org.gnome.Nautilus.desktop']\n")
(bin_ / "gsettings").write_text(f"""#!/bin/sh
echo "gsettings $*" >> '{log}'
case "$1" in get) /bin/cat '{favs}' ;; set) printf '%s\\n' "$4" > '{favs}' ;; esac
""")
(bin_ / "gsettings").chmod(0o755)
os.environ.update(HOME=str(home), PATH=str(bin_))
os.environ.pop("XDG_DATA_HOME", None)
os.environ["WORLDENGINE_RUN_DIR"] = str(work / "run")

sys.path.insert(0, str(repo / "panel"))
import tkinter as tk                      # noqa: E402
from tkinter import messagebox            # noqa: E402
import control                            # noqa: E402
import world_engine_panel as wep          # noqa: E402

said, answers = [], []
messagebox.askyesno = lambda title, text, **kw: (said.append(("asked", title, text)), answers.pop(0))[1]
messagebox.showinfo = lambda title, text, **kw: said.append(("shown", title, text))
messagebox.showerror = lambda title, text, **kw: said.append(("error", title, text))

root = tk.Tk(className="WorldEngine")
panel = wep.Panel(root, control.Controller(repo), poll=False)
root.update()
button = panel.buttons["install"]
print(f"Python {sys.version.split()[0]}, Tk {root.tk.call('info', 'patchlevel')}")
print(f"the button reads {button.cget('text')!r}; disabled: {button.instate(['disabled'])}")


def press(answer=None):
    said.clear()
    if answer is not None:
        answers.append(answer)
    button.invoke()
    end = time.time() + 30
    while not any(kind in ("shown", "error") for kind, *_ in said) and time.time() < end:
        root.update()
        try:                                         # the window's own loop is not running: hand it what the worker queued
            item = panel.queue.get_nowait()
            if item[0] == "done":
                panel._finish(*item[1:])
        except Exception:
            time.sleep(0.05)
    for kind, title, text in said:
        print(f"  {kind} [{title}]: " + text.replace(str(work), "WORK").replace("\n", " / "))
    print("  the list: " + favs.read_text().strip())
    print("  calls: " + "; ".join(log.read_text().splitlines()) if log.exists() else "  calls: none")
    log.unlink(missing_ok=True)


print("pressed; the Dock's question answered no:")
press(False)
print("pressed again; answered yes:")
press(True)
print("pressed a third time (nothing to ask):")
press()
entry = home / ".local" / "share" / "applications" / "world-engine.desktop"
print(f"the entry exists: {entry.is_file()}; it is the panel's own for this folder: {control.entry_repo(entry) == str(repo.resolve())}")
root.destroy()
shutil.rmtree(work, ignore_errors=True)
