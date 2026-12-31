#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""run.py try|measure WORK: has Bazel run the proof steps of the trial's three compilers, and keeps what each step says that it
hands to AnTT. `try` only has Bazel read all of it, before anything takes long.

First come a few small crates with nearly all controls, so that a mistake shows soon. The rest goes by worth, so that a run that
has to stop early has shown the most: all crates with the first compiler, four of them in full, all with the compiler that has
another typeck, those below the four with the one that has another pool, and last the ordinary compiler, whose files the observer
may not change. A theorem step ends right before AnTT begins, but for the crates that take a few seconds and the four. It stops at
the first control that fails. trial/audit.py makes the comparison, and WORK keeps nothing that another job could take.
"""

import contextlib
import gzip
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import audit
from audit import AGAIN, AHEAD, BELOW, CRATES, FOUR, HEADER, LAYOUT, LIMITS, MINUTES, ORDER, REPEATS, SMALL, STEPS

OUT = Path("times").resolve()
COMMON = [
    "--keep_going",
    "--define=checked=off",
    "--local_resources=memory=HOST_RAM*1.5",
    "--repo_contents_cache=",
    "--disk_cache=",
    "--remote_cache=",
    "--remote_executor=",
    "--lockfile_mode=error",
    "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false",
    "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped",
    "--noshow_loading_progress",
    "--noshow_progress",
    "--color=no",
    "--curses=no",
    "--experimental_ui_max_stdouterr_bytes=33554432",
]
NEW_FILE = """-- A file that no other names, but for the line that makes it a module.

mod Added where
from Prim.Native.String use String

abbrev pub added : String
added = ""
"""
# What each control changes in the first compiler's sources: a file, a text that it has once, and another one. Or a new file.
EDITS = {
    "clause": (ORDER, ("src/graph.rt", "    ensures { result ≤ 128 }\n", "    ensures { result ≤ 129 }\n")),
    "option": (
        HEADER,
        ("BUILD.bazel", '    name = "file_header",\n', '    name = "file_header",\n    axioms = ["Prim.Axiom.lem"],\n'),
    ),
    "file": (
        HEADER,
        ("specs/Lib.antt", "\npub mod Allows\n", "\npub mod Allows\npub mod Added\n"),
        ("specs/Added.antt", None, NEW_FILE),
    ),
    "dependency": (HEADER, ("BUILD.bazel", "    deps = [\n", '    deps = [\n        "//compiler/base",\n')),
    "proof": (HEADER, ("proofs/Lib.antt", "\npub from ", "\n-- A changed text.\npub from ")),
    "logic": ("compiler/lemmas:", ("src/Lists.antt", "\nabbrev pub zip : ", "\n-- A changed text.\nabbrev pub zip : ")),
}


class Over(Exception):
    """The time is over, or a control has failed."""


def note(name, value):
    path = OUT / f"{name}.json"
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n")


def digests(path):
    """A file's SHA-256, and that of what follows its first line if that line names the compiler."""
    data = path.read_bytes()
    rest = data.partition(b"\n")[2] if data.startswith(b"rattle ") else data
    return [hashlib.sha256(it).hexdigest() for it in (data, rest)]


class Arm:
    """One compiler beside the sources that it is to prove, with a folder of Bazel's own."""

    def __init__(self, trial, name, tree):
        self.trial, self.name, self.tree, self.base = trial, name, tree, trial.work / f"{name}.bazel"
        self.bazel = [
            "bazelisk",
            "--ignore_all_rc_files",
            f"--output_base={self.base}",
            "--max_idle_secs=300",
            "--host_jvm_args=-Xmx2g",
        ]

    def call(self, label, crates, steps=STEPS, *, handed="stop", whole=(), jobs=4, processors=10, options=(), **more):
        """Runs these steps, and returns what they said by crate and step."""
        end = self.trial.end_of(label)
        if end - time.monotonic() < 60:
            raise Over(f"no time for {label}")
        defines = {"handed": handed, "handed_whole": ",".join(whole)} | more
        words = [
            *COMMON,
            *options,
            f"--jobs={jobs}",
            f"--local_resources=cpu={processors}",
            *(["--//bazel:antt=//:build/antt"] if (self.tree / "build/antt").exists() else []),
            *(f"--define={name}={value}" for name, value in defines.items() if value),
            "--output_groups=" + (",".join(f"handed_{it}" for it in steps) if handed != "off" else "own_proofs"),
            "--",
            *(f"//{crate}" for crate in crates),
        ]
        print(time.strftime("%H:%M:%S"), label, "with", self.name, f"({len(crates)} crates: {', '.join(steps)})", flush=True)
        log, began = self.trial.work / f"{label}.log", time.monotonic()
        with log.open("wb") as stream:
            process = subprocess.Popen(
                [*self.bazel, "build", *words], cwd=self.tree, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True
            )
            code = self.wait(process, log, end)
            if isinstance(code, str):
                os.killpg(process.pid, signal.SIGINT)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    process.wait(120)
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                self.shut_down()
        return self.said(label, log, code, time.monotonic() - began)

    def wait(self, process, log, end):
        """The status, or why the call has to end before: it's `late`, or a step `cannot` say all that it hands over."""
        with log.open("rb") as said:
            while time.monotonic() < end:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    return process.wait(5)
                if b"handed-cannot-v1" in said.read():
                    return "cannot"
        return "late"

    def said(self, label, log, code, seconds):
        lines = log.read_text(errors="replace").splitlines()
        if isinstance(code, str):
            # A step that was under way has no last line.
            last = max((i for i, line in enumerate(lines) if line.startswith("handed-exit-v1 ")), default=-1)
            lines = [line for i, line in enumerate(lines) if i <= last or not line.startswith("handed-")]
        others = [line[:2000] for line in lines if not line.startswith("handed-")]
        (OUT / "logs" / f"{label}.log").write_text("\n".join(others) + "\n")
        its = audit.steps("\n".join(lines))
        with gzip.open(OUT / "steps" / f"{label}.jsonl.gz", "wt") as stream:
            stream.writelines(json.dumps(it) + "\n" for it in its)
        free = shutil.disk_usage(self.trial.work).free // 2**30
        problems = audit.surroundings(its)
        self.trial.calls[label] = {
            "arm": self.name,
            "code": code,
            "seconds": round(seconds),
            "steps": len(its),
            "problems": len(problems),
            "free_gib": free,
        }
        note("calls", self.trial.calls)
        print(json.dumps(self.trial.calls[label]), flush=True)
        if problems:
            print("\n".join(problems[:20]), flush=True)
        # A sum that lacks an input is worth nothing.
        if code == "cannot" or any(it["cannot"] for it in its):
            raise Over(f"{label}: a step can't say all that it hands over")
        return audit.by_step(its)

    def shut_down(self):
        if self.base.exists():
            subprocess.run([*self.bazel, "shutdown"], cwd=self.tree, timeout=180, check=False)

    def outputs(self, crate, step):
        """A step's files. Bazel names them by the step, and AnTT's folder too."""
        package, _, name = crate.partition(":")
        folder = (self.tree / "bazel-bin").resolve() / package
        return [folder, sorted(folder.glob(f"{name}.{step}")) + sorted(folder.glob(f"{name}.{step}.*"))]

    def forget(self, crates, steps=STEPS):
        """Deletes what these steps wrote. So Bazel runs them again if it's asked for them. It would keep a step whose files are all
        there."""
        for crate in crates:
            for step in steps:
                _, found = self.outputs(crate, step)
                audit.need(found or step != "contracts", f"{crate} has no contracts")
                for path in found:
                    if path.is_dir():
                        subprocess.run(["chmod", "-R", "u+w", str(path)], check=True)
                        shutil.rmtree(path)
                    else:
                        path.unlink()

    def manifest(self, label, crates):
        """The hashes of all files that these crates' steps wrote."""
        files = {}
        for crate in crates:
            for step in STEPS:
                folder, found = self.outputs(crate, step)
                for path in found:
                    for file in [path] if path.is_file() else sorted(it for it in path.rglob("*") if it.is_file()):
                        files[str(folder.relative_to((self.tree / "bazel-bin").resolve()) / file.relative_to(folder))] = file
        with ThreadPoolExecutor(4) as pool:
            sums = dict(zip(files, pool.map(digests, files.values())))
        with gzip.open(OUT / "files" / f"{label}.json.gz", "wt") as stream:
            json.dump(sums, stream)
        print(label, len(sums), "files", flush=True)
        return sums

    @contextlib.contextmanager
    def edited(self, name):
        crate, *edits = EDITS[name]
        before = {}
        try:
            for file, old, new in edits:
                path = self.tree / crate.partition(":")[0] / file
                text = path.read_text() if path.exists() else None
                audit.need(text is None if old is None else text and text.count(old) == 1, f"{path} isn't as expected")
                before[path] = text
                path.write_text(new if old is None else text.replace(old, new))
            yield
        finally:
            for path, text in before.items():
                if text is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_text(text)

    def drop(self):
        """Its files are compared, so the next compiler gets the room."""
        self.shut_down()
        if self.base.exists():
            subprocess.run(["chmod", "-R", "u+w", str(self.base)], check=False)
            shutil.rmtree(self.base)


class Trial:
    def __init__(self, work):
        self.work, self.calls, self.began = work, {}, time.monotonic()
        self.arms = {name: Arm(self, name, work / name / "rattle") for name in ("base", *audit.PAIRS)}
        self.first, self.files = {}, {}  # what the first compiler's steps said, and the hashes of what they wrote

    def end_of(self, label):
        """When a call has to be over. It may use what the earlier ones have left, and never the minutes of a later one."""
        if label not in MINUTES:
            return time.monotonic() + 60 * LIMITS["minutes_to_try"]
        labels = list(MINUTES)
        return self.began + 60 * (LIMITS["minutes_in_all"] - sum(MINUTES[it] for it in labels[labels.index(label) + 1 :]))

    def passes(self, name, its, now=False):
        """Ends the run if a control has failed, and one of the first ones also if a step is missing. Later the run goes on without,
        and the report says so."""
        note(f"control-{name}", its)
        lacks = audit.lacks_steps(its)
        if audit.has_failed(its) or (now and lacks):
            raise Over(f"the control {name} failed")
        print("control", name, "isn't complete" if lacks else "passed", flush=True)

    def controlled(self, name, crates, steps=STEPS[:2], now=True, **more):
        """A control with its edit, if it has one. The sums have to be other ones, where the edit has to show."""
        base = self.arms["base"]
        with base.edited(name) if name in EDITS else contextlib.nullcontext():
            its = base.call(name, crates, steps, **more)
        self.passes(name, audit.control(name, self.first, its), now)

    def twice(self, name, crates, steps_twice, files, now=False):
        """The same compiler does these crates again, from the same files."""
        base = self.arms["base"]
        base.forget(crates)
        its = base.call(name, crates, whole=SMALL)
        self.passes(name, audit.repeated(self.first, its, steps_twice, files, base.manifest(name, crates)), now)

    def ahead(self):
        """A few crates, and the controls that need no others."""
        base = self.arms["base"]
        self.first |= base.call("ahead", AHEAD, whole=SMALL)
        silent = sorted(" ".join(key) for key in audit.expected(AHEAD) if not self.first.get(key, {}).get("handed"))
        if silent or self.calls["ahead"]["problems"]:
            raise Over("the first steps don't say what they should. Silent: " + (", ".join(silent) or "none"))
        files = base.manifest("ahead", AHEAD)
        self.twice("ahead-again", AHEAD, REPEATS["ahead-again"], files, now=True)
        self.controlled("limit", [HEADER, LAYOUT], ("theorem",), handed_steps=LIMITS["other_steps"])
        self.controlled("clause", [ORDER, LAYOUT])
        for name in ("option", "file", "dependency", "proof"):
            self.controlled(name, [HEADER])

    def pair(self, name, crates):
        """Another compiler, which proves its own sources. Then the first does some of these crates again: see audit.to_do_again."""
        arm = self.arms[name]
        its = arm.call(name, crates, whole=SMALL)
        files = arm.manifest(name, crates)
        arm.drop()
        again = audit.to_do_again(name, audit.compare(self.first, its, self.files, files))
        if not again:
            return
        # Of a crate that isn't on the list nobody but those that need it asks for more than the contracts.
        twice, label = audit.expected(again), f"{name}-again"
        self.twice(label, again, twice, self.files)

    def run(self):
        base = self.arms["base"]
        self.ahead()
        # The four come next, in full and so with all that a stopped one says.
        others = [crate for crate in CRATES if crate not in FOUR]
        self.first = base.call("base", others, whole=SMALL) | self.first
        for crate in FOUR:
            # Alone on the machine, as a build runs a large theorem.
            name = "full-" + crate.partition(":")[2]
            self.first |= base.call(name, [crate], ("typing",), handed="show", jobs=1, processors=4)
        self.files = base.manifest("base", CRATES)
        # No other step reads these, and the next compiler needs the room.
        base.forget(CRATES, STEPS[1:])
        # Larger crates twice too. And with fewer threads, where all stop: so those that ran in full have to say the same.
        self.twice("again", AGAIN, REPEATS["again"], self.files)
        its = base.call("threads", AGAIN, ("theorem",), handed_threads=2)
        self.passes("threads", audit.repeated(self.first, its, REPEATS["threads"]))

        self.pair("typeck", list(CRATES))
        base.call("traced", LIMITS["traced"], handed="show", handed_traced=",".join(LIMITS["traced"]))
        self.traces(base)
        self.pair("pool", BELOW)
        self.controlled("logic", [HEADER], now=False)
        base.drop()

        # The ordinary compiler has no observer. It proves the same sources by the same rules.
        shutil.copy2("rattle/build/rattle", base.tree / "build/rattle")
        plain = Arm(self, "plain", base.tree)
        plain.call("plain", LIMITS["plain"], handed="off")
        plain.manifest("plain", LIMITS["plain"])
        plain.drop()

    def try_it(self):
        """Bazel reads the rules in each way that they are used later, and runs nothing."""
        base = self.arms["base"]
        for label, handed, more in (
            ("try-stop", "stop", {"handed_threads": 2, "handed_steps": 1}),
            ("try-show", "show", {"handed_traced": ",".join(LIMITS["traced"])}),
            ("try-off", "off", {}),
        ):
            base.call(label, list(CRATES), handed=handed, whole=SMALL, options=["--nobuild"], **more)
            audit.need(self.calls[label]["code"] == 0, f"Bazel can't read the rules, see logs/{label}.log")

    def traces(self, base):
        """What AnTT opened, as the system saw it. Paths that no sum covers are for the report. They stop nothing."""
        found = {}
        for (crate, step), it in audit.by_step(audit.load(OUT)["traced"]).items():
            trace = (base.tree / "bazel-bin").resolve() / (it["output"] + ".trace")
            if trace.exists() and it["handed"]:
                with trace.open(errors="replace") as lines:
                    found[f"{crate} {step}"] = audit.opened(lines, it["handed"][-1])
        note("opened", found)


def main():
    audit.need(
        os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled",
        "only on a machine for this job",
    )
    for name in ("steps", "logs", "files"):
        (OUT / name).mkdir(exist_ok=True)
    trial, why = Trial(Path(sys.argv[2]).resolve()), None
    try:
        {"try": trial.try_it, "measure": trial.run}[sys.argv[1]]()
    except Exception as error:  # whatever it is, the report has to name it
        why = f"{type(error).__name__}: {error}"
        if not isinstance(error, Over):
            traceback.print_exc()
        print("Stopped.", why, flush=True)
    finally:
        for arm in trial.arms.values():
            arm.shut_down()
        note("ended", {"what": sys.argv[1], "why": why})
    sys.exit(bool(why))


if __name__ == "__main__":
    main()
