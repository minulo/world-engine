"""The icon on Ubuntu: `scripts/panel.command --install-app` makes a desktop entry file, world-engine.desktop, in the
user's folder of applications with the panel's own code (panel/control.py, install_linux_entry), and then puts it
among the favourites of GNOME Shell, which the Ubuntu Dock shows (gsettings, org.gnome.shell favorite-apps): once and
not twice, asked first unless --yes.

Here it runs with a stand-in for `gsettings` that writes down how it was called and keeps the list in a file, and with
a PATH that holds nothing else of the system's, so that the list of favourites of the person who runs the tests is
never read or changed. The stand-in answers as the real one was seen to answer [MEASURED on 2026-12-06, gsettings
2.80.0 of libglib2.0-bin 2.80.0-6ubuntu3.10 with the schema of gnome-shell-common 46.0-0ubuntu6~24.04.18, Ubuntu
24.04.5, in a container]: `get` prints ['a.desktop', 'b.desktop'], or `@as []` for an empty list; without the schema
it prints `No such schema “org.gnome.shell”` and returns 1; and `set` outside a desktop session (no session bus)
returns 0 and changes nothing.

Conditions before runs (docs/step3/ACTIONS.md, rule 1): every test of this file was written and committed before the
code it judges existed, except those whose docstring says "found, then kept".
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "panel"))
import control  # noqa: E402

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the desktop entry and the Dock of Ubuntu")

ENTRY = "world-engine.desktop"
FAVOURITES = "['firefox_firefox.desktop', 'org.gnome.Nautilus.desktop']"      # the form `gsettings get` prints
SET = "gsettings set org.gnome.shell favorite-apps "
GET = "gsettings get org.gnome.shell favorite-apps"
TOOLS = ("sh", "dirname", "uname", "cat", "mkdir", "nohup")                   # what scripts/panel.command and the stand-in call


@pytest.fixture
def linux(tmp_path):
    """A copy of what the install uses, in a folder whose name holds a space (so that the settings it writes stay in
    the copy, and the Exec line must quote), a Python that can import tkinter (a stand-in module), a home folder, and
    a stand-in for gsettings. Returns a function that runs `scripts/panel.command --install-app` and gives back
    (exit code, what it printed, the calls the stand-in saw)."""
    repo = tmp_path / "world engine"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "panel.command", repo / "scripts" / "panel.command")
    shutil.copytree(ROOT / "panel", repo / "panel", ignore=shutil.ignore_patterns("__pycache__"))
    tk = tmp_path / "tk"
    (tk / "tkinter").mkdir(parents=True)
    (tk / "tkinter" / "__init__.py").write_text("")
    tools, bin_, home = tmp_path / "tools", tmp_path / "bin", tmp_path / "home"
    for d in (tools, bin_, home):
        d.mkdir()
    for name in TOOLS:                                       # the few commands the launcher needs, and nothing else:
        (tools / name).symlink_to(shutil.which(name))        #  no gsettings of the system is on this PATH
    log, favs = tmp_path / "calls.log", tmp_path / "favourites.txt"
    favs.write_text(FAVOURITES + "\n")
    (bin_ / "gsettings").write_text(f"""#!/bin/sh
echo "gsettings $*" >> '{log}'
if [ -n "${{STUB_NO_SCHEMA:-}}" ]; then echo 'No such schema “org.gnome.shell”' >&2; exit 1; fi
if [ "$2 $3" != "org.gnome.shell favorite-apps" ]; then echo "No such key “$3”" >&2; exit 1; fi
case "$1" in
    get) cat '{favs}' ;;
    set) [ -n "${{STUB_DEAF:-}}" ] || printf '%s\\n' "$4" > '{favs}' ;;
esac
""")
    (bin_ / "gsettings").chmod(0o755)

    def run(*args, answers="", gsettings=True, python=sys.executable, **env):
        e = {"PATH": os.pathsep.join(([str(bin_)] if gsettings else []) + [str(tools)]), "HOME": str(home),
             "PYTHONPATH": str(tk), "LANG": "C.UTF-8", **{k: str(v) for k, v in env.items()}}
        r = subprocess.run(["sh", str(repo / "scripts" / "panel.command"), "--python", str(python), "--install-app", *args],
                           input=answers, capture_output=True, text=True, env=e, timeout=120)
        calls = log.read_text().splitlines() if log.exists() else []
        log.unlink(missing_ok=True)
        return r.returncode, r.stdout + r.stderr, calls

    run.repo, run.home, run.favs, run.tmp = repo, home, favs, tmp_path
    run.entry = home / ".local" / "share" / "applications" / ENTRY
    return run


def keys(entry: Path) -> dict:
    """The keys of the group [Desktop Entry], as they are written (no unescaping)."""
    lines = entry.read_text(encoding="utf-8").splitlines()
    body = [x for x in lines if x.strip() and not x.startswith("#")]
    assert body[0] == "[Desktop Entry]" and not any(x.startswith("[") for x in body[1:]), lines
    return dict(x.split("=", 1) for x in body[1:])


def test_it_makes_the_entry_and_puts_it_in_the_dock_once_and_not_twice(linux):
    code, said, calls = linux(answers="\n")                                   # Return: yes, put it in the Dock
    assert code == 0, said
    assert f"made {linux.entry}" in said and linux.entry.is_file()
    k = keys(linux.entry)
    assert k["Type"] == "Application" and k["Name"] == "World Engine" and k["Terminal"] == "false"
    # the Python that installed it, and the panel of this folder, quoted because the folder's name holds a space
    assert k["Exec"] == f'{sys.executable} "{linux.repo}/panel/world_engine_panel.py"'
    assert k["Icon"] == f"{linux.repo}/panel/assets/world-engine.png" and Path(k["Icon"]).is_file()
    assert k["X-World-Engine-Repo"] == str(linux.repo)                        # the marker: whose entry this is
    assert "Put World Engine in the Dock? [Y/n]" in said and "World Engine is in the Dock." in said
    sets = [c for c in calls if c.startswith(SET)]
    assert sets == [SET + "['firefox_firefox.desktop', 'org.gnome.Nautilus.desktop', 'world-engine.desktop']"]
    assert linux.favs.read_text().strip() == sets[0][len(SET):]              # last in the list, the others as they were
    # the panel's settings remember the entry, so that its Delete removes it too
    assert str(linux.entry) in (linux.repo / ".worldengine" / "panel.json").read_text()
    # a second time: the entry is made afresh, nothing is asked, and the Dock's list is left alone
    code, said, calls = linux(answers="")
    assert code == 0 and "in the Dock already" in said and "[Y/n]" not in said, said
    assert not any(c.startswith(SET) for c in calls) and linux.entry.is_file()


def test_yes_asks_nothing(linux):
    code, said, calls = linux("--yes", answers="")          # no answer is there to give: a question would read "no"
    assert code == 0 and "[Y/n]" not in said and "World Engine is in the Dock." in said, said
    assert len([c for c in calls if c.startswith(SET)]) == 1 and "'world-engine.desktop']" in linux.favs.read_text()


def test_every_no_is_honoured(linux):
    code, said, calls = linux(answers="n\n")                                  # asked, and answered no
    assert code == 0 and linux.entry.is_file() and "[Y/n]" in said and "left as it is" in said, said
    assert not any(c.startswith(SET) for c in calls) and linux.favs.read_text().strip() == FAVOURITES
    code, said, calls = linux(answers="")                                     # asked, and nobody answers: that is a no
    assert code == 0 and "[Y/n]" in said and not any(c.startswith(SET) for c in calls)
    code, said, calls = linux("--no-dock", answers="")                        # not to be asked at all
    assert code == 0 and linux.entry.is_file() and calls == [] and "[Y/n]" not in said
    code, said, calls = linux("--yes", "--no-dock")                           # --no-dock holds against --yes
    assert code == 0 and calls == [] and linux.favs.read_text().strip() == FAVOURITES


def test_without_gsettings_the_dock_step_is_skipped_with_a_plain_sentence(linux):
    code, said, calls = linux("--yes", gsettings=False)                       # another desktop than GNOME
    assert code == 0 and linux.entry.is_file() and f"made {linux.entry}" in said, said
    assert "gsettings" in said and "GNOME" in said and "Dock" in said and "Traceback" not in said
    assert "[Y/n]" not in linux(gsettings=False, answers="")[1]               # and no question about a Dock that is not there


def test_without_gnome_shells_schema_the_dock_step_is_skipped_with_a_plain_sentence(linux):
    code, said, calls = linux(answers="\n", STUB_NO_SCHEMA=1)                 # gsettings is there, GNOME Shell is not
    assert code == 0 and linux.entry.is_file(), said
    assert "org.gnome.shell" in said and "GNOME" in said and "[Y/n]" not in said and "Traceback" not in said
    assert calls == [GET]


def test_a_gsettings_that_takes_the_list_and_changes_nothing_is_not_believed(linux):
    """Outside a desktop session the real `gsettings set` returns 0 and changes nothing [MEASURED, see the top]: the
    install must read the list again, and say that the Dock was not changed."""
    code, said, calls = linux("--yes", STUB_DEAF=1)
    assert code == 0 and linux.entry.is_file(), said
    assert "could not be changed" in said and "World Engine is in the Dock." not in said
    assert calls[0] == GET and calls[1].startswith(SET) and calls[2:] == [GET]


def test_an_empty_list_gets_the_one_entry(linux):
    linux.favs.write_text("@as []\n")                                         # as `gsettings get` prints an empty list
    code, said, calls = linux("--yes")
    assert code == 0 and [c for c in calls if c.startswith(SET)] == [SET + "['world-engine.desktop']"], said


def test_a_list_with_a_name_in_double_quotes_keeps_every_name(linux):
    linux.favs.write_text("""["it's.desktop", 'b c.desktop']\n""")            # as `gsettings get` prints an apostrophe
    code, said, calls = linux("--yes")
    assert code == 0 and "World Engine is in the Dock." in said, said
    assert control.parse_strings(linux.favs.read_text()) == ["it's.desktop", "b c.desktop", ENTRY]


def test_a_list_it_cannot_read_is_left_alone(linux):
    linux.favs.write_text("<not a list of names>\n")
    code, said, calls = linux("--yes")
    assert code == 0 and linux.entry.is_file() and calls == [GET], said
    assert "left as it is" in said and "World Engine is in the Dock." not in said


def test_an_entry_it_did_not_make_is_left_alone(linux):
    linux.entry.parent.mkdir(parents=True)
    linux.entry.write_text("[Desktop Entry]\nType=Application\nName=Somebody else's\nExec=true\n")
    code, said, calls = linux("--yes")
    assert code == 2 and "refused:" in said and "not made by this panel" in said, said
    assert "Somebody else's" in linux.entry.read_text() and calls == []


def test_an_entry_in_another_folder_is_not_put_in_the_dock(linux):
    """The Dock finds an entry by its file name in the folders of applications; one made elsewhere (--dest) it could
    not find, so its name is not written to the list."""
    dest = linux.tmp / "elsewhere"
    code, said, calls = linux("--yes", "--dest", dest)
    assert code == 0 and (dest / ENTRY).is_file() and not linux.entry.exists(), said
    assert calls == [] and "Dock" in said and str(linux.entry.parent) in said


def test_the_folder_of_applications_follows_xdg_data_home(linux):
    data = linux.tmp / "data"
    code, said, calls = linux("--yes", XDG_DATA_HOME=data)
    assert code == 0 and (data / "applications" / ENTRY).is_file() and not linux.entry.exists(), said
    assert len([c for c in calls if c.startswith(SET)]) == 1
    linux.favs.write_text(FAVOURITES + "\n")
    code, said, calls = linux("--yes", XDG_DATA_HOME="not/absolute")          # a relative path there is not valid: ignored
    assert code == 0 and linux.entry.is_file() and len([c for c in calls if c.startswith(SET)]) == 1, said


def test_the_install_of_the_running_guide_ends_with_the_icon_and_asks_nothing(linux):
    """docs/RUNNING.md, section 1: both Ubuntu blocks end with the command that makes the icon, with --yes, and install
    a tkinter for the panel's window."""
    guide = (ROOT / "docs" / "RUNNING.md").read_text(encoding="utf-8")
    blocks = [part.split("```")[1].strip().splitlines() for part in guide.split("\n### Ubuntu ")[1:]]
    assert len(blocks) == 2
    for commands in blocks:
        assert commands[-1] == "scripts/panel.command --install-app --yes"
        assert any(c.startswith("sudo apt install") and "-tk" in c for c in commands), commands
    code, said, calls = linux("--yes", answers="")
    assert code == 0 and f"made {linux.entry}" in said and "[Y/n]" not in said, said
    assert len([c for c in calls if c.startswith(SET)]) == 1 and "World Engine is in the Dock." in said


# ---------------------------------------------------------------------------------------------- the entry's lines
AWKWARD = ["plain", "with space", "dollar$HOME", 'quote"d', "back`tick", "back\\slash", "per%cent 100%f", "it's (1) & <2>; #3",
           "ünï cödé", " leading and trailing "]


def unstring(written: str) -> str:
    """A value of type string, read back: \\\\ is a backslash, \\s a space, \\n, \\t and \\r as in C."""
    value, i, plain = "", 0, {"s": " ", "n": "\n", "t": "\t", "r": "\r", "\\": "\\"}
    while i < len(written):
        if written[i] == "\\":
            value += plain[written[i + 1]]
            i += 2
        else:
            value += written[i]
            i += 1
    return value


def spec_argv(exec_value: str) -> list:
    """The command line of an Exec key, read back by the rules of the Desktop Entry Specification as this test's author
    holds them [UNVERIFIED against the specification's text, which could not be opened from the build environment; the
    test below with `gio launch` reads the same lines with GLib's own code]: first the escapes of a value of type string
    (unstring, above); then %% for a percent sign; then arguments, apart at spaces, or whole in double quotes, inside
    which a backslash goes before a double quote, a backtick, a dollar sign and a backslash."""
    value = unstring(exec_value)
    out, word, i, quoted, any_ = [], "", 0, False, False
    while i < len(value):
        c = value[i]
        if c == "%":
            assert value[i + 1] == "%", f"a field code in {exec_value!r}"
            word, i, any_ = word + "%", i + 2, True
        elif quoted and c == "\\":
            assert value[i + 1] in '"`$\\'
            word, i = word + value[i + 1], i + 2
        elif c == '"':
            quoted, any_, i = not quoted, True, i + 1
        elif c == " " and not quoted:
            if any_:
                out.append(word)
            word, any_, i = "", False, i + 1
        else:
            assert quoted or c not in "\t\n'\\><~|&;$*?#()`", f"a reserved character outside quotes in {exec_value!r}"
            word, any_, i = word + c, True, i + 1
    assert not quoted
    return out + ([word] if any_ else [])


@pytest.mark.parametrize("name", AWKWARD)
def test_the_exec_line_names_the_python_and_the_panel_whatever_the_folders_are_called(tmp_path, name):
    repo, python = tmp_path / name / "world-engine", tmp_path / name / "bin" / "python3"
    (repo / "panel" / "assets").mkdir(parents=True)
    entry = control.install_linux_entry(repo, tmp_path / "apps", python=python)
    k = keys(entry)
    assert spec_argv(k["Exec"]) == [str(python), str(repo / "panel" / "world_engine_panel.py")]
    assert control.entry_repo(entry) == str(repo.resolve())                  # the marker, read back as it was written
    assert unstring(k["Icon"]) == str(repo / "panel" / "assets" / "world-engine.png")
    assert unstring(k["Path"]) == str(repo)                                  # the folder the panel starts in


GLIB_AND_PERCENT = ("[MEASURED on 2026-12-06, GLib 2.80.0 of Ubuntu 24.04] gio launch: \"Unable to load application "
                    "information\" for an entry whose program stands in a folder with a percent sign in its name. "
                    "The entry writes the sign as %%, as the rule for Exec asks; GLib looks for the program named by "
                    "the first word of Exec before it turns %% into % (gio/gdesktopappinfo.c, "
                    "g_desktop_app_info_load_from_keyfile), finds none of that name, and drops the entry. The "
                    "condition was fixed before the run and stays as written.")


def glib_starts(tmp_path, repo, python):
    """Make the entry for `repo` and a stand-in for Python at `python` that writes down the folder it started in and
    the arguments it was given; start the entry with `gio launch`; give back what the stand-in saw."""
    seen = tmp_path / "seen.txt"
    (repo / "panel" / "assets").mkdir(parents=True)
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_text(f"#!/bin/sh\n{{ pwd; for a in \"$@\"; do printf '%s\\n' \"$a\"; done; }} > '{seen}.part'\nmv '{seen}.part' '{seen}'\n")
    python.chmod(0o755)
    entry = control.install_linux_entry(repo, tmp_path / "apps", python=python)
    r = subprocess.run(["gio", "launch", str(entry)], capture_output=True, text=True, timeout=60,
                       env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "LANG": "C.UTF-8"})
    assert r.returncode == 0, r.stderr
    for _ in range(100):
        if seen.exists():
            break
        time.sleep(0.1)
    return seen.read_text().splitlines()


@pytest.mark.skipif(not shutil.which("gio"), reason="gio (GLib's own reader of desktop entries) is not installed")
@pytest.mark.parametrize("name", [pytest.param(n, marks=pytest.mark.xfail(strict=True, raises=AssertionError, reason=GLIB_AND_PERCENT))
                                  if "%" in n else n for n in AWKWARD])
def test_glib_starts_the_panel_from_the_entry_whatever_the_folders_are_called(tmp_path, name):
    """`gio launch` starts a desktop entry with GLib's code, which GNOME Shell starts applications with [INFERRED: both
    use GDesktopAppInfo]. A stand-in for Python writes down the arguments it was given and the folder it started in.
    The Python and the engine's folder both stand in a folder of the awkward name."""
    repo, python = tmp_path / name / "world-engine", tmp_path / name / "bin" / "python3"
    assert glib_starts(tmp_path, repo, python) == [str(repo), str(repo / "panel" / "world_engine_panel.py")]


@pytest.mark.skipif(not shutil.which("gio"), reason="gio (GLib's own reader of desktop entries) is not installed")
def test_glib_starts_the_panel_of_a_folder_with_a_percent_sign_when_python_stands_elsewhere(tmp_path):
    """Beside the expected failure above: the percent sign in the engine's folder alone is carried through, since that
    folder is an argument and not the program. [Found, then kept: written on 2026-12-06 after the failure was seen.]"""
    repo, python = tmp_path / "per%cent 100%f" / "world-engine", tmp_path / "bin" / "python3"
    assert glib_starts(tmp_path, repo, python) == [str(repo), str(repo / "panel" / "world_engine_panel.py")]


@pytest.mark.skipif(not shutil.which("desktop-file-validate"), reason="desktop-file-validate (desktop-file-utils) is not installed")
@pytest.mark.parametrize("name", AWKWARD)
def test_freedesktops_validator_finds_nothing_wrong_with_the_entry(tmp_path, name):
    repo = tmp_path / name / "world-engine"
    shutil.copytree(ROOT / "panel" / "assets", repo / "panel" / "assets")
    entry = control.install_linux_entry(repo, tmp_path / "apps", python=tmp_path / name / "python3")
    r = subprocess.run(["desktop-file-validate", str(entry)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and (r.stdout + r.stderr).strip() == "", r.stdout + r.stderr


# ---------------------------------------------------------------------------------------------- the real gsettings
def real_gsettings_with_the_schema():
    exe = shutil.which("gsettings")
    if not exe:
        return None
    r = subprocess.run([exe, "list-keys", "org.gnome.shell"], capture_output=True, text=True)
    return exe if r.returncode == 0 and "favorite-apps" in r.stdout.split() else None


@pytest.mark.skipif(not real_gsettings_with_the_schema(), reason="gsettings with the schema of GNOME Shell is not installed")
def test_with_the_real_gsettings_the_list_gets_the_entry_once(linux):
    """The real gsettings, with the schema of GNOME Shell where it is installed, writing to a file of the test's own
    (GLib's keyfile backend, in the test's home folder), so that nobody's settings are touched and no desktop session
    is needed. It shows that the words the install hands to `gsettings set` are taken, and read back, by the real one.
    It does not show a Dock."""
    real = linux.tmp / "real"
    real.mkdir()
    (real / "gsettings").symlink_to(real_gsettings_with_the_schema())
    env = {"PATH": f"{real}{os.pathsep}{linux.tmp / 'tools'}", "HOME": str(linux.home), "LANG": "C.UTF-8",
           "XDG_CONFIG_HOME": str(linux.home / ".config"), "GSETTINGS_BACKEND": "keyfile"}
    for k in ("GSETTINGS_SCHEMA_DIR", "XDG_DATA_DIRS"):
        if k in os.environ:
            env[k] = os.environ[k]

    def favourites():
        out = subprocess.run(["gsettings", "get", "org.gnome.shell", "favorite-apps"], capture_output=True, text=True, env=env)
        return control.parse_strings(out.stdout)

    before = favourites()
    assert isinstance(before, list) and ENTRY not in before
    code, said, _ = linux("--yes", gsettings=False, **{k: v for k, v in env.items() if k != "HOME"})
    assert code == 0 and "World Engine is in the Dock." in said, said
    assert favourites() == before + [ENTRY]
    code, said, _ = linux("--yes", gsettings=False, **{k: v for k, v in env.items() if k != "HOME"})
    assert code == 0 and "in the Dock already" in said and favourites() == before + [ENTRY], said
