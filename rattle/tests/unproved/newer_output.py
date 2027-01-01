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

- `named`: the session goes on, and its program could get the name.
- `lost`: its file is taken away, so its build fails. What it then clears up must not be the other program.
- `full`: the session passes its limit of memory as it writes, so its program gets the name, and then it gives up. It has a
  process build again what is there, and for that takes the old program away. The other one comes before that."""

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
OTHER = b"#!/bin/sh\nexit 77\n"
LIMIT_SAID = b"this session has reached its limit"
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
        self.number, self.before, self.during = 0, 0, 0
        self.edit()

    def edit(self):
        self.number = self.number % 50 + 1
        text = f"{HEAD}fn main() -> u8 {{ large::LARGE[{self.number}] + {self.number} }}\n"
        Path("next").write_text(text, encoding="utf-8")
        os.rename("next", "app.rt")

    def answer(self, limit=PATIENCE):
        ready = select.select([self.session.stdout], [], [], limit)[0]
        return self.session.stdout.readline().decode().strip() if ready else None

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
            found = list(Path().glob("program.*.partial"))
            if found and found[0].name in opened(self.session.pid):
                self.during = max(self.during, held(self.session.pid))
                return found[0]
            if not found:
                self.before = max(self.before, held(self.session.pid))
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

    def case(self, name):
        """Gives whether the session was stopped there."""
        subprocess.run([*self.command, *self.words], env=self.env, check=True, stderr=subprocess.DEVNULL)
        limit = [f"--session-memory={(self.before + self.during) // 2}"] if name == "full" else []
        with open("said", "wb") as said:
            self.session = subprocess.Popen(
                [*self.command, "--watch", *limit, *self.words],
                env=self.env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=said,
                bufsize=0,
            )
        try:
            if (found := self.answer()) != "ok":
                raise ValueError(f"{name}: its first answer is {found}")
            first = self.program()
            partial = self.stop_as_it_writes(first)
            if partial is None:
                return False
            where = f"{name}, with {partial} open"
            if name == "full":
                # Its own look at the memory comes every 100 ms.
                time.sleep(0.2)
                self.go_on()
                if not self.stop_as_it_gives_up(first):
                    return False
            if name == "lost":
                partial.unlink()
            Path("other").write_bytes(OTHER)
            os.chmod("other", 0o755)
            other = os.stat("other").st_ino
            os.rename("other", "program")
            self.go_on()
            found = self.answer(5)
            if self.program() != other or Path("program").read_bytes() != OTHER:
                what = "is gone" if self.program() is None else "was replaced"
                raise ValueError(f"{where}: the other program {what}, and the session says {found}")
            if found == "ok":
                raise ValueError(f"{where}: it answers ok, and the program isn't its own")
            if (name == "full") != (LIMIT_SAID in Path("said").read_bytes()):
                raise ValueError(f"{where}: what it says of its limit is wrong")
            # Even the next edit, which asks for a program again, only says what is in its way.
            self.edit()
            found = self.answer()
            if found != "failed" or self.program() != other or REFUSED not in Path("said").read_bytes():
                raise ValueError(f"{where}: it answers the next edit with {found}, over the other program or without a reason")
            os.unlink("program")
            self.edit()
            if (found := self.answer()) != "ok":
                raise ValueError(f"{where}: once the other program is gone, it answers an edit with {found}")
            if (found := subprocess.run(["./program"], check=False).returncode) != self.number + 7:
                raise ValueError(f"{where}: the next program gives {found}, and not {self.number + 7}")
            print(f"{where}: the other program is still there")
            return True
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
            if not any(check.case(name) for _ in range(TRIES)):
                # Then this has shown nothing, so it must not pass.
                wrong.append(f"{name}: none of {TRIES} tries stopped the session where it has to be")
        except ValueError as error:
            wrong.append(str(error))
    print(f"it holds {check.before >> 20} MiB before it writes the program, and {check.during >> 20} then")
    sys.exit("\n".join(wrong) or None)


if __name__ == "__main__":
    main()
