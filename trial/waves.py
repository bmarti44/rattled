# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Only for a trial. The compiler's test of itself alone on a machine, with a program that checks one crate after another and with
one that checks side by side those that don't need each other. Each has its own source to compile. Both also make the MIR of the same
sources, which has to be the same, and both have to print the same errors. Last comes the new one's theorem, and that of one that
could panic, which has to be refused."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATTLE = ROOT / "rattle"
sys.path.insert(0, str(ROOT / "tools/ci"))
import kept_proofs
import tests

FOLDER, NAME = "compiler/cli/verified/tests", "compiles_itself_test_early"
TICKS = os.sysconf("SC_CLK_TCK")
ARMS = ROOT / "arms"
NAMES = {"side": "side by side", "turn": "one after another"}
FRONT = RATTLE / "compiler/cli/verified/src/front.rt"
PLANTED = (
    "|it| check(it, ",
    "|it| check(&listed[it.index + 1], ",
)  # an index that nothing bounds
bad, runs = [], []
env = {name: value for name, value in os.environ.items() if name != "GH_TOKEN"}


def watch(seen, totals, ended):
    """Each half second: every process of the compiler or of what it compiled, and what they hold together."""
    while not ended.wait(0.5):
        now, held = time.monotonic(), 0
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                words = (folder / "cmdline").read_bytes().decode().split("\0")
                if os.path.basename(words[0]) not in ("next", f"{NAME}.early") or words[
                    1:2
                ] not in (["mir"], ["compile"]):
                    continue
                kib = dict(
                    re.findall(
                        r"(Vm(?:HWM|RSS)):\s+(\d+)", (folder / "status").read_text()
                    )
                )
                used = (folder / "stat").read_text().rpartition(")")[2].split()[11:13]
                held += int(kib["VmRSS"]) / 1024
            except (OSError, KeyError, UnicodeDecodeError):
                continue
            what = "its result" if words[0].endswith("next") else "the program"
            what += (
                " makes the MIR"
                if words[1] == "mir"
                else f" compiles {' '.join(words[5:-1])}"
            )
            level = Path(words[0]).parent.name if words[0].endswith("next") else ""
            its = seen.setdefault(
                folder.name, {"what": what, "folder": level, "from": now}
            )
            its |= {
                "to": now,
                "processor_s": sum(map(int, used)) / TICKS,
                "mib": int(kib["VmHWM"]) / 1024,
            }
        free = (
            int(
                re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[
                    1
                ]
            )
            / 1024
        )
        totals.append((now, held, free))


def busy():
    """The processor seconds of everything on this machine."""
    user, nice, system, _, _, irq, softirq, steal = map(
        int, Path("/proc/stat").read_text().split("\n")[0].split()[1:9]
    )
    return (user + nice + system + irq + softirq) / TICKS, steal / TICKS


def script(which, source, folder):
    """A test's script for that program, as Bazel would write it."""
    text = (ROOT / f"trial/{source}.sh").read_text(encoding="utf-8")
    for name, ending in {
        "crates": "crates",
        "paths": "paths",
        "program": "early",
    }.items():
        assert (
            f"{{{name}}}" in text
            and (ARMS / which / FOLDER / f"{NAME}.{ending}").exists()
        ), name
        text = text.replace(f"{{{name}}}", f"{FOLDER}/{NAME}.{ending}")
    file = Path(folder, "script.sh")
    file.write_text(text, encoding="utf-8")
    file.chmod(0o755)
    return file


def run(which, levels):
    seen, totals, ended = {}, [], threading.Event()
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as scratch:
        file = script(which, levels, scratch)
        watcher = threading.Thread(target=watch, args=(seen, totals, ended))
        before, others, began = os.times(), busy(), time.monotonic()
        watcher.start()
        done = subprocess.run(
            [file],
            cwd=ARMS / which,
            env=env | {"TEST_TMPDIR": scratch},
            capture_output=True,
            text=True,
        )
        seconds, after, now = time.monotonic() - began, os.times(), busy()
        ended.set()
        watcher.join()
        last = Path(scratch, "next" if levels == "turn" else "O3/next")
        made = hashlib.sha256(last.read_bytes()).hexdigest() if last.exists() else None
    used = (
        after.children_user
        + after.children_system
        - before.children_user
        - before.children_system
    )
    its = {
        "which": which,
        "levels": levels,
        "status": done.returncode,
        "seconds": seconds,
        "processor_s": used,
        "last": made,
    }
    its |= {"beside_s": now[0] - others[0] - used, "stolen_s": now[1] - others[1]}
    its |= {
        "mib": max(it[1] for it in totals),
        "least_free_mib": min(it[2] for it in totals),
    }
    print(
        f"\n{which}, levels {NAMES[levels]}: status {done.returncode}, {seconds:.1f} s, {used:.0f} processor s, at most {its['mib']:.0f} MiB together,",
        end=" ",
    )
    print(
        f"at least {its['least_free_mib']:.0f} MiB free, O3 made {(made or '-')[:16]}"
    )
    print(
        f"  beside it: {its['beside_s']:.0f} processor s of all else here, {its['stolen_s']:.0f} s taken by the host"
    )
    for it in seen.values():
        print(
            f"  from {it['from'] - began:6.1f} for {it['to'] - it['from'] + 0.5:6.1f} s  {it['processor_s']:7.1f} processor s"
            f"  {it['mib']:5.0f} MiB  {it['folder']:20} {it['what']}"
        )
    print(f"what it printed:\n{done.stdout}{done.stderr}", flush=True)
    runs.append(its | {"steps": list(seen.values()), "totals": totals})
    if done.returncode:
        bad.append(f"{which}, levels {NAMES[levels]}, ended with {done.returncode}")


def build(which):
    """Puts that program, its sources and its list of crates into a folder of their own."""
    began = time.monotonic()
    subprocess.run(
        ["bazelisk", "build", *OPTIONS, f"//{FOLDER}:{NAME}"], cwd=RATTLE, check=True
    )
    shutil.copytree(
        RATTLE / "bazel-bin" / FOLDER / f"{NAME}.sh.runfiles/_main", ARMS / which
    )
    program = (ARMS / which / FOLDER / f"{NAME}.early").read_bytes()
    print(
        f"{which} built in {time.monotonic() - began:.0f} s, {len(program)} bytes, {hashlib.sha256(program).hexdigest()[:16]}",
        flush=True,
    )
    return program


def same_mir():
    """Each program on the sources of each, and the new one with other numbers of threads."""
    words = (ARMS / "old" / FOLDER / f"{NAME}.crates").read_text().split()
    assert words == (ARMS / "new" / FOLDER / f"{NAME}.crates").read_text().split()
    library = ",".join(
        re.match("[^=]*", word)[0] for word in words if "=library/" in word
    )
    print(len(words), "crates, of which", library, "are the library's")
    for tree in ("old", "new"):
        tar = [
            "tar",
            "c",
            "--format=ustar",
            "--dereference",
            "--hard-dereference",
            "-T",
            f"{FOLDER}/{NAME}.paths",
        ]
        sources = subprocess.run(
            tar, cwd=ARMS / tree, check=True, capture_output=True
        ).stdout
        made = {}
        for which, threads in (
            ("old", 8),
            ("new", 8),
            ("new", 1),
            ("new", 2),
            ("new", 4),
            ("old", 1),
        ):
            command = [
                ARMS / which / FOLDER / f"{NAME}.early",
                "mir",
                "--threads",
                str(threads),
                "--library-crates",
                library,
                *words,
            ]
            began, before = time.monotonic(), os.times()
            out = subprocess.run(command, input=sources, capture_output=True)
            used = (
                os.times().children_user
                + os.times().children_system
                - before.children_user
                - before.children_system
            )
            made[which, threads] = (
                hashlib.sha256(out.stdout).hexdigest()
                if out.returncode == 0 and out.stdout
                else out.stderr.decode()
            )
            print(
                f"  the MIR of {tree}'s sources by {which} with {threads} threads: {time.monotonic() - began:.1f} s, {used:.1f} processor s,"
                f" {len(out.stdout)} bytes, {made[which, threads][:300]}"
            )
        if len(set(made.values())) != 1 or " " in next(iter(made.values())):
            bad.append(f"the MIR of {tree}'s sources isn't the same")


def same_errors():
    for which in ("old", "new"):
        with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as scratch:
            file, began = script(which, "first_error", scratch), time.monotonic()
            done = subprocess.run(
                [file],
                cwd=ARMS / which,
                env=env | {"TEST_TMPDIR": scratch},
                capture_output=True,
                text=True,
            )
        print(
            f"first_error.sh with {which}: status {done.returncode}, {time.monotonic() - began:.1f} s\n{done.stdout}{done.stderr}",
            flush=True,
        )
        if done.returncode:
            bad.append(f"first_error.sh failed with {which}")


def prove():
    """The program's own theorem rests on the contracts of the crates below it, and not on their theorems."""
    options = [
        *OPTIONS,
        "--output_groups=crate_theorem",
        "//compiler/cli/verified:verified",
    ]
    for what in ("the new one", "one that could panic"):
        if what != "the new one":
            text = FRONT.read_text(encoding="utf-8")
            assert text.count(PLANTED[0]) == 1
            FRONT.write_text(text.replace(*PLANTED), encoding="utf-8")
        began = time.monotonic()
        done = subprocess.run(
            ["bazelisk", "build", *options],
            cwd=RATTLE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        print(
            f"\nthe theorem of {what}: status {done.returncode}, {time.monotonic() - began:.0f} s\n{done.stdout[-6000:]}",
            flush=True,
        )
        # The planted one has to fail where its proof is checked, and not before.
        if what == "the new one" and done.returncode:
            bad.append("the new one has no theorem")
        if what != "the new one" and not (
            done.returncode
            and re.search("error executing RattleTheorem command", done.stdout)
        ):
            bad.append("nothing refused the theorem of one that could panic")


print(
    re.search(r"model name\s*: (.*)", Path("/proc/cpuinfo").read_text())[1],
    os.cpu_count(),
    "processors",
    flush=True,
)
OPTIONS = [
    "--noshow_progress",
    "--define=checked=run",
    tests.shared(),
    *kept_proofs.marking(RATTLE),
]
ARMS.mkdir()
old = build("old")
shutil.copy(ROOT / "trial/front.rt", FRONT)
if build("new") == old:
    sys.exit("error: both programs are the same")
subprocess.run(["bazelisk", "shutdown"], cwd=RATTLE, check=True)
same_mir()
same_errors()
# Nothing of Bazel's may run beside any of the eight, and it isn't what starts them.
left = subprocess.run(
    ["pgrep", "-fl", "bazel|java|rattle/|antt"], capture_output=True, text=True
).stdout
print("still there:", left or "nothing", flush=True)
# The machine itself may get faster or slower in these two hours. So old and new are mirrored within each way to order the levels, and
# the two ways are mirrored too.
half = [("side", "old"), ("side", "new"), ("turn", "new"), ("turn", "old")]
for levels, which in half + half[::-1]:
    run(which, levels)
    (ROOT / "runs.json").write_text(json.dumps(runs))
for which in ("old", "new"):
    if len({it["last"] for it in runs if it["which"] == which}) != 1:
        bad.append(f"{which} made different programs")
for levels, name in NAMES.items():
    old, new = (
        [it for it in runs if (it["levels"], it["which"]) == (levels, which)]
        for which in ("old", "new")
    )
    seconds, mib = (
        [[round(it[key], 1) for it in those] for those in (old, new)]
        for key in ("seconds", "mib")
    )
    print(
        f"levels {name}: old {seconds[0]} s, new {seconds[1]} s, {sum(seconds[1]) / sum(seconds[0]) - 1:+.1%}; together at most old {mib[0]} MiB, new {mib[1]} MiB"
    )
for which in ("old", "new"):
    side, turn = ([round(it["seconds"], 1) for it in runs if (it["which"], it["levels"]) == (which, levels)] for levels in NAMES)
    print(f"{which}: side by side {side} s, one after another {turn} s, {sum(side) / sum(turn) - 1:+.1%}")
prove()
print("\n".join(bad) or "all is as it has to be")
sys.exit(bool(bad))
