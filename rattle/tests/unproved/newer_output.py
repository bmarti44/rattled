#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Check that a session which takes over from its first process leaves a program alone that somebody else has just written.

The first process answers from the cache on the disk. Once the session has compiled everything, it puts its own program in
the place of that one, and nobody has asked for it. So it may replace only what the first process left there. It has to look
at that right before it gives its program the name, and not before a build that can take long. This puts another program
there in between.

It lets the session run for short times and looks only while it stands still. The program is large, so that one of these looks
finds it writing. The session closes its new file before it looks at the old one. So as long as it has that file open, its look
is still to come. What can happen in the few system calls after the look isn't tested here.

- `named`: the session goes on, and its program could get the name. The other one is a program of this compiler too, so only
  its identity tells it from the one that may go. The session has to say what is in its way.
- `lost`: the same, but its file is taken away, so its build fails. What it then clears up must not be the other program.
- `full`: the session passes its limit of memory as it links, so its program gets the name, and then it gives up. It has a
  process build again what is there, and for that takes the old program away. The other one comes before that. The session
  then says nothing until the next edit, so here it is a script, which no edit replaces."""

import contextlib
import ctypes
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

TRIES = 20  # to stop a session there. The first is enough unless the machine is very busy
LARGE = 32 << 20
SLICE = 0.001
PATIENCE = 180
HEAD = "#![allow(unproved_code)]\n"
SCRIPT = b"#!/bin/sh\nexit 77\n"
LIMIT_SAID = b"this session has reached its limit"
IN_THE_WAY = b"error: can't write program: "
REFUSED = b"writing program would overwrite a file that isn't an earlier output of this step. Move it, or give another output"

if sys.platform == "darwin":
    system, usage, info = ctypes.CDLL(None), (ctypes.c_uint64 * 64)(), (ctypes.c_uint32 * 34)()

    def is_standing(process):
        # PROC_PIDTBSDINFO, where the state is the second number, and SSTOP.
        size = system.proc_pidinfo(process, 3, ctypes.c_uint64(0), info, ctypes.sizeof(info))
        return size == ctypes.sizeof(info) and info[1] == 4

    def held(process):
        # RUSAGE_INFO_V0, where ri_phys_footprint is the tenth number, after the 16 bytes of the file's name.
        if system.proc_pid_rusage(process, 0, ctypes.byref(usage)):
            raise ValueError("the system doesn't say how much memory the session holds")
        return usage[9]

    def opened(process):
        said = subprocess.run(["/usr/sbin/lsof", "-p", str(process), "-Fn"], capture_output=True, check=False, text=True).stdout
        return [Path(it[1:]).name for it in said.splitlines() if it.startswith("n")]
else:

    def is_standing(process):
        return Path(f"/proc/{process}/stat").read_text(encoding="utf-8").rpartition(") ")[2].startswith("T")

    def held(process):
        lines = Path(f"/proc/{process}/status").read_text(encoding="utf-8").splitlines()
        return sum(int(it.split()[1]) for it in lines if it.startswith(("VmRSS:", "VmSwap:"))) << 10

    def opened(process):
        return [Path(os.readlink(it)).name for it in Path(f"/proc/{process}/fd").iterdir()]


class Check:
    def __init__(self, work, compiler, core):
        work.mkdir(parents=True)
        os.chdir(work)
        self.env = {**os.environ, "HOME": str(work)}
        for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
            self.env.pop(key, None)
        self.command = [compiler, "build", "--unproved", "--threads", "1", "--disk-cache=on", "--crate-name", "app"]
        self.words = ["--output", "program", f"core={core}.rti", "large=large.rt,core", "app=app.rt,core,large"]
        Path("large.rt").write_text(f"{HEAD}pub static LARGE: [u8; {LARGE}] = [7; {LARGE}];\n", encoding="utf-8")
        self.number, self.before, self.during = 0, 0, 0  # the last two in bytes, of all sessions
        Path("other.rt").write_text(f"{HEAD}fn main() -> u8 {{ 77 }}\n", encoding="utf-8")
        self.build("--output", "native", f"core={core}.rti", "app=other.rt,core")
        self.edit()

    def build(self, *words):
        subprocess.run([*self.command, *words], env=self.env, check=True, stderr=subprocess.DEVNULL)

    def edit(self):
        self.number = self.number % 50 + 1
        text = f"{HEAD}fn main() -> u8 {{ large::LARGE[{self.number}] + {self.number} }}\n"
        Path("next").write_text(text, encoding="utf-8")
        os.rename("next", "app.rt")

    def answer(self, limit=PATIENCE):
        ready = select.select([self.session.stdout], [], [], limit)[0]
        return self.session.stdout.readline().decode().strip() if ready else None

    def says(self, expected, reason, intact=None):
        """Waits for the next answer, which has to give this reason. If `intact` has an inode and bytes, the program keeps both."""
        end = time.monotonic() + PATIENCE
        while (found := self.answer(0.05)) is None and time.monotonic() < end:
            self.check_intact(intact, "nothing yet")
        self.check_intact(intact, found)
        said, self.heard = Path("said").read_bytes()[self.heard :], Path("said").stat().st_size
        if found != expected or reason not in said:
            raise ValueError(f"it says {found} and not {expected}, or not why: {said.decode()}")

    def check_intact(self, intact, found):
        if intact and (self.program(), Path("program").read_bytes() if self.program() else b"") != intact:
            what = "is gone" if self.program() is None else "was replaced"
            raise ValueError(f"the other program {what}, and the session says {found}")

    def program(self):
        with contextlib.suppress(FileNotFoundError):
            return os.stat("program").st_ino
        return None

    def stand_still(self):
        self.session.send_signal(signal.SIGSTOP)
        end = time.monotonic() + PATIENCE
        while not is_standing(self.session.pid):
            if time.monotonic() > end:
                raise ValueError("the session doesn't stand still")

    def go_on(self):
        self.session.send_signal(signal.SIGCONT)

    def stop_as_it_writes(self, first):
        """Gives the session's new file, which it still has open, or nothing if that time was missed."""
        end = time.monotonic() + PATIENCE
        while time.monotonic() < end:
            self.stand_still()
            if self.program() != first:
                return None
            found, now = list(Path().glob("program.*.partial")), held(self.session.pid)
            self.most = max(self.most, now)
            if found and found[0].name in opened(self.session.pid):
                self.during = max(self.during, now)
                return found[0]
            if not found:
                self.before = max(self.before, now)
            self.go_on()
            time.sleep(SLICE)
        raise ValueError("the session never took over")

    def stop_as_it_gives_up(self, first):
        """Gives whether its program has its name and it hasn't said yet that it has reached its limit."""
        end = time.monotonic() + PATIENCE
        while time.monotonic() < end:
            self.stand_still()
            if LIMIT_SAID in Path("said").read_bytes():
                return False
            if self.program() not in (None, first):
                return True
            self.go_on()
            time.sleep(SLICE)
        raise ValueError("the session never took over")

    def case(self, name, tries):
        """Gives whether the session was stopped there."""
        self.build(*self.words)
        # It last looks at its memory before it links, which takes at least as much again as the large text. How much it holds
        # by then differs between systems, so each try has another limit.
        self.heard, self.most, limit = 0, 0, max(self.before, self.during) - (tries % 4 + 1) * LARGE // 4
        with open("said", "wb") as said:
            self.session = subprocess.Popen(
                [*self.command, "--watch", *([f"--session-memory={limit}"] if name == "full" else []), *self.words],
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=said,
                bufsize=0,
            )
        where = name
        try:
            self.says("ok", b"")
            first = self.program()
            partial = self.stop_as_it_writes(first)
            if partial is None:
                return False
            where = f"{name}, with {partial} open"
            if name == "full":
                if self.most <= limit:
                    return False
                # It measures its memory every 100 ms, and that is due when it goes on. What counts is the most it has held.
                time.sleep(0.2)
                self.go_on()
                if not self.stop_as_it_gives_up(first):
                    return False
            if name == "lost":
                partial.unlink()
            Path("other").write_bytes(SCRIPT if name == "full" else Path("native").read_bytes())
            os.chmod("other", 0o755)
            intact = (os.stat("other").st_ino, Path("other").read_bytes())
            os.rename("other", "program")
            self.go_on()
            if name == "full":
                end = time.monotonic() + PATIENCE
                while LIMIT_SAID not in Path("said").read_bytes():
                    self.check_intact(intact, "nothing yet")
                    if time.monotonic() > end:
                        raise ValueError("it never says that it has reached its limit")
                    time.sleep(0.05)
                self.heard = Path("said").stat().st_size
                # The next edit asks for a program again, and only says what is in its way.
                self.edit()
                self.says("failed", REFUSED, intact)
                os.unlink("program")
            else:
                self.says("failed", IN_THE_WAY, intact)
                if LIMIT_SAID in Path("said").read_bytes():
                    raise ValueError("it has reached a limit that nobody gave it")
            # A new request may replace a program.
            self.edit()
            self.says("ok", b"")
            if (found := subprocess.run(["./program"], check=False).returncode) != self.number + 7:
                raise ValueError(f"the next program gives {found}, and not {self.number + 7}")
            print(f"{where}: the other program was left alone")
            return True
        except ValueError as error:
            raise ValueError(f"{where}: {error}") from error
        finally:
            self.session.kill()
            self.session.wait()
            for it in Path().glob("program*"):
                it.unlink()


def main():
    core = Path(__file__).absolute().parents[2] / "library/core/core"
    check = Check(Path(sys.argv[1]).absolute() / "newer_output", Path(os.environ["RATTLE"]).absolute(), core)
    wrong = []
    for name in ("named", "lost", "full"):
        try:
            if not any(check.case(name, tries) for tries in range(TRIES)):
                # Then this has shown nothing, so it must not pass.
                wrong.append(f"{name}: none of {TRIES} tries stopped the session where it has to be")
        except ValueError as error:
            wrong.append(str(error))
    print(f"it holds {check.before >> 20} MiB before it writes the program, and {check.during >> 20} then")
    sys.exit("\n".join(wrong) or None)


if __name__ == "__main__":
    main()
