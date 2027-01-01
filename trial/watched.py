# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One theorem for each Bazel command, watched: what it took, and what it wrote. Nearly all of this is from trial/sizes.py of the
trial of larger parts (9fcc136e67)."""
import ctypes
import gzip
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

SWAP = "/mnt/more-swap"  # tools/ci/make-room made it
COMMON = ["--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=on", "--repo_contents_cache=", "--disk_cache=",
          "--remote_cache=", "--remote_executor=", "--lockfile_mode=error", "--incompatible_strict_action_env",
          "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly", "--//bazel:rattle=//:bootstrapped",
          "--noshow_loading_progress", "--noshow_progress", "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432"]
STEPS = ("contracts", "theorem", "tests.theorem", "typing")
FILES = ("contracts", "contracts.below", "contracts.layouts", "contracts.records", "theorem", "tests.theorem", "typing")
PROC = Path("/proc")


def need(ok, message):
    if not ok:
        raise ValueError(message)


# ---- One command

def machine():
    sizes = {s.split(":")[0]: int(s.split()[1]) for s in (PROC / "meminfo").read_text().splitlines()}
    return dict({k: sizes[k] for k in ("MemTotal", "MemAvailable", "SwapTotal", "SwapFree")}, disk=shutil.disk_usage("/").free >> 10)


def theorem_process(crate):
    """Age, processor ticks, resident, swapped and highest resident KiB of the process that checks this crate's theorem"""
    for folder in PROC.glob("[0-9]*"):
        try:
            if (folder / "comm").read_bytes().strip() != b"rattle":
                continue
            words = (folder / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if words[1] != "theorem" or not words[words.index("--output") + 1].endswith(f"/{crate}.theorem"):
                continue
            stat = (folder / "stat").read_text().rsplit(") ", 1)[1].split()
            sizes = {k: int(v) for k, v in re.findall(r"(?m)^(VmRSS|VmSwap|VmHWM):\s+(\d+) kB$", (folder / "status").read_text(errors="replace"))}
            age = float((PROC / "uptime").read_text().split()[0]) - int(stat[19]) / os.sysconf("SC_CLK_TCK")
            return [round(age, 1), int(stat[11]) + int(stat[12]), sizes["VmRSS"], sizes["VmSwap"], sizes["VmHWM"]]
        except (OSError, ValueError, IndexError, KeyError):
            continue  # It may end while it is read.
    return None


def stays():
    """Keeps this script in memory. The kernel takes a compiler before it or the runner."""
    subprocess.run(["sudo", "-n", "prlimit", "--memlock=unlimited:unlimited", "--pid", str(os.getpid())], check=True)
    if ctypes.CDLL(None, use_errno=True).mlockall(3):
        raise OSError(ctypes.get_errno(), "mlockall")


def first_to_go():
    Path("/proc/self/oom_score_adj").write_text("900")


def level():
    """Each measured run starts alike: nothing in swap and no page cache."""
    def root(*command):
        subprocess.run(["sudo", "-n", *command], check=True, stdout=subprocess.DEVNULL)
    root("swapoff", "-a")
    root("swapon", SWAP)
    os.sync()
    root("sh", "-c", "echo 3 > /proc/sys/vm/drop_caches; echo 1 > /proc/sys/vm/compact_memory")
    time.sleep(5)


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


def build(pair, folder, arm, label, deadline):
    """Runs one Bazel command, and writes once a second what the machine has left and what the theorem's process takes."""
    folder.mkdir()
    command = ["bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={pair / ('base-' + arm)}", "build", *COMMON,
               f"--profile={folder / 'profile.gz'}", "--output_groups=own_proofs", label]
    crate, began = label.rpartition(":")[2], time.monotonic()
    with (folder / "bazel.log").open("xb") as stream, (folder / "each-second.jsonl").open("x") as seconds:
        child = subprocess.Popen(command, cwd=pair / arm / "rattle", stdout=stream, stderr=subprocess.STDOUT, start_new_session=True,
                                 preexec_fn=first_to_go)
        while True:
            try:
                code = child.wait(timeout=1)
                break
            except subprocess.TimeoutExpired:
                seconds.write(json.dumps([round(time.monotonic() - began, 1), machine(), theorem_process(crate)]) + "\n")
                seconds.flush()
                if time.monotonic() > deadline:
                    stop(child)
                    raise ValueError("stopped, since the time for all runs is over") from None
    if code:
        rows = (folder / "bazel.log").read_text(errors="replace").splitlines()
        print("\n".join(s[:300] for s in rows if "-time-v1" not in s and "-family-v1" not in s)[-4000:], flush=True)
    need(code == 0, ("exit", code))


# ---- What it wrote

def stem(label):
    return label[2:].replace(":", "/")


def remove(tree):
    """Bazel leaves folders that can't be written to."""
    for folder, _, _ in os.walk(tree):
        os.chmod(folder, 0o700)
    shutil.rmtree(tree)


def evict(root, label, retired):
    """Takes away all that an earlier run left for this crate, so that Bazel has to make it again."""
    retired.mkdir()
    for suffix in FILES + tuple(step + ".cache" for step in STEPS):
        path = root / (stem(label) + "." + suffix)
        need(not path.is_symlink(), "linked output")
        if path.exists():
            if path.is_dir():
                path.chmod(0o700)
            path.rename(retired / path.name)
    remove(retired)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def outputs(root, label):
    found = {suffix: digest(root / (stem(label) + "." + suffix)) for suffix in FILES}
    cache = root / (stem(label) + ".theorem.cache")
    found.update({str(path.relative_to(cache)): digest(path) for path in cache.rglob("*") if path.is_file()})
    need(len(found) > len(FILES) + 100, "hardly any checked modules")
    return found


# ---- What it took

def theorem_times(trace, label):
    """The seconds of each theorem step that Bazel ran itself, in the order in which they began"""
    steps = [e for e in trace if e.get("cat") == "action processing" and e.get("name", "").startswith("Checking the theorem of ")]
    runs = [e for e in trace if e.get("name") == "subprocess.run" and e.get("ph") == "X"]
    found = []
    for step in sorted(steps, key=lambda e: e["ts"]):
        own = [e["dur"] for e in runs if (e["pid"], e["tid"]) == (step["pid"], step["tid"])
               and step["ts"] <= e["ts"] and e["ts"] + e["dur"] <= step["ts"] + step["dur"]]
        need(len(own) == 1, ("not run, or more than once", step["name"]))
        found.append((step["name"].removeprefix("Checking the theorem of "), own[0] / 1e6))
    need([name for name, _ in found if not name.endswith(".tests")] == [label], ("other theorems ran", found))
    return dict(found)[label]


def families(log, crate):
    """Each family's seconds and steps of the elaborator and the kernel, from the one block of this crate"""
    blocks, pid = [], None
    for line in log.splitlines():
        words = line.split()
        if words[:1] != ["proof-family-v1"]:
            continue
        if words[2] == "begin":
            pid = words[1] if words[3] == crate else None
            if pid:
                blocks.append({})
        elif words[1] == pid and words[2] != "end":
            row = [int(word) for word in words[3:]]
            blocks[-1][words[2]] = dict(count=row[0], elab_s=row[2] / 1e6, kernel_s=row[3] / 1e6, elab_steps=row[6], kernel_steps=row[7])
    need(len(blocks) == 1 and "needs.callee" in blocks[0], ("blocks of this crate", len(blocks)))
    return blocks[0]


def own_block(log, label):
    """What the theorem step of this crate printed, and no other step"""
    title = f"Checking the theorem of {label}:\n"
    blocks = [block for block in re.split(r"(?m)^INFO: From ", log) if block.startswith(title)]
    need(len(blocks) == 1, ("blocks of the theorem step", len(blocks)))
    return blocks[0]


def measured(folder, label):
    crate, log = label.rpartition(":")[2], own_block((folder / "bazel.log").read_text(errors="replace"), label)
    with gzip.open(folder / "profile.gz") as stream:
        command_s = theorem_times(json.load(stream)["traceEvents"], label)
    rows = families(log, crate)
    check = re.findall(r"(?m)^antt-time-v1 \d+ check (\d+) (\d+) ", log)
    need(len(check) == 1 and check[0][0] == "4", ("checks", check))
    seconds = [json.loads(line) for line in (folder / "each-second.jsonl").read_text().splitlines()]
    own = [row[2] for row in seconds if row[2]]
    need(len(own) > command_s / 2, "the process was seen too rarely")
    return dict(
        command_s=command_s, check_s=int(check[0][1]) / 1e6, families=rows,
        elab_steps=sum(row["elab_steps"] for row in rows.values()), kernel_steps=sum(row["kernel_steps"] for row in rows.values()),
        peak_mib=max(max(row[4], row[2] + row[3]) for row in own) / 1024, processor_s=own[-1][1] / os.sysconf("SC_CLK_TCK"),
        least_free_mib=min(row[1]["MemAvailable"] for row in seconds) / 1024,
        most_swap_mib=max(row[1]["SwapTotal"] - row[1]["SwapFree"] for row in seconds) / 1024)


# ---- What that says

def judge(a1, x1, x2, a2):
    pairs, noise = (a1 - x1, a2 - x2), max(abs(a1 - a2), abs(x1 - x2))
    less = min(pairs) > noise
    return dict(saved=[round(it, 4) for it in pairs], equal_runs_differ=round(noise, 4),
                says="less" if less else "more" if max(pairs) < -noise else "not resolved")


def different(a, b):
    return sorted(name for name in a.keys() | b.keys() if a.get(name) != b.get(name))
