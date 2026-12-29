# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""A folder in memory where Bazel makes its sandboxes, for tests.py on a large machine.

A sandbox is a folder with a link for each input, often thousands. When 128 of them were made at once on one disk, as in run
52448762800, most steps waited for that instead of running. What a step writes also stays here until it ends, and then Bazel
copies it to the disk. The folder has a limit, since a machine without memory would lose all its jobs, and not only a step.

What the tests write goes to a disk as before, since that can be more than a machine has memory for: in run 52459549278
tests/programs/variants.sh alone wrote more than 7 GiB.
"""

import os
import subprocess
import threading
from pathlib import Path

FOLDER = Path("/mnt/sandboxes")
TESTS = Path.home() / "tests"  # a short path, since a socket's has at most 107 bytes
# In that run the machine used 113 of 256 GiB without this. The 128 largest files that proofs wrote have 30 GB together.
GIB = 8
EVERY = 0.5
FULL = "No space left on device"


class Sandboxes:
    """Makes the folder, or takes the one that an earlier Bazel of this job left, and looks how full it is until `said`."""

    def __init__(self, folder=FOLDER):
        self.folder, self.done, self.most, self.files = folder, threading.Event(), 0.0, 0
        # While a build runs, Bazel has one thread that deletes the sandboxes of steps that have ended. In that run it was busy for
        # most of the first minutes. What it hasn't reached yet would fill this folder, so here each step deletes its own.
        self.options = (f"--sandbox_base={folder}", "--experimental_sandbox_async_tree_delete_idle_threads=0")
        self.options += (f"--test_tmpdir={TESTS}",)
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
        now = os.statvfs(self.folder)
        self.most = max(self.most, 1 - now.f_bavail / now.f_blocks, 1 - now.f_favail / now.f_files)
        self.files = max(self.files, now.f_files - now.f_ffree)
        used = (now.f_blocks - now.f_bavail) * now.f_frsize / 2**20
        if used > getattr(self, "told", 300) * 1.25:
            self.told = used
            du = subprocess.run(f"du -m -x -d 5 {self.folder} 2>/dev/null | sort -rn | head -12; find {self.folder} -type f -size +100M -printf '%s %p\\n' 2>/dev/null | sort -rn | head -12", shell=True, capture_output=True, text=True).stdout
            print(f"FULLER {used:.0f} MiB\n{du}END", flush=True)

    def said(self, is_red, events):
        """How full it was, and whether that may be why something is red. A look can miss a short moment, so Bazel's events count
        too."""
        self.done.set()
        self.thread.join()
        print("LEFT BY TESTS", subprocess.run(f"du -sm {TESTS}; du -m -d1 {TESTS} | sort -rn | head -5", shell=True, capture_output=True, text=True).stdout)
        line = f"The sandboxes in memory took {self.most:.0%} of {GIB} GiB at most, and {self.files} files and links"
        if is_red and (self.most > 0.95 or FULL in events.read_text(encoding="utf-8", errors="replace")):
            return [
                f"error: the sandboxes' folder in memory, or the disk, was full, which may be all that is wrong. {line}",
                "  Raise GIB in tools/ci/sandboxes.py if the machine has the memory, and run it again",
            ]
        return [line]
