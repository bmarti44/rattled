#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Check that an edit gets one answer if it comes while a session takes over from the process that gave the first answer.

That process says something first, from the cache on the disk. Once the session has compiled everything, it puts its own
program in place, and says nothing if its answer is the same. Before that it asks whether the process's answer is still
about the text that is there, and then looks at all files itself. An edit in the middle of either look has to get one
answer, about the text after it. This stops the session in each of them, edits a file that the look has passed or one that is
still to come, and lets it go on.

The question goes by the paths, and the session's own look by the order of the crates. Here these are opposite, and with one
thread nothing else reads. So two files read one after the other tell which look this is, however late we see them. After
the takeover there is only one look by paths. Each look reads each file as long as they count as young, and that takes a
while, since they have long comments.

Check also that a slow look costs an edit no more than the pause that is meant to follow it. This stops a session in a look
for longer than a look may count, and edits a file that the look has passed. Then the session gets very little time, as on
a busy machine, so each of the short sleeps that make up its pause takes long. Only by the clock can it end in time."""

import contextlib
import ctypes
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

COUNT = 8  # files with a long comment
TRIES = 20  # to stop in one place. The first is enough unless the machine is very busy
# WATCH_LONGEST_LOOK_MILLISECONDS of the crate `limits`, and that times WATCH_PAUSE_PER_LOOK, in seconds.
LONGEST_LOOK, LONGEST_PAUSE = 1, 8
HEAD = "#![allow(unproved_code)]\n"
LONG = [f"m{number}" for number in range(COUNT, 0, -1)]  # in the order of the crates


def number_of(path):
    name = os.path.basename(path)
    return int(name[1]) if name.startswith("m") and name.endswith(".rt") else None


if sys.platform == "darwin":
    # PROC_PIDLISTFDS, PROC_PIDFDVNODEPATHINFO and PROX_FDTYPE_VNODE, and where the path is in what the second gives.
    LIST, PATH, VNODE, START = 1, 2, 1, 176
    system, listed, info = ctypes.CDLL(None), (ctypes.c_uint32 * 2000)(), ctypes.create_string_buffer(1200)

    def open_files(process):
        size = system.proc_pidinfo(process, LIST, ctypes.c_uint64(0), listed, ctypes.sizeof(listed))
        for at in range(0, max(size, 0) // 4, 2):
            if listed[at + 1] == VNODE and system.proc_pidfdinfo(process, listed[at], PATH, info, len(info)) == len(info):
                yield info.raw[START:].split(b"\0", 1)[0].decode()
else:

    def open_files(process):
        for it in os.listdir(f"/proc/{process}/fd"):
            with contextlib.suppress(FileNotFoundError):
                yield os.readlink(f"/proc/{process}/fd/{it}")


def reads(process):
    """The number of the long file that it reads just now."""
    return next((number for it in open_files(process) if (number := number_of(it)) is not None), None)


class Check:
    def __init__(self, work, compiler, core):
        work.mkdir(parents=True)
        os.chdir(work)
        self.env = {**os.environ, "HOME": str(work)}
        for key in ("XDG_CACHE_HOME", "XDG_STATE_HOME"):
            self.env.pop(key, None)
        self.command = [compiler, "build", "--unproved", "--threads", "1", "--disk-cache=on", "--crate-name", "app"]
        self.words = ["--output", "program", f"core={core}.rti", "z=z.rt,core", *(f"{it}={it}.rt,core" for it in LONG)]
        self.words.append(",".join(["app=a.rt", "core", "z", *LONG]))
        for it in LONG:
            self.put(f"{it}.rt", f"pub fn {it}() {{}}\n" + ("//" + "x" * 1021 + "\n") * 1024)
        self.first, self.last = 0, 0

    def put(self, name, text):
        """In one step, so the session never sees half of an edit."""
        Path("next").write_text(HEAD + text)
        os.rename("next", name)

    def edit(self, name, mistake=""):
        if name == "z.rt":
            self.first = (self.first + 1) % 50
            self.put(name, f"pub fn z() -> u8 {{ {self.first} {mistake}}}\n")
        else:
            self.last = (self.last + 1) % 50
            self.put(name, f"fn main() -> u8 {{ z::z() + {self.last} {mistake}}}\n")

    def answer(self, limit):
        ready = select.select([self.session.stdout], [], [], limit)[0]
        return self.session.stdout.readline().decode().strip() if ready else None

    def program(self):
        try:
            return os.stat("program").st_ino
        except FileNotFoundError:
            return None

    def stop_in(self, is_question):
        """Stops the session in the middle of that look. Gives the files that were read, or nothing if it came too late."""
        first, seen, mode = self.program(), [], 0o600
        young, end = 0, time.monotonic() + 60
        # Give the files new times until the session puts its own program in place.
        while self.program() in (None, first):
            now = time.monotonic()
            if now > end:
                raise ValueError("the session never took over")
            if now - young > 1:
                mode ^= 0o100
                for it in LONG:
                    os.chmod(f"{it}.rt", mode)
                young = now
        end = time.monotonic() + 2
        while time.monotonic() < end:
            number = reads(self.session.pid)
            if number is None or seen[-1:] == [number]:
                continue
            seen.append(number)
            if len(seen) == 1 or (seen[-1] > seen[-2]) != is_question or number in (1, COUNT):
                continue
            self.session.send_signal(signal.SIGSTOP)
            time.sleep(0.005)
            # It can have come further, but not into another look: that would go the other way, or begin again.
            number = reads(self.session.pid)
            if number is not None and (number >= seen[-1] if is_question else number <= seen[-1]):
                return seen
            self.session.send_signal(signal.SIGCONT)
        return None

    def edit_in(self, is_question, has_passed, mistake):
        """Gives whether the session was stopped there."""
        # By paths a.rt is the first and z.rt the last. By crates it's the other way round.
        name = "a.rt" if is_question == has_passed else "z.rt"
        subprocess.run([*self.command, *self.words], env=self.env, check=True, stderr=subprocess.DEVNULL)
        self.session = subprocess.Popen(
            [*self.command, "--watch", *self.words],
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        try:
            if (found := self.answer(60)) != "ok":
                raise ValueError(f"its first answer is {found}")
            seen = self.stop_in(is_question)
            if seen is None:
                return False
            self.edit(name, mistake)
            self.session.send_signal(signal.SIGCONT)
            where = f"edit of {name}{' with a mistake' if mistake else ''}, after it read {seen}"
            expected = "failed" if mistake else "ok"
            if (found := self.answer(60)) != expected:
                raise ValueError(f"{where}: it answers {found}, and not {expected}")
            # An answer about the text before the edit comes with the program of that text, or with none.
            if mistake and self.program() is not None:
                raise ValueError(f"{where}: the mistake left a program")
            if not mistake and (found := self.runs()) != self.first + self.last:
                raise ValueError(f"{where}: its program gives {found}, and not {self.first + self.last}")
            if (found := self.answer(1)) is not None:
                raise ValueError(f"{where}: it answers a second time, with {found}")
            print(where)
            return True
        finally:
            self.session.kill()
            self.session.wait()
            if mistake:
                self.edit(name)

    def stop_in_wait(self):
        """Stops the session while it reads a long file, as it does in a look."""
        mode, young, end = 0o600, 0, time.monotonic() + 60
        while (now := time.monotonic()) < end:
            if now - young > 1:
                mode ^= 0o100
                for it in LONG:
                    os.chmod(f"{it}.rt", mode)
                young = now
            if reads(self.session.pid) is not None:
                self.session.send_signal(signal.SIGSTOP)
                time.sleep(0.005)
                if reads(self.session.pid) is not None:
                    return
                self.session.send_signal(signal.SIGCONT)
        raise ValueError("the session never looked at its files")

    def pause(self, name, options):
        """Gives how many seconds the pause after a slow look took, or nothing if that look noticed the edit."""
        self.session = subprocess.Popen(
            [*self.command[:-3], *options, *self.command[-2:], "--watch", *self.words],
            env=self.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            bufsize=0,
        )
        try:
            if (found := self.answer(60)) != "ok":
                raise ValueError(f"its first answer is {found}")
            self.stop_in_wait()
            self.edit(name)
            time.sleep(1.5 * LONGEST_LOOK)
            self.session.send_signal(signal.SIGCONT)
            last = time.monotonic()
            # Let it finish this look. The next one reads the long files once more, since they were too young for this one.
            while (now := time.monotonic()) - last < 0.3:
                if reads(self.session.pid) is not None:
                    last = now
            found, took, is_over = None, 0, False
            while not is_over:
                self.session.send_signal(signal.SIGCONT)
                # Shortly before the pause has to be over, the session gets all the time that it wants, so this can't miss the
                # next look. If the session counted its sleeps, it would still have over 1700 of 4 ms to go.
                if took < LONGEST_PAUSE - 0.5:
                    time.sleep(0.001)
                    self.session.send_signal(signal.SIGSTOP)
                    time.sleep(0.05)
                elif took > LONGEST_PAUSE + 4:
                    raise ValueError(f"with {options}, it has not looked again {took:.1f} s after a slow look")
                found, is_reading = self.answer(0), reads(self.session.pid) is not None
                took, is_over = time.monotonic() - last, found is not None or is_reading
            self.session.send_signal(signal.SIGCONT)
            if (found := found or self.answer(60)) != "ok" or self.runs() != self.first + self.last:
                raise ValueError(f"with {options}, an edit after a slow look gets {found}, and its program {self.runs()}")
            if took < 0.9 * LONGEST_PAUSE:
                return None
            print(f"with {options}, it looks again {took:.1f} s after a slow look")
            return took
        finally:
            self.session.kill()
            self.session.wait()

    def runs(self):
        if self.program() is None:
            return "nothing, since there is none"
        return subprocess.run(["./program"], check=False).returncode


def main():
    core = Path(__file__).absolute().parents[2] / "library/core/core"
    check = Check(Path(sys.argv[1]).absolute() / "takeover", Path(os.environ["RATTLE"]).absolute(), core)
    check.edit("z.rt")
    check.edit("a.rt")
    for mistake in ("", "+ "):
        for is_question in (True, False):
            for has_passed in (True, False):
                if not any(check.edit_in(is_question, has_passed, mistake) for _ in range(TRIES)):
                    # Then this has shown nothing, so it must not pass.
                    look = "the question" if is_question else "its look"
                    raise ValueError(f"none of {TRIES} tries stopped the session in the middle of {look}")
    # A session with a build of its own looks crate by crate. One that is past its limit of memory goes by the paths.
    for name, options in (("z.rt", ["--disk-cache=off"]), ("a.rt", ["--disk-cache=off", "--session-memory=1"])):
        if not any(check.pause(name, options) for _ in range(5)):
            raise ValueError(f"with {options}, no pause after a slow look was as long as it is meant to be")


if __name__ == "__main__":
    main()
