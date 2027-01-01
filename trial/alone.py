#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Does the first of three changes, T40, make a proof run on when it is alone? alone.py PAIR CRATE, on a disposable runner.

Twice a job that proved `resolve` and `proof_terms` with T40 alone was lost after an hour, without a log, where the others took
twenty minutes. Here each of four compilers proves one theorem alone: none of the changes, T40, T40 with T41, and all three. Each
second it writes what every process of a compiler takes, what the machine has left and how long work had to wait for memory. A
command is stopped if it takes three times as long as the first compiler's, or before it can take the machine down with it: if
memory, swap or the disk runs low, or if all work waits for memory for half a minute. Then the list of the modules that were done
by then says where it stood. alone.py takes one compiler at a time, so that the workflow can keep what it has before the next."""
import ctypes
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ARMS = ("none", "t40", "t40-t41", "all")
LABELS = {"resolve": "//compiler/resolve:resolve", "proof_terms": "//compiler/proving/proof-terms:proof_terms"}
SWAP = "/mnt/more-swap"  # tools/ci/make-room made it
COMMON = ["--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on", "--repo_contents_cache=", "--disk_cache=",
          "--remote_cache=", "--remote_executor=", "--lockfile_mode=error", "--incompatible_strict_action_env",
          "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly", "--//bazel:rattle=//:bootstrapped",
          "--noshow_loading_progress", "--noshow_progress", "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432"]
LOW = {"memory": 400 << 10, "swap": 18 << 20, "disk": 3 << 20}  # KiB: left of memory, used of swap, left of the disk
MEMORY = ("MemAvailable", "SwapFree", "SwapTotal", "MemTotal")
PROC = Path("/proc")


def processes():
    """Every process of a compiler, or of AnTT: its step and crate, age, processor ticks, resident and swapped KiB, major faults, threads"""
    found, up = [], float((PROC / "uptime").read_text().split()[0])
    for folder in PROC.glob("[0-9]*"):
        try:
            if (folder / "comm").read_bytes().strip() not in (b"rattle", b"antt"):
                continue
            words = (folder / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if "--output" in words:
                what = [words[1], words[words.index("--output") + 1].rpartition("/")[2]]
            elif Path(words[0]).name == "antt":
                what = ["antt", " ".join(words[1:])[-90:]]
            else:
                continue
            stat = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
            sizes = {k: int(v) for k, v in re.findall(r"(?m)^(VmRSS|VmSwap|VmHWM):\s+(\d+) kB$", (folder / "status").read_text(errors="replace"))}
            found.append([*what, int(folder.name),
                          round(up - int(stat[19]) / os.sysconf("SC_CLK_TCK"), 1), int(stat[11]) + int(stat[12]),
                          sizes.get("VmRSS", 0), sizes.get("VmSwap", 0), sizes.get("VmHWM", 0), int(stat[9]), int(stat[17])])
        except (OSError, ValueError, IndexError):
            continue  # It may end while it is read.
    return found


def machine():
    sizes = {s.split(":")[0]: int(s.split()[1]) for s in (PROC / "meminfo").read_text().splitlines()}
    sizes["disk"] = shutil.disk_usage("/").free >> 10
    waits = {}
    for kind in ("cpu", "memory", "io"):
        try:
            waits[kind] = int(re.findall(r"total=(\d+)", (PROC / "pressure" / kind).read_text())[-1])  # "full": all work waits
        except (OSError, TypeError):
            waits[kind] = None  # This kernel doesn't tell.
    return [*(sizes[k] for k in MEMORY), waits, sizes["disk"]]


def runs_low(now, before):
    """What runs low by the numbers of this second and those of half a minute ago, if anything"""
    free, swap, disk = now[0], now[2] - now[1], now[5]
    if free < LOW["memory"] and swap > LOW["swap"]:
        return f"{free >> 10} MiB of memory left and {swap >> 10} MiB in swap"
    if swap > 2 * LOW["swap"] or disk < LOW["disk"]:
        return f"{swap >> 10} MiB in swap, {disk >> 10} MiB left of the disk"
    if before and None not in (now[4]["memory"], before[4]["memory"]) and now[4]["memory"] - before[4]["memory"] > 20_000_000:
        return "all work waited for memory for 20 of the last 30 seconds"
    return None


def stays():
    """Keeps this script in memory and makes the kernel take a compiler before it or the runner"""
    subprocess.run(["sudo", "-n", "prlimit", "--memlock=unlimited:unlimited", "--pid", str(os.getpid())], check=True)
    if ctypes.CDLL(None, use_errno=True).mlockall(3):
        raise OSError(ctypes.get_errno(), "mlockall")


def first_to_go():
    Path("/proc/self/oom_score_adj").write_text("900")


def level():
    def root(*command):
        subprocess.run(["sudo", "-n", *command], check=True, stdout=subprocess.DEVNULL)
    root("swapoff", "-a")
    root("swapon", SWAP)
    os.sync()
    root("sh", "-c", "echo 3 > /proc/sys/vm/drop_caches; echo 1 > /proc/sys/vm/compact_memory")
    time.sleep(5)


def done_so_far(base, file):
    """The modules that the steps in Bazel's sandboxes have written, with their times, and the size of what each has in hand"""
    rows = []
    for path in (base / "sandbox").rglob("*.oantt"):
        try:
            it = path.stat()
            rows.append(f"{it.st_mtime:.1f}\t{it.st_size}\t{str(path).partition('/bin/')[2]}")
        except OSError:
            continue
    file.write_text("\n".join(sorted(rows)) + "\n")
    return len(rows)


def stop(child):
    for number, patience in ((signal.SIGTERM, 60), (signal.SIGKILL, 10)):
        try:
            os.killpg(child.pid, number)
            child.wait(timeout=patience)
            return
        except ProcessLookupError:
            return
        except subprocess.TimeoutExpired:
            continue


def build(pair, out, arm, tag, label, limit, group):
    """The seconds that the command took, or None if it was stopped. Its exit status has to be 0 otherwise."""
    folder, base = out / arm / tag, pair / ("base-" + arm)
    folder.mkdir(parents=True)
    command = ["bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}", "build", *COMMON, f"--profile={folder / 'profile.gz'}",
               f"--output_groups={group}", label]
    print(time.strftime("%H:%M:%S"), arm, tag, label, f"at most {limit:.0f} s", flush=True)
    began, told = time.monotonic(), 0.0
    with (folder / "bazel.log").open("xb") as stream, (folder / "each-second.jsonl").open("x") as seconds:
        child = subprocess.Popen(command, cwd=pair / arm / "rattle", stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
                                 preexec_fn=first_to_go)
        last = []
        while True:
            try:
                code = child.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                at, now, all_of_them = round(time.monotonic() - began, 1), machine(), processes()
                seconds.write(json.dumps([at, now, all_of_them]) + "\n")
                seconds.flush()
                if at - told >= 30:
                    told = at
                    free, swap = now[0] // 1024, (now[2] - now[1]) // 1024
                    print(f"  {at:6.0f} s, {free} MiB free, {swap} MiB in swap:", *(f"{p[0]} {p[1]} {p[4] / 100:.0f} s of processor, {p[5] // 1024}+{p[6] // 1024} MiB"
                                                                                       for p in all_of_them), sep="  ", flush=True)
                last = [*last[-29:], now]
                why = runs_low(now, last[0] if len(last) == 30 else None) or (at > limit and "its time is up")
                if why:
                    print("  stopped:", why, flush=True)
                    (folder / "stopped").write_text(f"{at} s: {why}\n")
                    print("  modules written by then:", done_so_far(base, folder / "done-so-far.tsv"), flush=True)
                    stop(child)
                    return None
    took = round(time.monotonic() - began, 1)
    print(f"  {took} s, exit {code}", flush=True)
    if code:
        print("\n".join(s[:300] for s in (folder / "bazel.log").read_text(errors="replace").splitlines() if not s.startswith("proof-"))[-4000:], flush=True)
        raise ValueError(("exit", code, arm, tag))
    return took


def main():
    pair, crate, arm = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("GITHUB_REPOSITORY") != "bmarti44/rattled":
        sys.exit("only on a disposable runner of this repository")
    out, label, file = Path("times").resolve(), LABELS[crate], Path("times/result.json").resolve()
    result = json.loads(file.read_text()) if file.exists() else {}
    if arm != ARMS[len(result)]:
        sys.exit(f"{arm} isn't the next of {ARMS}")
    stays()
    first, row = result.get("none", {}), {}
    try:
        row["warm"] = build(pair, out, arm, "warm", label + ".tests", 3 * (first.get("warm") or 800), "own_proofs")
        if row["warm"] is not None:
            level()
            row["theorem"] = build(pair, out, arm, "theorem", label, 3 * (first.get("theorem") or 1000), "own_proofs")
    except ValueError as error:
        row["failed"] = str(error)
    result[arm] = row
    file.write_text(json.dumps(result, indent=1) + "\n")
    base = pair / ("base-" + arm)
    for folder, _, _ in os.walk(base):
        os.chmod(folder, 0o700)
    shutil.rmtree(base)
    print(json.dumps(result, indent=1))
    return "failed" in row or None in row.values() or "theorem" not in row


if __name__ == "__main__":
    sys.exit(main())
