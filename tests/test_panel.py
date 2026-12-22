"""The control panel (panel/): whether the engine runs, the run file `serve` writes for it, stopping a server the panel
did not start, upgrading, deleting, its settings, its shortcuts and its icons. Nothing here needs tkinter, except the
panel's own self-test at the end, which is skipped where there is none (or no screen). The workflow
.github/workflows/local-run.yml runs this file on Windows and macOS too."""
import http.server
import importlib.util
import json
import os
import plistlib
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib
from pathlib import Path

import pytest
import yaml

from conftest import DATA, ROOT
from worldengine import cli, server, store
from worldengine.engine import Engine

PANEL = ROOT / "panel"
sys.path.insert(0, str(PANEL))
import control  # noqa: E402
import icons  # noqa: E402
import make_icons  # noqa: E402

ENV = {**os.environ, "PYTHONPATH": str(ROOT / "src")}


@pytest.fixture(scope="module")
def geometry_store(tmp_path_factory):
    models = yaml.safe_load((DATA / "models.yaml").read_text(encoding="utf-8"))
    models["slots"] = {"PlanetGeometry": models["slots"]["PlanetGeometry"]}
    e = Engine(DATA, profile="preview", overrides={"models": models, "interventions": []})
    return store.save(e.build(), e, tmp_path_factory.mktemp("worlds") / "geometry.zarr")


@pytest.fixture
def run_dir(tmp_path, monkeypatch):
    folder = tmp_path / "run"
    monkeypatch.setenv("WORLDENGINE_RUN_DIR", str(folder))
    return folder


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve_process(store_path, port, run_folder):
    """`serve` in a process of its own, as a terminal runs it; collected by a thread so that its pid is freed when it
    ends (a zombie still counts as alive on POSIX)."""
    log = open(run_folder.parent / f"serve-{port}.log", "w+", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-m", "worldengine", "serve", str(store_path), "--port", str(port)],
                         env={**ENV, "WORLDENGINE_RUN_DIR": str(run_folder)}, stdout=log, stderr=subprocess.STDOUT)
    threading.Thread(target=p.wait, daemon=True).start()
    assert control.wait_until(lambda: control.read_run_file(port) is not None or p.poll() is not None, 120), "no run file"
    return p, log


def output(log):
    log.flush()
    log.seek(0)
    return log.read()


# ---------------------------------------------------------------------------------------------- what runs where
def test_the_panel_needs_nothing_but_the_standard_library():
    """The panel runs on the system's Python, before .venv exists: its modules import nothing of the engine's packages,
    and control.py and icons.py not even tkinter."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import control, icons, make_icons; "
            "bad = {'numpy', 'scipy', 'yaml', 'zarr', 'numba', 'worldengine', 'tkinter'} & set(sys.modules); "
            "assert not bad, bad")
    subprocess.run([sys.executable, "-I", "-c", code, str(PANEL)], check=True)


def test_the_probe_tells_the_engine_from_another_program_and_from_nothing(geometry_store):
    srv = server.make_server(geometry_store, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    class Impostor(http.server.BaseHTTPRequestHandler):
        def do_GET(self):                                   # the engine's answer, from a program that is not the engine
            body = json.dumps({"meta": {"cells": 1}, "fields": {}, "seed": 1}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    other = http.server.HTTPServer(("127.0.0.1", 0), Impostor)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        answer = control.probe(srv.server_address[1])
        assert answer.kind == "engine" and answer.world["meta"]["cells"] == 10242
        assert control.probe(other.server_address[1]).kind == "other"
        assert control.probe(free_port()).kind == "nothing"
    finally:
        for s in (srv, other):
            s.shutdown()
            s.server_close()


# ---------------------------------------------------------------------------------------------- the run file
def test_serve_writes_its_run_file_and_the_panel_stops_it_by_asking(geometry_store, run_dir):
    """`serve` says in .worldengine/server-<port>.json which process serves; the panel, which did not start it, stops it
    with POST /api/stop and the file's token; the server says so and removes the file. On every system."""
    port = free_port()
    p, log = serve_process(geometry_store, port, run_dir)
    info = control.read_run_file(port)
    # the run file names the process that serves. On Windows the Python of a venv is a small program that starts the
    # real interpreter as its child, so that process is not the one Popen started (seen on windows-latest)
    assert info["pid"] == p.pid or (control.ON_WINDOWS and control.pid_alive(info["pid"]))
    assert info["port"] == port and info["world"] == str(Path(geometry_store).resolve())
    assert info["url"] == f"http://127.0.0.1:{port}/" and len(info["stop_token"]) == 32 and info["engine_version"]
    c = control.Controller()
    c.settings["port"] = port
    st = c.status()
    assert st.state == control.RUNNING and st.pid == info["pid"] and st.can_stop and not st.owned
    assert "asked to stop" in c.stop()
    assert control.wait_until(lambda: p.poll() is not None, 30) and p.returncode == 0
    assert "stopped (asked by the control panel)" in output(log)
    assert not (run_dir / f"server-{port}.json").exists() and c.status().state == control.STOPPED


def test_the_stop_request_needs_the_token(geometry_store):
    srv = server.make_server(geometry_store, port=0, stop_token="right")
    plain = server.make_server(geometry_store, port=0)
    loops = [threading.Thread(target=s.serve_forever, daemon=True) for s in (srv, plain)]
    for t in loops:
        t.start()
    try:
        assert not control.ask_to_stop(srv.server_address[1], "wrong")
        assert not control.ask_to_stop(plain.server_address[1], "right")       # no token: no such request
        assert control.probe(srv.server_address[1]).kind == "engine"
        assert control.ask_to_stop(srv.server_address[1], "right")
        loops[0].join(10)
        assert not loops[0].is_alive() and loops[1].is_alive()                 # serve_forever returned: `serve` ends
    finally:
        plain.shutdown()
        for s in (srv, plain):
            s.server_close()


def test_the_run_file_is_gone_after_check(geometry_store, run_dir):
    assert cli.main(["serve", str(geometry_store), "--port", "0", "--check"]) == 0
    assert run_dir.is_dir() and not list(run_dir.glob("server-*.json"))


def test_no_run_file_where_the_folder_cannot_be_written(geometry_store, tmp_path, monkeypatch):
    """In the container /app belongs to root: the server serves all the same."""
    blocker = tmp_path / "a file"
    blocker.write_text("x")
    monkeypatch.setenv("WORLDENGINE_RUN_DIR", str(blocker / "run"))
    assert cli.main(["serve", str(geometry_store), "--port", "0", "--check"]) == 0


@pytest.mark.skipif(sys.platform == "win32", reason="Windows stops a process without a signal")
def test_the_run_file_is_removed_on_sigterm(geometry_store, run_dir):
    port = free_port()
    p, log = serve_process(geometry_store, port, run_dir)
    assert (run_dir / f"server-{port}.json").exists()
    p.terminate()
    assert control.wait_until(lambda: p.poll() is not None, 30)
    assert "stopped" in output(log) and not (run_dir / f"server-{port}.json").exists()


def test_a_stale_run_file_is_ignored_and_removed(run_dir, tmp_path):
    """Left by a server that was killed: its process has ended, or nothing listens on its port."""
    run_dir.mkdir()
    ended = subprocess.Popen([sys.executable, "-c", "pass"])
    ended.wait()
    port, port2 = free_port(), free_port()
    for p, pid in ((port, ended.pid), (port2, os.getpid())):     # the second: a live process, but nothing on the port
        (run_dir / f"server-{p}.json").write_text(json.dumps({"pid": pid, "port": p, "stop_token": "x"}))
    c = control.Controller(tmp_path)
    for p in (port, port2):
        c.settings["port"] = p
        st = c.status()
        assert st.state == control.STOPPED and not st.can_stop
        assert not (run_dir / f"server-{p}.json").exists()


def test_a_server_without_a_token_is_stopped_by_its_pid(geometry_store, run_dir):
    """A server whose run file holds no token (or does not answer the request) is ended through its pid: SIGTERM on
    macOS and Linux (it then stops cleanly), taskkill on Windows."""
    port = free_port()
    p, log = serve_process(geometry_store, port, run_dir)
    path = run_dir / f"server-{port}.json"
    info = json.loads(path.read_text())
    info.pop("stop_token")
    path.write_text(json.dumps(info))
    c = control.Controller()
    c.settings["port"] = port
    said = c.stop()
    assert f"process {info['pid']}" in said and "asked" not in said           # (on Windows not p.pid: see above)
    assert control.wait_until(lambda: p.poll() is not None, 30)
    assert c.status().state == control.STOPPED
    if sys.platform != "win32":
        assert "SIGTERM" in said and "stopped" in output(log) and not path.exists()


# ---------------------------------------------------------------------------------------------- start and stop
def test_start_running_stop_with_the_panels_own_child(geometry_store, run_dir, tmp_path, monkeypatch):
    """The panel's Start runs the launcher detached, its output to .worldengine/launcher.log; Running when the server
    answers; Stop ends it and the light goes back to Stopped. (The launcher stands in by `serve` itself.)"""
    port = free_port()
    c = control.Controller(tmp_path, launcher=lambda port, world: [sys.executable, "-m", "worldengine", "serve",
                                                                   str(geometry_store), "--port", str(port)])
    c.settings["port"] = port
    monkeypatch.setenv("PYTHONPATH", ENV["PYTHONPATH"])
    try:
        c.start()
        assert c.status().state in (control.STARTING, control.RUNNING)
        assert c.wait_running(120), c.log_text()
        st = c.status()
        assert st.state == control.RUNNING and st.owned and st.can_stop and st.world == str(Path(geometry_store).resolve())
        assert control.button_states(st)["stop"] and control.button_states(st)["browser"] and not control.button_states(st)["start"]
        assert "viewer at" in c.take_output()
        c.stop()
        st = c.status()
        assert st.state == control.STOPPED and not c.child_running() and control.button_states(st)["start"]
    finally:
        if c.child_running():
            c.stop()


STEP = "import sys, time; print(sys.argv[1], flush=True); time.sleep(120)"


@pytest.mark.parametrize("line, state", [("== Making the environment .venv with python3.13", control.INSTALLING),
                                         ("== Installing the pinned packages of requirements.lock", control.INSTALLING),
                                         ("== Building the preview world into worlds/first.zarr", control.BUILDING),
                                         ("== Serving worlds/first.zarr", control.STARTING)])
def test_the_launchers_steps_set_the_state_and_stop_ends_the_whole_launcher(run_dir, tmp_path, line, state):
    c = control.Controller(tmp_path, launcher=lambda port, world: [sys.executable, "-c", STEP, line])
    c.settings["port"] = free_port()
    c.start()
    assert control.wait_until(lambda: c.status().state == state, 30), (c.status(), c.log_text())
    assert c.building() == (state == control.BUILDING)
    assert control.button_states(c.status())["stop"]
    said = c.stop()
    assert "ended" in said and not c.child_running() and c.status().state == control.STOPPED


def test_a_launcher_that_fails_shows_its_reason(run_dir, tmp_path):
    fail = "import sys; print('== Serving worlds/first.zarr'); print('refused: cannot listen on 127.0.0.1 port 1'); sys.exit(2)"
    c = control.Controller(tmp_path, launcher=lambda port, world: [sys.executable, "-c", fail])
    c.settings["port"] = free_port()
    c.start()
    assert control.wait_until(lambda: c.status().state == control.ERROR, 30)
    st = c.status()
    assert st.detail.startswith("refused: cannot listen") and "exit code 2" in st.detail
    assert control.button_states(st)["start"] and not control.button_states(st)["stop"]


def test_the_build_warning_says_what_is_left():
    """store.save writes a world to <name>.partial and gives it its name only when whole; save removes a .partial left
    by an earlier build first."""
    text = control.Controller().build_stop_warning()
    assert "first.zarr.partial" in text and "removes" in text
    src = (ROOT / "src" / "worldengine" / "store.py").read_text(encoding="utf-8")
    assert 'partial = path.with_name(path.name + ".partial")' in src and "shutil.rmtree(partial)" in src


def test_the_launcher_command_on_each_system(tmp_path):
    posix = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=False)
    assert posix[:2] == ["/bin/sh", str(tmp_path / "scripts" / "run.sh")] and "--no-browser" in posix
    assert posix[posix.index("--port") + 1] == "8765" and posix[posix.index("--world") + 1] == str(tmp_path / "w.zarr")
    win = control.launcher_command(9000, tmp_path / "w.zarr", tmp_path, windows=True)
    assert win[1:5] == ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File"] and win[5].endswith("run.ps1")
    assert "-NoBrowser" in win and win[win.index("-Port") + 1] == "9000"
    for option in ("-NoBrowser", "-Port", "-World"):                 # the launcher has each option the panel passes
        assert option.lstrip("-") in (ROOT / "scripts" / "run.ps1").read_text(encoding="utf-8")
    for option in ("--no-browser", "--port", "--world"):
        assert option in (ROOT / "scripts" / "run.sh").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------------------------- the buttons
def test_each_button_is_enabled_only_when_it_makes_sense():
    S, B = control.Status, control.button_states
    stopped, running = B(S(control.STOPPED)), B(S(control.RUNNING, can_stop=True))
    assert stopped["start"] and not stopped["stop"] and not stopped["browser"] and stopped["upgrade"] and stopped["settings"]
    assert not running["start"] and running["stop"] and running["browser"] and running["upgrade"] and not running["settings"]
    foreign = B(S(control.RUNNING, can_stop=False))                  # a server without a run file: cannot be stopped here
    assert foreign["browser"] and not foreign["stop"] and not foreign["upgrade"] and not foreign["delete"]
    for state in (control.INSTALLING, control.BUILDING, control.STARTING):
        b = B(S(state, can_stop=True))
        assert b["stop"] and not b["start"] and not b["upgrade"] and not b["delete"] and not b["browser"]
    for state in (control.STOPPING, control.WORKING):
        b = B(S(state, can_stop=True))
        assert not any(b[n] for n in ("start", "stop", "upgrade", "rebuild", "reset", "delete", "settings"))
    busy = B(S(control.STOPPED), action="Upgrade")
    assert not busy["start"] and not busy["delete"] and busy["folder"] and busy["copy"]


# ---------------------------------------------------------------------------------------------- upgrade
def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def clone(tmp_path, monkeypatch, run_dir):
    """A repository to upgrade: a clone of a bare origin, with a world built in it, and a second clone that publishes."""
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@example.invalid"), ("GIT_COMMITTER_NAME", "t"),
                 ("GIT_COMMITTER_EMAIL", "t@example.invalid"), ("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_NOSYSTEM", "1")):
        monkeypatch.setenv(k, v)
    origin, mine, theirs = tmp_path / "origin.git", tmp_path / "mine", tmp_path / "theirs"
    git("-c", "init.defaultBranch=main", "init", "--bare", str(origin))
    git("clone", str(origin), str(theirs))
    (theirs / "engine.txt").write_text("1\n")
    git("add", ".", cwd=theirs)
    git("commit", "-m", "one", cwd=theirs)
    git("push", "origin", "HEAD:main", cwd=theirs)
    git("clone", "--branch", "main", str(origin), str(mine))
    for w in ("first.zarr", "other.zarr"):
        (mine / "worlds" / w).mkdir(parents=True)
        (mine / "worlds" / w / "zarr.json").write_text("{}")
    (mine / ".gitignore").write_text("worlds/\n")
    return mine, theirs


def publish(theirs, text):
    (theirs / "engine.txt").write_text(text)
    git("commit", "-am", text, cwd=theirs)
    git("push", "origin", "HEAD:main", cwd=theirs)


def test_upgrade_pulls_and_deletes_the_default_world(clone):
    mine, theirs = clone
    c = control.Controller(mine)
    c.settings["port"] = free_port()
    same = c.upgrade()
    assert not same.changed and "Already up to date" in same.message and (mine / "worlds" / "first.zarr").exists()
    publish(theirs, "2\n")
    said = []
    result = c.upgrade(log=said.append)
    assert result.changed and (mine / "engine.txt").read_text() == "2\n"
    assert not (mine / "worlds" / "first.zarr").exists() and (mine / "worlds" / "other.zarr").exists()
    assert "first.zarr was deleted" in result.message and any("git pull --ff-only" in s for s in said)


def test_upgrade_deletes_the_default_world_with_magic_too(clone):
    mine, theirs = clone
    (mine / "worlds" / "first-magic.zarr").mkdir()
    publish(theirs, "2\n")
    result = controller(mine).upgrade()
    assert not (mine / "worlds" / "first-magic.zarr").exists() and not (mine / "worlds" / "first.zarr").exists()
    assert (mine / "worlds" / "other.zarr").exists() and "first-magic.zarr was deleted" in result.message


def test_upgrade_refuses_what_is_not_a_fast_forward_and_changes_nothing(clone):
    mine, theirs = clone
    (mine / "mine.txt").write_text("my own\n")
    git("add", "mine.txt", cwd=mine)
    git("commit", "-m", "my own", cwd=mine)
    publish(theirs, "3\n")
    head = git("rev-parse", "HEAD", cwd=mine)
    c = control.Controller(mine)
    c.settings["port"] = free_port()
    with pytest.raises(control.ControlError) as e:
        c.upgrade()
    assert "git pull --ff-only failed" in str(e.value) and "Nothing was changed" in str(e.value)
    assert git("rev-parse", "HEAD", cwd=mine) == head and (mine / "worlds" / "first.zarr").exists()


def test_upgrade_without_git_or_outside_a_clone_says_so(clone, tmp_path, monkeypatch):
    mine, _ = clone
    monkeypatch.setattr(control.shutil, "which", lambda name: None)
    with pytest.raises(control.ControlError, match="Git was not found"):
        control.Controller(mine).upgrade()
    with pytest.raises(control.ControlError, match="not a Git clone"):
        control.Controller(tmp_path / "no-clone").upgrade()
    assert (mine / "worlds" / "first.zarr").exists()


# ---------------------------------------------------------------------------------------------- versions
def publish_version(theirs, branch, text, monkeypatch, day, files=("engine.txt",)):
    """Publish a commit on `branch` (made from main if it is new), dated `day` of January 2026, and go back to main."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"2026-01-{day:02d}T12:00:00+00:00")
    known = subprocess.run(["git", "rev-parse", "--verify", "-q", f"refs/heads/{branch}"], cwd=theirs, capture_output=True)
    git("checkout", *((branch,) if known.returncode == 0 else ("-b", branch)), cwd=theirs)
    for name in files:
        (theirs / name).parent.mkdir(parents=True, exist_ok=True)
        (theirs / name).write_text(text)
    git("add", ".", cwd=theirs)
    git("commit", "-m", text.strip(), cwd=theirs)
    git("push", "origin", f"HEAD:{branch}", cwd=theirs)
    git("checkout", "-", cwd=theirs)


def controller(repo):
    c = control.Controller(repo)
    c.settings["port"] = free_port()
    return c


def test_the_versions_are_the_branches_of_the_remote_the_newest_first(clone, tmp_path, monkeypatch):
    mine, theirs = clone
    c = controller(mine)
    here = c.current_version()
    assert here.branch == "main" and here.commit == git("rev-parse", "HEAD", cwd=mine) and here.subject == "one"
    assert [(v.branch, v.current, v.behind) for v in c.versions(fetch=False)] == [("main", True, 0)]
    publish_version(theirs, "claude/next", "next\n", monkeypatch, day=3)
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-02T12:00:00+00:00")
    publish(theirs, "2\n")
    assert [v.branch for v in c.versions(fetch=False)] == ["main"]          # what the clone knew, without the network
    said = []
    found = c.versions(log=said.append)
    assert [(v.branch, v.current, v.behind, v.date, v.subject) for v in found] == [
        ("claude/next", False, 0, "2026-01-03", "next"), ("main", True, 1, "2026-01-02", "2")]
    assert found[0].label == "claude/next   (2026-01-03)" and any("git fetch" in t for t in said)
    assert (mine / "engine.txt").read_text() == "1\n" and (mine / "worlds" / "first.zarr").exists()   # nothing moved
    # a clone that was made of one branch alone learns of the others all the same
    single = tmp_path / "single"
    git("clone", "--single-branch", "--branch", "main", str(tmp_path / "origin.git"), str(single))
    assert [v.branch for v in control.Controller(single).versions(fetch=False)] == ["main"]
    assert [v.branch for v in control.Controller(single).versions()] == ["claude/next", "main"]


def test_upgrade_switches_to_the_chosen_version_follows_it_and_comes_back(clone, monkeypatch):
    mine, theirs = clone
    c = controller(mine)
    publish_version(theirs, "claude/next", "next\n", monkeypatch, day=3, files=("engine.txt", "panel/new.py"))
    said = []
    result = c.upgrade(log=said.append, version="claude/next")
    assert result.changed and result.panel_changed and "now on the version claude/next" in result.message
    assert "open it again" in result.message and "first.zarr was deleted" in result.message
    assert (mine / "engine.txt").read_text() == "next\n" and c.current_version().branch == "claude/next"
    assert not (mine / "worlds" / "first.zarr").exists() and (mine / "worlds" / "other.zarr").exists()
    assert any("git checkout -B claude/next" in t for t in said)
    # the copy follows the version it switched to: a plain upgrade fetches that version's next commit
    (mine / "worlds" / "first.zarr").mkdir()
    publish_version(theirs, "claude/next", "next 2\n", monkeypatch, day=4)
    again = c.upgrade()
    assert again.changed and not again.panel_changed and (mine / "engine.txt").read_text() == "next 2\n"
    assert "open it again" not in again.message and not (mine / "worlds" / "first.zarr").exists()
    # and back, to a version this copy was on before and that has moved since
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-05T12:00:00+00:00")
    publish(theirs, "2\n")
    back = c.upgrade(version="main")
    assert back.changed and back.panel_changed and (mine / "engine.txt").read_text() == "2\n"
    assert c.current_version().branch == "main" and not (mine / "panel" / "new.py").exists()
    assert [(v.branch, v.current, v.behind) for v in c.versions(fetch=False)] == [("main", True, 0), ("claude/next", False, 0)]
    # the version this copy is on already is an ordinary upgrade
    assert not c.upgrade(version="main").changed


def test_a_switch_to_the_same_code_keeps_the_world_and_a_copy_on_no_version_can_choose_one(clone, monkeypatch):
    mine, theirs = clone
    git("push", "origin", "HEAD:refs/heads/same", cwd=theirs)
    c = controller(mine)
    same = c.upgrade(version="same")
    assert not same.changed and "same code" in same.message and c.current_version().branch == "same"
    assert (mine / "worlds" / "first.zarr").exists()
    git("checkout", "--detach", cwd=mine)
    assert c.current_version().branch == ""
    with pytest.raises(control.ControlError, match="Choose a version in the panel"):
        c.upgrade()
    publish(theirs, "2\n")
    result = c.upgrade(version="main")
    assert result.changed and c.current_version().branch == "main" and (mine / "engine.txt").read_text() == "2\n"


def test_a_switch_that_cannot_be_made_changes_nothing(clone, monkeypatch):
    mine, theirs = clone
    publish_version(theirs, "claude/next", "next\n", monkeypatch, day=3)
    c = controller(mine)
    head = git("rev-parse", "HEAD", cwd=mine)

    def unchanged():
        return (git("rev-parse", "HEAD", cwd=mine) == head and c.current_version().branch == "main"
                and (mine / "worlds" / "first.zarr").exists())
    for name in ("no-such-version", "--force", "main~1"):
        with pytest.raises(control.ControlError, match="There is no version .* Nothing was changed"):
            c.upgrade(version=name)
        assert unchanged()
    # a file of the engine that was changed here and differs in the other version
    (mine / "engine.txt").write_text("my own\n")
    with pytest.raises(control.ControlError) as e:
        c.upgrade(version="claude/next")
    assert "git checkout failed" in str(e.value) and "would be overwritten. Nothing was changed" in str(e.value)
    assert unchanged() and (mine / "engine.txt").read_text() == "my own\n"
    git("checkout", "--", "engine.txt", cwd=mine)
    # a branch of this copy with the version's name and commits of its own
    git("checkout", "-b", "claude/next", cwd=mine)
    (mine / "mine.txt").write_text("my own\n")
    git("add", "mine.txt", cwd=mine)
    git("commit", "-m", "my own", cwd=mine)
    git("checkout", "main", cwd=mine)
    with pytest.raises(control.ControlError, match="commits of its own on the version .claude/next.* Nothing was changed"):
        c.upgrade(version="claude/next")
    assert unchanged() and git("rev-parse", "claude/next", cwd=mine) != git("rev-parse", "origin/claude/next", cwd=mine)
    # the repository cannot be reached: the list the clone had stays, and nothing moves
    git("remote", "set-url", "origin", str(mine.parent / "gone.git"), cwd=mine)
    with pytest.raises(control.ControlError, match="could not be fetched .* Nothing was changed"):
        c.versions()
    with pytest.raises(control.ControlError, match="could not be fetched"):
        c.upgrade(version="claude/next")
    assert unchanged() and "claude/next" in [v.branch for v in c.versions(fetch=False)]


def test_the_versions_need_a_clone_and_say_so(tmp_path, clone, monkeypatch):
    mine, _ = clone
    plain = control.Controller(tmp_path / "no-clone")
    assert plain.current_version() is None
    with pytest.raises(control.ControlError, match="not a Git clone"):
        plain.versions()
    git("remote", "remove", "origin", cwd=mine)
    with pytest.raises(control.ControlError, match="does not know where it was cloned from"):
        control.Controller(mine).versions(fetch=False)
    monkeypatch.setattr(control.shutil, "which", lambda name: None)
    assert control.Controller(mine).current_version() is None
    with pytest.raises(control.ControlError, match="Git was not found"):
        control.Controller(mine).versions()


def test_the_panel_opens_again_with_the_python_that_runs_it(tmp_path):
    assert control.panel_command(tmp_path, executable=sys.executable, windows=False) == [
        str(Path(sys.executable)), str(tmp_path / "panel" / "world_engine_panel.py")]
    again = control.open_panel_again(tmp_path, command=[sys.executable, "-c", "open('again.txt', 'w').write('opened')"])
    assert again.wait(timeout=60) == 0 and (tmp_path / "again.txt").read_text() == "opened"
    with pytest.raises(control.ControlError, match="Could not open the panel again"):
        control.open_panel_again(tmp_path, command=[str(tmp_path / "no-such-python")])


# ---------------------------------------------------------------------------------------------- delete, rebuild, reset
def fake_repo(tmp_path):
    repo = tmp_path / "world-engine"
    for d in (".venv/bin", "worlds/first.zarr", "worlds/first.zarr.partial", ".worldengine", "src"):
        (repo / d).mkdir(parents=True)
    (repo / "README.md").write_text("code\n")
    (repo / ".venv" / "bin" / "python").write_text("")
    (repo / ".worldengine" / "panel.json").write_text("{}")
    return repo


def test_delete_lists_what_it_removes_and_what_it_leaves_and_keeps_the_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDENGINE_RUN_DIR", raising=False)
    repo = fake_repo(tmp_path)
    app = control.install_mac_app(ROOT, tmp_path / "Applications")       # a shortcut the panel made, for another repo
    c = control.Controller(repo)
    c.settings["port"] = free_port()
    c.settings["shortcuts"] = [str(app)]
    gone, kept = c.delete_plan()
    assert [p for p, _ in gone] == [repo / ".venv", repo / "worlds", repo / ".worldengine"]   # the app points elsewhere
    assert kept[0][0] == repo and "delete it yourself" in kept[0][1] and [w for _, w in kept[1:]] == ["Python", "Git"]
    removed = c.delete_everything()
    assert removed == [repo / ".venv", repo / "worlds", repo / ".worldengine"]
    assert repo.is_dir() and (repo / "README.md").exists() and (repo / "src").is_dir() and app.exists()


def test_delete_removes_the_app_it_installed_for_this_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDENGINE_RUN_DIR", raising=False)
    repo = fake_repo(tmp_path)
    shutil.copytree(PANEL / "assets", repo / "panel" / "assets")
    c = control.Controller(repo)
    c.settings["port"] = free_port()
    made = c.install_shortcut(tmp_path / "Applications") if not control.ON_WINDOWS else \
        [control.install_mac_app(repo, tmp_path / "Applications")]
    c.settings["shortcuts"] = [str(m) for m in made]
    assert str(made[0]) in [str(p) for p, _ in c.delete_plan()[0]]
    c.delete_everything()
    assert not made[0].exists() and repo.is_dir()


def test_the_panel_never_deletes_the_folder_itself_or_anything_outside_it(tmp_path):
    repo = fake_repo(tmp_path)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    for p in (repo, tmp_path, outside):
        with pytest.raises(control.ControlError, match="Refused to delete"):
            control.remove(p, repo)
    assert repo.is_dir() and outside.is_dir()
    with pytest.raises(control.ControlError, match="not a world folder"):
        control.Controller(repo).delete_world("README.md")


def test_rebuild_and_reset_delete_the_world_and_the_environment(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDENGINE_RUN_DIR", raising=False)
    repo = fake_repo(tmp_path)
    c = control.Controller(repo)
    c.settings["port"] = free_port()
    c.delete_world()
    assert not (repo / "worlds" / "first.zarr").exists() and not (repo / "worlds" / "first.zarr.partial").exists()
    assert c.reset_environment() and not (repo / ".venv").exists() and not c.reset_environment()


# ---------------------------------------------------------------------------------------------- settings
def test_the_settings_are_kept_and_checked(tmp_path, run_dir):
    c = control.Controller(tmp_path)
    assert (c.port, c.world) == (8765, "worlds/first.zarr")
    c.set_settings(port=" 9001 ", world="worlds/other.zarr")
    again = control.Controller(tmp_path)
    assert (again.port, again.world) == (9001, "worlds/other.zarr")
    for bad in ("abc", "0", "70000"):
        with pytest.raises(control.ControlError, match="whole number from 1 to 65535"):
            again.set_settings(port=bad)
    (run_dir / "panel.json").write_text("{not json")
    assert control.load_settings(tmp_path)["port"] == 8765
    (run_dir / "panel.json").write_text(json.dumps({"port": "8765; rm", "world": 3, "shortcuts": "x", "magic": "yes"}))
    assert control.load_settings(tmp_path) == {"port": 8765, "world": "worlds/first.zarr", "magic": False, "trade": False, "shortcuts": []}


def test_the_magic_box_names_its_own_world_and_passes_the_layer_to_the_launcher(tmp_path, run_dir, monkeypatch):
    """The box "Magic": the default world gives way to worlds/first-enchanted.zarr (the whole magic system) and back,
    the magic world of the box before it, worlds/first-magic.zarr, gives way to it too, a world of one's own choosing
    stays, the choice is kept, and the launcher builds with the layer it is given (--fantasy, -Fantasy)."""
    c = control.Controller(tmp_path)
    assert not c.magic and c.world == control.DEFAULT_WORLD
    c.set_settings(magic=True)
    assert c.magic and c.world == control.MAGIC_WORLD == "worlds/first-enchanted.zarr" and control.MAGIC == "enchanted"
    again = control.Controller(tmp_path)
    assert again.magic and again.world == control.MAGIC_WORLD
    again.set_settings(magic=False)
    assert not again.magic and again.world == control.DEFAULT_WORLD
    assert control.world_for_magic("worlds/first-magic.zarr", True) == control.MAGIC_WORLD
    assert control.world_for_magic("worlds/first-magic.zarr", False) == control.DEFAULT_WORLD
    again.set_settings(world="worlds/mine.zarr", magic=True)
    assert again.magic and again.world == "worlds/mine.zarr"
    posix = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=False, fantasy="magic")
    win = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=True, fantasy="magic")
    assert posix[-2:] == ["--fantasy", "magic"] and win[-2:] == ["-Fantasy", "magic"]
    assert not any("antasy" in a for a in control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=False) +
                   control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=True))
    run_sh, run_ps1 = ((ROOT / "scripts" / name).read_text(encoding="utf-8") for name in ("run.sh", "run.ps1"))
    assert "--fantasy) FANTASY=$2" in run_sh and '${FANTASY:+--fantasy "$FANTASY"}' in run_sh and "first${FANTASY:+-$FANTASY}.zarr" in run_sh
    assert "[string]$Fantasy" in run_ps1 and '@("--fantasy", $Fantasy)' in run_ps1 and '("first" + $layer + ".zarr")' in run_ps1
    asked = []

    def launcher(port, world, repo, fantasy=None, seed=None):
        asked.append((world, fantasy))
        return [sys.executable, "-c", "pass"]
    monkeypatch.setattr(control, "launcher_command", launcher)
    c = control.Controller(tmp_path)
    c.set_settings(port=free_port())
    c.start()
    c.wait_running(30)
    assert asked == [(tmp_path / "worlds" / "mine.zarr", "enchanted")]


def test_a_seed_chooses_its_world_as_the_launchers_name_it_and_reaches_the_launcher(tmp_path, run_dir, monkeypatch):
    """The box "Seed" and the button "New world": a seed N chooses worlds/preview-seedN.zarr (with Magic,
    worlds/preview-seedN-enchanted.zarr), the names scripts/run.sh and run.ps1 give the world they build from a seed;
    the seed is read back from the world's name; an empty box is the default world; and Start passes the seed to the
    launcher (--seed, -Seed), which builds the world from it."""
    assert control.world_for(None, False) == control.DEFAULT_WORLD and control.world_for(None, True) == control.MAGIC_WORLD
    assert control.world_for(7, False) == "worlds/preview-seed7.zarr"
    assert control.world_for(7, True) == "worlds/preview-seed7-enchanted.zarr"
    assert [control.seed_of(w) for w in ("worlds/preview-seed7.zarr", "worlds/preview-seed7-enchanted.zarr",
                                         "worlds/first.zarr", "worlds/mine.zarr", "worlds/preview-seed7.zarr.partial")] == [7, 7, None, None, None]
    run_sh, run_ps1 = ((ROOT / "scripts" / name).read_text(encoding="utf-8") for name in ("run.sh", "run.ps1"))
    assert "WORLD=worlds/$PROFILE${SEED:+-seed$SEED}${FANTASY:+-$FANTASY}.zarr" in run_sh and '${SEED:+--seed "$SEED"}' in run_sh
    assert '("$BuildProfile" + $(if ($Seed) { "-seed$Seed" } else { "" }) + $layer + ".zarr")' in run_ps1
    assert '@("--seed", $Seed)' in run_ps1

    c = control.Controller(tmp_path)
    c.set_settings(seed="7")
    assert c.world == "worlds/preview-seed7.zarr" and c.seed == 7
    c.set_settings(magic=True)
    assert c.world == "worlds/preview-seed7-enchanted.zarr" and c.seed == 7
    assert control.Controller(tmp_path).seed == 7                       # kept, in the world's name
    c.set_settings(seed="")
    assert c.world == control.MAGIC_WORLD and c.seed is None
    c.set_settings(world="worlds/mine.zarr")
    assert c.seed is None
    c.set_settings(seed=" 12 ")                                         # a seed typed chooses its world, whatever was chosen
    assert c.world == "worlds/preview-seed12-enchanted.zarr"
    c.set_settings(world="worlds/preview-seed5.zarr")                   # a seed's world chosen in the list: its seed
    assert c.seed == 5

    posix = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=False, seed=7)
    win = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=True, seed=7)
    assert posix[-2:] == ["--seed", "7"] and win[-2:] == ["-Seed", "7"]
    plain = control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=False) + \
        control.launcher_command(8765, tmp_path / "w.zarr", tmp_path, windows=True)
    assert "--seed" not in plain and "-Seed" not in plain
    asked = []

    def launcher(port, world, repo, fantasy=None, seed=None):
        asked.append((world, fantasy, seed))
        return [sys.executable, "-c", "pass"]
    monkeypatch.setattr(control, "launcher_command", launcher)
    c.set_settings(port=free_port(), seed="41", magic=False)
    c.start()
    c.wait_running(30)
    assert asked == [(tmp_path / "worlds" / "preview-seed41.zarr", None, 41)]


def test_the_trade_box_names_its_layer_and_world_alone_and_with_magic(tmp_path, run_dir, monkeypatch):
    """The box "Trade": a world that Start builds gets the invented layer economy; with the box "Magic" too, the layer
    that lays both (the launchers take one layer). The world follows, as the launchers name it, and back; the choice
    is kept; and an upgrade deletes the default worlds of every layer."""
    assert [control.layer_for(m, t) for m, t in ((False, False), (True, False), (False, True), (True, True))] == \
        [None, "enchanted", "economy", "enchanted-economy"]
    for layer in ("enchanted", "economy", "enchanted-economy"):
        assert (ROOT / "data" / "fantasy" / f"{layer}.yaml").exists()
    assert control.world_for(None, False, True) == control.TRADE_WORLD == "worlds/first-economy.zarr"
    assert control.world_for(None, True, True) == control.BOTH_WORLD == "worlds/first-enchanted-economy.zarr"
    assert control.world_for(7, False, True) == "worlds/preview-seed7-economy.zarr"
    assert control.world_for(7, True, True) == "worlds/preview-seed7-enchanted-economy.zarr"
    assert [control.seed_of(control.world_for(7, m, t)) for m in (False, True) for t in (False, True)] == [7, 7, 7, 7]
    assert {control.TRADE_WORLD, control.BOTH_WORLD, control.MAGIC_WORLD, control.DEFAULT_WORLD} <= set(control.ENGINE_WORLDS)
    c = control.Controller(tmp_path)
    assert not c.trade and c.layer is None
    c.set_settings(trade=True)
    assert c.trade and c.world == control.TRADE_WORLD and c.layer == "economy"
    c.set_settings(magic=True)
    assert c.world == control.BOTH_WORLD and c.layer == "enchanted-economy"
    again = control.Controller(tmp_path)
    assert again.trade and again.magic and again.world == control.BOTH_WORLD
    again.set_settings(seed="9")
    assert again.world == "worlds/preview-seed9-enchanted-economy.zarr"
    again.set_settings(magic=False)
    assert again.world == "worlds/preview-seed9-economy.zarr" and again.layer == "economy"
    again.set_settings(trade=False, world="worlds/mine.zarr")
    assert again.world == "worlds/mine.zarr" and again.layer is None       # a world of one's own choosing stays
    asked = []

    def launcher(port, world, repo, fantasy=None, seed=None):
        asked.append((world, fantasy, seed))
        return [sys.executable, "-c", "pass"]
    monkeypatch.setattr(control, "launcher_command", launcher)
    again.set_settings(port=free_port(), seed="9", magic=True, trade=True)
    again.start()
    again.wait_running(30)
    assert asked == [(tmp_path / "worlds" / "preview-seed9-enchanted-economy.zarr", "enchanted-economy", 9)]


def test_a_seed_that_is_not_one_is_refused_and_changes_nothing(tmp_path, run_dir):
    c = control.Controller(tmp_path)
    c.set_settings(port=9001, seed="7")
    for bad in ("seven", "0", "-3", "7.5", str(control.SEED_MAX + 1)):
        with pytest.raises(control.ControlError, match="A seed is a whole number"):
            c.set_settings(port=9002, seed=bad)
        assert c.world == "worlds/preview-seed7.zarr" and c.port == 9001        # neither the seed nor the port changed
    assert control.check_seed("") is None and control.check_seed(None) is None and control.check_seed(str(control.SEED_MAX)) == control.SEED_MAX


def test_a_new_world_draws_a_seed_whose_world_is_not_built_yet(tmp_path, run_dir):
    """The button "New world" asks for a seed: drawn at random, never one whose world is built already (with Magic as
    it is), and choosing it is left to set_settings; when every seed drawn is taken, it says so."""
    c = control.Controller(tmp_path)

    class Draws:                                                        # the seeds it is given, in turn
        def __init__(self, *seeds):
            self.seeds = list(seeds)

        def randint(self, lo, hi):
            assert (lo, hi) == (1, control.SEED_MAX)
            return self.seeds.pop(0) if len(self.seeds) > 1 else self.seeds[0]
    (tmp_path / "worlds" / "preview-seed3.zarr").mkdir(parents=True)
    assert c.new_seed(Draws(3, 3, 8)) == 8 and c.world == control.DEFAULT_WORLD     # 3 is built: skipped; nothing chosen
    c.set_settings(magic=True)
    assert c.new_seed(Draws(3)) == 3                                    # with Magic, seed 3's world is another, not built
    c.set_settings(magic=False)
    with pytest.raises(control.ControlError, match="Could not find a seed"):
        c.new_seed(Draws(3))                                            # every seed drawn has its world built already
    assert 1 <= c.new_seed() <= control.SEED_MAX
    st = control.Status(control.STOPPED)
    assert control.button_states(st)["new"] == control.button_states(st)["rebuild"] and "new" in control.BUTTONS


def test_the_worlds_of_the_dropdown(tmp_path):
    for d in ("worlds/b.zarr", "worlds/a.zarr", "worlds/a.zarr.partial", "worlds/notes"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "worlds" / "file.zarr").write_text("")
    assert control.worlds(tmp_path) == ["worlds/a.zarr", "worlds/b.zarr"]


# ---------------------------------------------------------------------------------------------- shortcuts and the app
def test_the_mac_app_is_a_whole_bundle_that_runs_the_panel_of_this_folder(tmp_path):
    app = control.install_mac_app(ROOT, tmp_path, python="/opt/homebrew/bin/python3.13")
    assert app == tmp_path / "World Engine.app"
    with open(app / "Contents" / "Info.plist", "rb") as f:
        info = plistlib.load(f)
    assert info["CFBundleExecutable"] == "world-engine" and info["CFBundlePackageType"] == "APPL"
    assert info["CFBundleIconFile"] == "world-engine.icns" and info["CFBundleName"] == "World Engine"
    exe = app / "Contents" / "MacOS" / "world-engine"
    text = exe.read_text(encoding="utf-8")
    assert text.startswith("#!/bin/sh\n") and str(ROOT.resolve()) in text and "/opt/homebrew/bin/python3.13" in text
    assert (app / "Contents" / "Resources" / "world-engine.icns").read_bytes() == (PANEL / "assets" / "world-engine.icns").read_bytes()
    if sys.platform != "win32":
        assert os.access(exe, os.X_OK)
        subprocess.run(["/bin/sh", "-n", str(exe)], check=True)
    control.install_mac_app(ROOT, tmp_path)                                  # made again over its own
    foreign = tmp_path / "other" / "World Engine.app"
    foreign.mkdir(parents=True)
    with pytest.raises(control.ControlError, match="not made by this panel"):
        control.install_mac_app(ROOT, tmp_path / "other")


@pytest.mark.skipif(sys.platform == "win32", reason="the app's script is a POSIX shell script")
def test_the_mac_apps_script_finds_the_panel_and_passes_its_arguments(tmp_path):
    """Run the app's executable as LaunchServices would (a short PATH): it starts the panel with the given Python."""
    app = control.install_mac_app(ROOT, tmp_path, python=sys.executable)
    r = subprocess.run([str(app / "Contents" / "MacOS" / "world-engine"), "--help"], capture_output=True, text=True,
                       env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(tmp_path)})
    assert r.returncode == 0 and "--self-test" in r.stdout


@pytest.mark.skipif(sys.platform == "win32", reason="the lines are compared as POSIX paths; on Windows the entry means nothing")
def test_the_linux_entry_names_the_panel_its_icon_and_its_folder(tmp_path):
    """The desktop entry file of Ubuntu (and of other desktops that follow freedesktop.org). Written and committed before
    install_linux_entry existed; tests/test_linux_install.py holds the rest. Changed afterwards in one thing: it is
    skipped on Windows, where it failed in the workflow's run 47632315081 because it writes the paths it expects with
    forward slashes, while the entry made on Windows holds that system's paths (the test's fault, not the entry's)."""
    entry = control.install_linux_entry(ROOT, tmp_path, python="/usr/bin/python3.12")
    assert entry == tmp_path / "world-engine.desktop" and control.ENTRY_NAME == "world-engine.desktop"
    lines = entry.read_text(encoding="utf-8").splitlines()
    assert [x for x in lines if not x.startswith("#")][0] == "[Desktop Entry]"
    root = str(ROOT.resolve())
    for line in ("Type=Application", "Name=World Engine", "Terminal=false", f"Icon={root}/panel/assets/world-engine.png",
                 f"X-World-Engine-Repo={root}"):
        assert line in lines, line
    exec_ = [x for x in lines if x.startswith("Exec=")]
    assert len(exec_) == 1 and exec_[0].startswith("Exec=/usr/bin/python3.12 ") and "panel/world_engine_panel.py" in exec_[0]
    assert control.entry_repo(entry) == root
    control.install_linux_entry(ROOT, tmp_path)                              # made again over its own
    assert control.entry_repo(entry) == root and not list(tmp_path.glob("*.part"))
    foreign = tmp_path / "other" / "world-engine.desktop"
    foreign.parent.mkdir()
    foreign.write_text("[Desktop Entry]\nType=Application\nName=Another\nExec=true\n")
    with pytest.raises(control.ControlError, match="not made by this panel"):
        control.install_linux_entry(ROOT, tmp_path / "other")
    assert "Name=Another" in foreign.read_text() and control.entry_repo(foreign) is None


def test_the_kind_of_icon_can_be_named_on_any_system(tmp_path):
    """The Mac app and the Linux entry are plain files, which any system can write: the Mac installer names the app, so
    that its tests run on Linux, where the panel by itself now makes the entry."""
    repo = fake_repo(tmp_path)
    shutil.copytree(PANEL / "assets", repo / "panel" / "assets")
    c = control.Controller(repo)
    assert c.install_shortcut(tmp_path / "a", kind="app") == [tmp_path / "a" / "World Engine.app"]
    assert (tmp_path / "a" / "World Engine.app" / "Contents" / "Info.plist").is_file()
    assert c.install_shortcut(tmp_path / "b", kind="entry") == [tmp_path / "b" / "world-engine.desktop"]
    assert (tmp_path / "b" / "world-engine.desktop").is_file()
    if sys.platform.startswith("linux"):                                     # by itself: the entry on Linux
        assert c.install_shortcut(tmp_path / "c") == [tmp_path / "c" / "world-engine.desktop"]
    assert set(c.settings["shortcuts"]) >= {str(tmp_path / "a" / "World Engine.app"), str(tmp_path / "b" / "world-engine.desktop")}


def test_delete_removes_the_entry_of_this_folder_and_no_other_file(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDENGINE_RUN_DIR", raising=False)
    repo = fake_repo(tmp_path)
    c = control.Controller(repo)
    c.settings["port"] = free_port()
    mine = c.install_shortcut(tmp_path / "apps", kind="entry")[0]
    others = control.install_linux_entry(ROOT, tmp_path / "others")          # the entry of another folder's panel
    plain = tmp_path / "plain" / "world-engine.desktop"                      # a file that no panel made
    plain.parent.mkdir()
    plain.write_text("[Desktop Entry]\nType=Application\nName=World Engine\nExec=true\n")
    c.settings["shortcuts"] = [str(mine), str(others), str(plain)]
    assert c.shortcut_paths() == [str(mine)]
    assert [p for p, _ in c.delete_plan()[0] if p.suffix == ".desktop"] == [mine]
    c.delete_everything()
    assert not mine.exists() and others.exists() and plain.exists() and repo.is_dir()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows shortcuts")
def test_the_windows_shortcut_is_made_in_the_folder_given(tmp_path):
    made = control.install_windows_shortcuts(ROOT, [tmp_path])
    assert made == [tmp_path / "World Engine.lnk"] and made[0].exists()
    read = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:WE_LNK); "
            "Write-Output $s.TargetPath; Write-Output $s.Arguments; Write-Output $s.IconLocation")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", read], capture_output=True, text=True, check=True,
                         env={**os.environ, "WE_LNK": str(made[0])}).stdout.splitlines()
    assert out[0].lower().endswith(("pythonw.exe", "python.exe")) and "world_engine_panel.py" in out[1]
    assert out[2].lower().endswith("world-engine.ico,0")


# ---------------------------------------------------------------------------------------------- icons
def png_pixels(data):
    """Width, height and raw rows of a PNG written by icons.png_bytes (one IDAT, filter 0)."""
    w, h = icons.png_size(data)
    pos, idat = 8, b""
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        assert zlib.crc32(data[pos + 4:pos + 8 + n]) & 0xFFFFFFFF == struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        if kind == b"IDAT":
            idat += data[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    assert len(raw) == h * (1 + 4 * w)
    return w, h, raw


def test_every_button_icon_is_a_whole_png_with_something_drawn():
    for name in icons.ICONS:
        for size in (20, 40):
            w, h, raw = png_pixels(icons.icon_png(name, size))
            assert (w, h) == (size, size)
            alphas = [raw[r * (1 + 4 * w) + 1 + 4 * x + 3] for r in range(h) for x in range(w)]
            assert 0.05 < sum(a > 128 for a in alphas) / len(alphas) < 0.9, name


def test_the_app_icons_hold_the_sizes_each_system_wants():
    ico = (PANEL / "assets" / "world-engine.ico").read_bytes()
    reserved, kind, count = struct.unpack("<HHH", ico[:6])
    assert (reserved, kind) == (0, 1)
    sizes = []
    for i in range(count):
        w, h, _, _, planes, bits, length, offset = struct.unpack("<BBBBHHII", ico[6 + 16 * i:22 + 16 * i])
        png = ico[offset:offset + length]
        assert icons.png_size(png) == ((w or 256), (h or 256)) and (planes, bits) == (1, 32)
        sizes.append(w or 256)
    assert {16, 32, 48, 256} <= set(sizes)
    icns = (PANEL / "assets" / "world-engine.icns").read_bytes()
    assert icns[:4] == b"icns" and struct.unpack(">I", icns[4:8])[0] == len(icns)
    pos, found = 8, {}
    while pos < len(icns):
        kind, length = struct.unpack(">4sI", icns[pos:pos + 8])
        found[kind.decode()] = icons.png_size(icns[pos + 8:pos + length])[0]
        pos += length
    assert found == {kind: size for kind, size in make_icons.ICNS_TYPES}
    assert icons.png_size((PANEL / "assets" / "world-engine.png").read_bytes()) == (256, 256)
    # the files are what make_icons.py draws now
    first = struct.unpack("<BBBBHHII", ico[6:22])
    assert ico[first[7]:first[7] + first[6]] == make_icons.planet_png(16)


# ---------------------------------------------------------------------------------------------- the window
def has_tkinter():
    return importlib.util.find_spec("tkinter") is not None


@pytest.mark.skipif(not has_tkinter(), reason="this Python has no tkinter")
@pytest.mark.skipif(sys.platform.startswith("linux") and not os.environ.get("DISPLAY"), reason="no screen")
def test_the_panels_self_test(tmp_path):
    r = subprocess.run([sys.executable, str(PANEL / "world_engine_panel.py"), "--self-test",
                        "--self-test-out", str(tmp_path / "said.txt")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "self-test passed" in r.stdout, r.stdout + r.stderr
    assert (tmp_path / "said.txt").read_text().startswith("self-test passed")


def test_the_panel_says_how_to_get_tkinter_when_it_is_missing(tmp_path):
    """Homebrew's Python has no tkinter until python-tk@3.13 is installed: the panel says so, and ends with 3."""
    hide = tmp_path / "hide"
    hide.mkdir()
    (hide / "tkinter.py").write_text("raise ImportError('no tkinter here')\n")
    r = subprocess.run([sys.executable, str(PANEL / "world_engine_panel.py")], capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(hide)})
    assert r.returncode == 3 and "brew install python-tk@" in r.stderr and "python.org" in r.stderr
