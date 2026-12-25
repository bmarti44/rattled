#!/usr/bin/env python3
"""When a session starts, and when not."""

import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import unattended

HOUR = timedelta(hours=1)


class Unattended(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name) / "clone/.agent"
        self.logs = Path(scratch.name) / "projects"
        self.folder.mkdir(parents=True)
        (self.logs / "x").mkdir(parents=True)

    def reason(self):
        return unattended.reason_to_wait(self.folder, self.logs)

    def session(self, silent=0, command="sleep 60"):
        """A program named claude, whose log and record are so many seconds old."""
        program = self.folder / "claude"
        if not program.exists():
            shutil.copy("/bin/bash", program)
            if os.uname().sysname == "Darwin":
                subprocess.run(["codesign", "--force", "--sign", "-", program], check=True, capture_output=True)
        process = subprocess.Popen([program, "-c", f"{command}; :"], start_new_session=True)
        self.addCleanup(process.wait)
        self.addCleanup(os.killpg, process.pid, signal.SIGKILL)
        name = f"s{process.pid}"
        unattended.record(self.folder, process.pid, name)
        (self.logs / f"x/{name}.jsonl").touch()
        self.silence(process, silent)
        return process

    def silence(self, process, seconds):
        for file in (self.logs / f"x/s{process.pid}.jsonl", self.folder / f"sessions/{process.pid}"):
            os.utime(file, (time.time() - seconds, time.time() - seconds))

    def reason_with_command(self):
        """The reason, once the session's command runs. On a busy machine that takes a while."""
        end = time.time() + 30
        while not (reason := self.reason()) and time.time() < end:
            time.sleep(0.1)
        return reason

    def wait_for(self, line):
        (self.folder / "waiting").write_text(line + "\n")

    def test_nothing_in_the_way(self):
        self.assertIsNone(self.reason())

    def test_pause(self):
        (self.folder / "PAUSE").touch()
        self.assertIn("PAUSE", self.reason())

    def test_a_session_at_work(self):
        self.session()
        self.assertIn("at work", self.reason())

    def test_a_session_at_work_beside_one_that_ended(self):
        self.session()
        unattended.record(self.folder, 999999, "ended")
        self.assertIn("at work", self.reason())

    def test_a_silent_session(self):
        self.session(silent=2 * unattended.IDLE)
        self.assertIsNone(self.reason())

    def test_a_silent_session_whose_command_runs(self):
        self.session(silent=2 * unattended.IDLE, command="/bin/sh -c 'sleep 60; :'")
        self.assertIn("at work", self.reason_with_command())

    def test_a_command_that_never_ends(self):
        session = self.session(silent=2 * unattended.IDLE, command="/bin/sh -c 'sleep 60; :'")
        self.assertIn("at work", self.reason_with_command())
        self.silence(session, 2 * unattended.STUCK)
        self.assertIsNone(self.reason())

    def test_another_program_with_its_number(self):
        unattended.record(self.folder, os.getpid(), "s")
        self.assertIsNone(self.reason())

    def test_until(self):
        now = datetime.now()
        for later in (now + HOUR, (now + HOUR).astimezone(timezone.utc)):
            self.wait_for(f"until {later.isoformat()}")
            self.assertIn("until", self.reason())
        self.wait_for(f"until {(now - HOUR).isoformat()}")
        self.assertIsNone(self.reason())

    def test_a_line_that_nobody_can_read(self):
        self.wait_for("until tomorrow\nnonsense")
        self.assertIsNone(self.reason())

    def test_a_run_on_github(self):
        self.wait_for("run 7")
        with mock.patch.object(unattended, "finished", return_value=True):
            self.assertIsNone(self.reason())
        with mock.patch.object(unattended, "finished", return_value=False):
            self.assertIn("run 7", self.reason())
            old = time.time() - 25 * 60 * 60
            os.utime(self.folder / "waiting", (old, old))
            self.assertIsNone(self.reason())

    def test_a_start_that_fails_isnt_repeated_at_once(self):
        with mock.patch.object(unattended, "SESSION", ["sh", "-c", 'echo "$2" in $PWD; exit 3']):
            unattended.start(self.folder, self.logs)
        log = next((self.folder / "logs").iterdir()).read_text()
        self.assertIn(unattended.PROMPT, log)
        self.assertIn("clone", log)
        self.assertIn("until", (self.folder / "waiting").read_text())

    def test_a_session_that_hangs_is_ended(self):
        with mock.patch.object(unattended, "SESSION", ["sh", "-c", "exec sleep 60"]), mock.patch.object(unattended, "IDLE", 1):
            began = time.time()
            unattended.start(self.folder, self.logs, look=0.5)
        self.assertLess(time.time() - began, 30)


if __name__ == "__main__":
    unittest.main()
