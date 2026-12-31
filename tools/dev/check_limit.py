#!/usr/bin/env python3
"""Run measure.py with a real Bazel and a real scope of systemd's, and see that Bazel's steps get the limit on memory.

Bazel's steps belong to its server, which stays where it was first started. So this starts one outside, as a step of a job may, and
asks a step of Bazel's where it runs. Needs Linux with systemd and sudo without a password, as on GitHub's machines.
"""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pinned

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import measure  # noqa: E402

RULE = """
def _where_impl(ctx):
    output = ctx.actions.declare_file(ctx.label.name)
    ctx.actions.run_shell(command = "cat /proc/self/cgroup > $1", arguments = [output.path], outputs = [output])
    return [DefaultInfo(files = depset([output]))]

where = rule(implementation = _where_impl)
"""
STEPS = ["first", "second", "third"]
# measure.py as a job starts it, but it waits only 5 seconds for a server that doesn't end.
MEASURE = f"import sys; sys.path.insert(0, {str(ROOT / 'tools/ci')!r}); import measure; measure.ENDS = 5; measure.main()"


class Workspace:
    def __init__(self, top):
        self.top = top
        (top / "bin").mkdir()
        (top / "bin/bazelisk").symlink_to(pinned.path("bazelisk"))
        os.environ["PATH"] = f"{top / 'bin'}:{os.environ['PATH']}"
        (top / ".bazelversion").write_bytes((ROOT / "rattle/.bazelversion").read_bytes())
        (top / "MODULE.bazel").touch()
        (top / "where.bzl").write_text(RULE)
        (top / "BUILD.bazel").write_text('load("where.bzl", "where")\n' + "".join(f'where(name = "{it}")\n' for it in STEPS))

    def servers(self):
        """The number and control group of each server for this folder."""
        found = {}
        for process in Path("/proc").glob("[0-9]*"):
            try:
                words = (process / "cmdline").read_text(errors="replace").split("\0")
                if words[0].startswith("bazel(") and f"--workspace_directory={self.top}" in words:
                    found[int(process.name)] = (process / "cgroup").read_text().strip().removeprefix("0::")
            except OSError:
                continue  # it has ended
        return found

    def server(self):
        [[number, group]] = self.servers().items()
        return number, group

    def bazel(self, *words):
        began = time.monotonic()
        subprocess.run(["bazelisk", *words], cwd=self.top, check=True, stdout=subprocess.DEVNULL)
        return time.monotonic() - began

    def measure(self, name, *command):
        ran = subprocess.run(
            [sys.executable, "-c", MEASURE, name, *command],
            cwd=self.top,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        print(
            "".join(f"    {line}\n" for line in ran.stdout.splitlines() if "[measure] " in line or "error: " in line),
            end="",
            flush=True,
        )
        return ran.returncode, ran.stdout

    def step(self, name):
        """Where a step of Bazel's ran, by its own word."""
        return (self.top / "bazel-bin" / name).read_text().strip().removeprefix("0::")


def require(holds, what):
    if not holds:
        sys.exit(f"error: {what}")
    print(what, flush=True)


def main():
    for file in ("/proc/self/cgroup", "/sys/fs/cgroup/system.slice/cgroup.subtree_control"):
        print(file, Path(file).read_text().split())
    with tempfile.TemporaryDirectory(dir=os.environ.get("RUNNER_TEMP")) as folder:
        it = Workspace(Path(folder).resolve())
        os.environ.setdefault("RUNNER_TEMP", str(it.top))
        try:
            check(it)
        finally:
            for number in it.servers():
                os.kill(number, signal.SIGKILL)
            subprocess.run(["chmod", "-R", "u+w", folder])


def check(it):
    limit = measure.allowed_kib()
    status, _ = it.measure("nothing", "true")
    require(not status and not it.servers(), "a command without Bazel passes, and nobody started a server to end it")

    it.bazel("info", "output_base")
    outside, group = it.server()
    require(measure.limit_kib(group) is None, f"a server that a step starts by itself has no limit, in {group}")
    status, said = it.measure("one", "bazelisk", "build", "--noshow_progress", "//:first")
    inside, group = it.server()
    require(not status and outside != inside, "measure.py had it end, and the command's Bazel started another")
    require(group == it.step("first") and "/rattled-one-" in group, f"the server and its step run in {group}")
    require(measure.limit_kib(group) == limit, f"with {limit} KiB of memory, all but {measure.LEFT_GIB} GiB")
    require(f"runs in {group}, with at most " in said, "the log says so")
    require(json.loads((it.top / "one.json").read_text())["bazel_servers"], "and so does one.json")
    for file in ("cpu.weight", "cgroup.controllers", "memory.swap.max", "memory.peak", "io.weight"):
        place = Path("/sys/fs/cgroup" + group, file)
        print("   ", file, place.read_text().split() if place.exists() else "isn't there")
    for place in [Path("/sys/fs/cgroup" + measure_group("self")), *Path("/sys/fs/cgroup" + group).parents]:
        if (place / "memory.max").exists():
            print(
                "   ",
                place,
                {
                    name: (place / name).read_text().split()
                    for name in ("cpu.weight", "memory.current", "cgroup.subtree_control")
                    if (place / name).exists()
                },
            )

    status, said = it.measure("two", "bazelisk", "build", "--noshow_progress", "//:second")
    require(
        not status and it.server() == (inside, group) and it.step("second") == group,
        "the next command keeps that server, with its limit",
    )
    require(f"runs in {group}, with at most " in said, "the log says so again")

    os.kill(inside, signal.SIGSTOP)
    require(it.servers(), "a server inside that doesn't answer is nobody's business")
    status, _ = it.measure("three", "true")
    require(not status and inside in it.servers(), "so a command without Bazel passes beside it")
    os.kill(inside, signal.SIGCONT)
    print(
        f"    the end of a server took {it.bazel('shutdown'):.1f} seconds, the start of one {it.bazel('info', 'output_base'):.1f}"
    )

    outside, _ = it.server()
    os.kill(outside, signal.SIGSTOP)
    status, said = it.measure("four", "touch", "began")
    os.kill(outside, signal.SIGCONT)
    require(status and "didn't end within 5 seconds" in said, "measure.py fails if a server outside doesn't end")
    require(not (it.top / "began").exists(), "and doesn't start the command")
    it.bazel("shutdown")

    command = [sys.executable, "-c", MEASURE, "five", "sleep", "300"]
    began = time.monotonic()
    running = subprocess.Popen(command, cwd=it.top, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    time.sleep(3)
    it.bazel("info", "output_base")
    said, _ = running.communicate(timeout=120)
    took = time.monotonic() - began
    require(
        running.returncode and "So the command was stopped" in said and took < 60,
        f"a server that starts outside later stops the command, after {took:.0f} seconds",
    )
    require(json.loads((it.top / "five.json").read_text())["exit_status"], "and five.json has no pass")


def measure_group(process):
    return Path("/proc", process, "cgroup").read_text().strip().removeprefix("0::")


if __name__ == "__main__":
    main()
