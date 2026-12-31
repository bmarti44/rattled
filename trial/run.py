#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""run.py try|measure WORK: has Bazel run the proof steps of the trial's three compilers, and keeps what each step says that it
hands to AnTT. `try` only has Bazel read all of it, before anything takes long.

First come a few small crates with nearly all controls, so that a mistake shows soon. The rest goes by worth, so that a run that
has to stop early has shown the most: all crates with the first compiler, the pair with the same image, four theorems in full, the
pair with another image, and the ordinary compiler, whose files the observer may not change. A theorem step ends right before AnTT
begins, but for the crates that take a few seconds and the four. It stops at the first control that fails. trial/audit.py makes the
comparison, and WORK keeps nothing that another job could take.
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
from audit import CRATES, FOUR, HEADER, LAYOUT, LIMITS, ORDER, STEPS, WEIGHTS

OUT = Path("times").resolve()
MINUTES = LIMITS["minutes"]
SMALL = [crate for crate, it in CRATES.items() if it.get("theorem", 0) < LIMITS["in_full_below_s"]]
AHEAD = [ORDER, LAYOUT, *LIMITS["traced"]]
AGAIN = [HEADER, ORDER, LAYOUT, *LIMITS["again"]]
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
# What each control changes in the first compiler's sources: a file, a text that it has once, and another one.
EDITS = {
    "clause": (ORDER, "src/graph.rt", "    ensures { result ≤ 128 }\n", "    ensures { result ≤ 129 }\n"),
    "option": (
        HEADER,
        "BUILD.bazel",
        '    name = "file_header",\n',
        '    name = "file_header",\n    axioms = ["Prim.Axiom.lem"],\n',
    ),
    "proof": (HEADER, "proofs/Lib.antt", "\npub from ", "\n-- A changed text.\npub from "),
    "logic": ("compiler/lemmas:", "src/Lists.antt", "\nabbrev pub zip : ", "\n-- A changed text.\nabbrev pub zip : "),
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

    def call(self, label, crates, steps=STEPS, *, handed="stop", whole=(), jobs=4, processors=10, minutes=None, options=(), **more):
        """Runs these steps, and returns what they said by crate and step."""
        end = min(time.monotonic() + 60 * (minutes or MINUTES["control"]), self.trial.deadline)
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

    def forget(self, crates):
        """Has these crates' contracts made again, by the same compiler from the same files."""
        for crate in crates:
            _, found = self.outputs(crate, "contracts")
            audit.need(found, f"{crate} has no contracts")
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

    @contextlib.contextmanager
    def edited(self, name):
        crate, file, old, new = EDITS[name]
        path = self.tree / crate.partition(":")[0] / file
        text = path.read_text()
        audit.need(text.count(old) == 1, f"{path} has another text")
        path.write_text(text.replace(old, new))
        try:
            yield
        finally:
            path.write_text(text)

    def drop(self):
        """Its files are compared, so the next compiler gets the room."""
        self.shut_down()
        if self.base.exists():
            subprocess.run(["chmod", "-R", "u+w", str(self.base)], check=False)
            shutil.rmtree(self.base)


class Trial:
    def __init__(self, work):
        self.work, self.calls, self.deadline = work, {}, time.monotonic() + 60 * MINUTES["all"]
        self.arms = {name: Arm(self, name, work / name / "rattle") for name in ("base", "typeck", "facade")}

    def passes(self, name, its):
        note(f"control-{name}", its)
        if not its or not all(it["ok"] for it in its.values()):
            raise Over(f"the control {name} failed")
        print("control", name, "passed", flush=True)

    def ahead(self, base):
        """A few crates, and the controls that need no others. The same compiler twice has to hand over the same. A changed limit,
        clause, option or proof has to give another sum."""
        ahead = base.call("ahead", AHEAD, whole=SMALL, minutes=MINUTES["ahead"])
        silent = [f"{crate} {step}" for crate in AHEAD for step in STEPS[:2] if not ahead.get((crate, step), {}).get("handed")]
        if silent or self.calls["ahead"]["problems"]:
            raise Over("the first steps don't say what they should. Silent: " + (", ".join(silent) or "none"))
        base.forget(AHEAD)
        self.passes("ahead-again", audit.repeated(ahead, base.call("ahead-again", AHEAD, ("contracts", "theorem"))))
        self.passes(
            "limit",
            audit.control("limit", ahead, base.call("limit", [HEADER, LAYOUT], ("theorem",), handed_steps=LIMITS["other_steps"])),
        )
        for name, crates in (("clause", [ORDER, LAYOUT]), ("option", [HEADER]), ("proof", [HEADER])):
            with base.edited(name):
                self.passes(name, audit.control(name, ahead, base.call(name, crates, ("contracts", "theorem"))))
        return ahead

    def run(self):
        base, typeck, facade = self.arms.values()
        first = self.ahead(base)
        first |= base.call("base", list(CRATES), whole=SMALL, minutes=MINUTES["base"])
        base.manifest("base", CRATES)
        # Larger crates twice too, and with fewer threads.
        base.forget(AGAIN)
        self.passes("again", audit.repeated(first, base.call("again", AGAIN, ("contracts", "theorem"))))
        self.passes("threads", audit.repeated(first, base.call("threads", AGAIN, ("theorem",), handed_threads=2)))

        second = typeck.call("typeck", list(CRATES), whole=SMALL, minutes=MINUTES["typeck"])
        typeck.manifest("typeck", CRATES)
        typeck.drop()
        # Where the two differ, the first compiler does it again. Otherwise chance could look like the change.
        other = {crate for (crate, step), it in second.items() if (crate, step) in first and audit.differs(first[crate, step], it)}
        other = sorted(other, key=lambda crate: -CRATES[crate].get("theorem", 0))[: LIMITS["most_done_again"]]
        if other:
            base.forget(other)
            self.passes(
                "changed-again",
                audit.repeated(first, base.call("changed-again", other, ("contracts", "theorem"), minutes=MINUTES["again"])),
            )

        full = {}
        for crate in FOUR:
            # Alone on the machine, as a build runs a large theorem.
            name = "full-" + crate.partition(":")[2]
            full |= base.call(name, [crate], ("typing",), handed="show", jobs=1, processors=4, minutes=MINUTES["full"])
        if full:
            self.passes("in-full", audit.repeated(first, full))
        base.manifest("full", FOUR)
        base.call("traced", LIMITS["traced"], handed="show", handed_traced=",".join(LIMITS["traced"]))
        self.traces(base)
        with base.edited("logic"):
            self.passes("logic", audit.control("logic", first, base.call("logic", [HEADER], ("contracts", "theorem"))))
        base.drop()

        below = WEIGHTS["below_the_four"]
        facade.call("facade", below, whole=SMALL, minutes=MINUTES["facade"])
        facade.manifest("facade", below)
        facade.drop()

        # The ordinary compiler has no observer. It proves the same sources by the same rules.
        shutil.copy2("rattle/build/rattle", facade.tree / "build/rattle")
        plain = Arm(self, "plain", facade.tree)
        plain.call("plain", LIMITS["plain"], handed="off", minutes=MINUTES["plain"])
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
            base.call(label, list(CRATES), handed=handed, whole=SMALL, options=["--nobuild"], minutes=MINUTES["try"], **more)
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
