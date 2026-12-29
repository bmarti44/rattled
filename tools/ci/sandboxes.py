# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A folder in memory where Bazel makes its sandboxes, for tests.py on a large machine.

A sandbox is a folder with a link for each input, often thousands. When 128 of them were made at once on one disk, as in run
52448762800, most steps waited for that instead of running. What a step writes also stays here until it ends, and then Bazel
copies it to the disk. The folder has a limit, since a machine without memory would lose all its jobs, and not only a step.

Test scratch files stay on disk. In run 52459549278 tests/programs/variants.sh filled a folder of 8 GiB in memory.
With --test_tmpdir it left 13,100 MiB on disk and the folder in memory reached only 2% (run 52472536460).
"""

import os
import subprocess
import threading
from pathlib import Path

FOLDER = Path("/mnt/sandboxes")
TESTS = Path.home() / "tests"  # a short path, since a socket's has at most 107 bytes
# The 128 largest proof outputs of run 52473874447 totalled 28.1 GiB. Leave room here for other outputs and the links.
GIB = 64
# The machine used 164 GiB in run 51956642262 before this change. Leave that and another 2 GiB for the runners.
OTHER_GIB = 166
EVERY = 0.5
FULL = "No space left on device"


def out_of_space(events):
    """A failed build may leave a very large log or none at all."""
    try:
        with events.open(encoding="utf-8", errors="replace") as lines:
            return any(FULL in line for line in lines)
    except OSError:
        return False


def for_machine():
    """Keep the regular sandboxes on disk on a machine that might need this memory for the build."""
    if os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") < (GIB + OTHER_GIB) * 2**30:
        return None
    return Sandboxes()


class Sandboxes:
    """Makes the folder, or takes the one that an earlier Bazel of this job left, and looks how full it is until `said`."""

    def __init__(self, folder=FOLDER):
        self.folder, self.done = folder, threading.Event()
        self.space, self.files, self.count = 0.0, 0.0, 0
        # While a build runs, Bazel has one thread that deletes the sandboxes of steps that have ended. In that run it was busy for
        # most of the first minutes. What it hasn't reached yet would fill this folder, so here each step deletes its own.
        self.options = (
            f"--sandbox_base={folder}",
            "--experimental_sandbox_async_tree_delete_idle_threads=0",
            f"--test_tmpdir={TESTS}",
        )
        if not folder.is_mount():
            subprocess.run(["sudo", "mkdir", "--parents", folder], check=True)
            how = f"size={GIB}g,mode=700,uid={os.getuid()},gid={os.getgid()}"
            subprocess.run(["sudo", "mount", "-t", "tmpfs", "-o", how, "sandboxes", folder], check=True)
        self.thread = threading.Thread(target=self.look_again, daemon=True)
        self.thread.start()

    def look_again(self):
        while not self.done.wait(EVERY):
            self.look()

    def look(self):
        try:
            now = os.statvfs(self.folder)
        except OSError:
            # A failed measurement must not hide Bazel's own error or stop later measurements.
            return
        if now.f_blocks:
            self.space = max(self.space, 1 - now.f_bavail / now.f_blocks)
        if now.f_files:
            self.files = max(self.files, 1 - now.f_favail / now.f_files)
            self.count = max(self.count, now.f_files - now.f_ffree)

    def said(self, is_red, events):
        """How full it was, and whether that may be why something is red. A look can miss a short moment, so Bazel's events count
        too."""
        self.done.set()
        self.thread.join()
        self.look()
        line = (
            f"The sandboxes in memory used up to {self.space:.0%} of {GIB} GiB and {self.count} files and links ({self.files:.0%})"
        )
        if is_red and (max(self.space, self.files) > 0.95 or out_of_space(events)):
            return [
                f"The sandboxes or the disk may have run out of space. {line}",
                "  Look in Bazel's log for which step failed and where it was writing",
            ]
        return [line]
