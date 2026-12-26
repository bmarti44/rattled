#!/usr/bin/env python3
# By the Rattled project, after the program that roscopeco's port to ARM64 has for the same purpose.
# SPDX-License-Identifier: Apache-2.0
"""Compares the model of A64 with the processor that this runs on.

`cpu.c` runs random instructions from random states. For each, AnTT is asked for a proof by `refl` that the model ends in the same
registers, flags and bytes, so nothing stands between the model and the test. The cases that differ are kept, to run again.
"""

import argparse
import collections
import concurrent.futures
import json
import os
import pathlib
import platform
import random
import re
import subprocess
import sys
import tempfile
import threading
import time

import cases

HERE = pathlib.Path(__file__).resolve().parent
RATTLE = HERE.parents[4]
SIZE = 500
IS_MAC = platform.system() == "Darwin"
# macOS clears X18 whenever it likes, so there only Linux tests it.
USABLE = [r for r in range(31) if not (IS_MAC and r == 18)]
UNFOLDED = """decode load stored decode_more zeros_above reversed decode_richer logical_constant repeated reversed_bits
  reversed_bytes load_bytes richer_stored richer_zeros gathered"""
HEAD = """mod Verdict

from Arm64.Decode use decode, decode_more
from Arm64.Execute use load, reversed, stored, zeros_above
from Arm64.Richer use decode_richer, logical_constant, repeated
from Arm64.RicherRuns use
    gathered, load_bytes, reversed_bits, reversed_bytes, stored as richer_stored, zeros_above as richer_zeros
from Compare.Verdict use ran, refused, trapped, verdict, words_read
from Prim.Native.Nat use ℕ
from std.Bool use false, true
from std.List use [], ◌∷◌
from std.Path use refl, ◌≡◌

"""  # noqa: RUF001


class Broken(Exception):
    """The test itself didn't work, which says nothing about the model."""


def mounts(model):
    return {
        "std": str(RATTLE.parent / "antt/lib"),
        "native": str(RATTLE.parent / "antt/lib/native"),
        "RattleIeee": str(RATTLE / "logic/semantics/ieee"),
        "RattleIntegers": str(RATTLE / "logic/semantics/integers"),
        **({"Arm64": str(model)} if model else {}),
    }


def numbers(values):
    return "[ " + ", ".join(map(str, values)) + " ]"


class Test:
    def __init__(self, antt, model, folder):
        self.antt, self.model, self.cpu = antt, model, f"{folder}/cpu"
        self.drawing = threading.Lock()  # The cases come from one source of random numbers, which has to give the same for a seed.
        subprocess.run(["cc", "-O1", "-Wall", "-Wextra", "-o", self.cpu, HERE / "cpu.c"], check=True)

    def ask(self, text, *command):
        """Runs `antt COMMAND` on this text."""
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder, "src")
            source.mkdir()
            (source / "Lib.antt").write_text(HEAD + text)
            (source / "Verdict.antt").write_text((HERE / "Verdict.antt").read_text())
            project = {"name": "Compare", "mounts": mounts(self.model), "native-extensions": ["nat"]}
            pathlib.Path(folder, "antt-project.json").write_text(json.dumps(project))
            file = [str(source)] if command[0] == "check" else [str(source / "Lib.antt")]
            return subprocess.run([self.antt, command[0], *file, *command[1:]], capture_output=True, text=True)

    def value(self, text, name):
        done = self.ask(text, "nf", name)
        if not re.match(r"\d+\s", done.stdout):
            return None, (done.stdout + done.stderr + self.ask(text, "check").stdout)[:3000]
        return int(done.stdout.split()[0]), ""

    def readable(self, some):
        """Those whose words the model reads. No other word reaches the processor, so none that asks the system for something."""
        listed = numbers(it["word"] for it in some)
        mask, said = self.value(f"mask : ℕ\nunfolding words_read {UNFOLDED}\nmask = words_read {listed}\n", "mask")  # noqa: RUF001
        if mask is None:
            raise Broken(said)
        return [it for i, it in enumerate(some) if mask >> i & 1]

    def run(self, some):
        """What the processor does in each case."""
        given = "".join(it["line"] + "\n" for it in some)
        done = subprocess.run([self.cpu, str(len(some))], input=given, capture_output=True, text=True, timeout=300)
        lines = done.stdout.splitlines()
        if done.returncode or len(lines) != len(some):
            raise Broken(f"cpu.c ended with {done.returncode} in a batch of the seed {some[0].get('seed')}")
        return [line.split() for line in lines]

    @staticmethod
    def term(it, end):
        """The verdict on a case, in AnTT."""
        given = it["line"].split()
        pc, data, sp, *xs = (int(word, 16) for word in end[:34])
        signal, (next_pc, flags, last_sp, *last) = end[34], (int(word, 16) for word in end[35:101])
        last_xs, last_vs = last[:31], last[31:]
        if IS_MAC:
            last_xs[18] = xs[18]
        outcome = {"trap": "ran", "ill": "refused"}.get(signal, "trapped")
        vs = (int(word, 16) for word in given[34:])
        return " ".join(map(str, [
            "verdict", "true" if it["kind"] == "changed" else "false", outcome, it["word"], pc, data, int(given[1], 16), sp,
            numbers(xs), numbers(vs), next_pc, flags, last_sp, numbers(last_xs), numbers(last_vs),
            numbers(bytes.fromhex(end[101])), "false" if end[102] == "0" else "true",
        ]))  # fmt: skip

    def compare(self, some):
        """Returns how the processor left each case, and the cases on which the model differs, with its verdict."""
        ends = self.run(some)
        terms = [self.term(it, end) for it, end in zip(some, ends)]
        text = "".join(f"case{k} : {t} ≡ 0\nunfolding verdict {UNFOLDED}\ncase{k} = refl\n\n" for k, t in enumerate(terms))
        done = self.ask(text, "check")
        said = done.stdout + done.stderr
        wrong = sorted({int(k) for k in re.findall(r"\bcase(\d+)\b", said)}) if done.returncode else []
        if not wrong and (done.returncode or f"{len(some)} declaration(s) admitted, 0 rejected" not in said):
            raise Broken(said[:3000])
        if wrong and len(wrong) < len(some):
            alone = self.compare([some[k] for k in wrong])[1]
            if len(alone) < len(wrong):
                said = f"{len(wrong) - len(alone)} cases differ only after the others of their batch"
                raise Broken(f"{said}, so one of those hit the test's own memory: seed {some[0].get('seed')}")
            return [end[34] for end in ends], alone
        found = []
        for k in wrong:
            it = {**some[k], "end": " ".join(ends[k])}
            if len(found) < 20:
                it["verdict"], why = self.value(f"it : ℕ\nunfolding verdict {UNFOLDED}\nit = {terms[k]}\n", "it")  # noqa: RUF001
                it["verdict"] = why[:300] if it["verdict"] is None else it["verdict"]
                if it["verdict"] == 0:
                    raise Broken(f"no proof, but the verdict is 0\n{said[:3000]}")
            found.append(it)
        return [end[34] for end in ends], found

    def batch(self, seed, kinds):
        """Some cases of these kinds, or of a mix that the seed says."""
        random_number = random.Random(seed)
        draw = kinds or [random_number.choice(["changed", "misaligned", *["all"] * 6])]
        with self.drawing:
            made = cases.make(seed, SIZE * (3 if draw == ["changed"] else 1), draw, USABLE)
        if any(it["kind"] == "changed" for it in made):
            made = self.readable(made)[:SIZE]
        for it in made:
            it["seed"] = seed
        signals, found = self.compare(made)
        return made, signals, found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("antt", type=pathlib.Path, help="the program of the proof checker")
    parser.add_argument("--minutes", type=float, default=0, help="go on until so much time has passed")
    parser.add_argument("--batches", type=int, default=1, help=f"at least so many times {SIZE} cases")
    parser.add_argument("--kinds", type=lambda text: text.split(","), help="only these, such as sum,shift,changed,misaligned")
    parser.add_argument("--seed", help="the seed of an earlier run")
    parser.add_argument("--model", type=pathlib.Path, default=HERE.parent, help="another folder with the model")
    parser.add_argument(
        "--keep", type=pathlib.Path, default=pathlib.Path("differ.json"), help="where to write the cases that differ"
    )
    parser.add_argument("--again", type=pathlib.Path, help="run the cases of such a file")
    given = parser.parse_args()
    seed = given.seed or str(random.SystemRandom().getrandbits(32))
    print(f"seed {seed} on {platform.system()} {platform.machine()}", flush=True)

    start, workers = time.time(), os.cpu_count() or 1
    kinds, left, traps, differ, batches = collections.Counter(), collections.Counter(), collections.Counter(), [], 0
    with tempfile.TemporaryDirectory() as folder, concurrent.futures.ThreadPoolExecutor(workers) as pool:
        test = Test(given.antt.resolve(), given.model.resolve(), folder)
        if given.again:
            differ = test.compare(json.loads(given.again.read_text()))[1]
        else:
            test.readable([{"word": 0}])  # so that AnTT has checked the model before several ask for it at once
            running = set()
            while running or batches < given.batches or time.time() - start < given.minutes * 60:
                while len(running) < workers and (batches < given.batches or time.time() - start < given.minutes * 60):
                    running.add(pool.submit(test.batch, f"{seed}/{batches}", given.kinds))
                    batches += 1
                done, running = concurrent.futures.wait(running, return_when=concurrent.futures.FIRST_COMPLETED)
                for it in done:
                    made, signals, found = it.result()
                    kinds.update(case["kind"] for case in made)
                    left.update(signals)
                    traps.update(signal for case, signal in zip(made, signals) if case["kind"] == "misaligned")
                    differ += found
    for it in differ[:20]:
        print(f"DIFFERS {it['word']:08x} {it['kind']} verdict {it.get('verdict')} seed {it.get('seed')}")
    if differ:
        given.keep.write_text(json.dumps(differ, indent=1))
        print("by kind:", dict(collections.Counter(it["kind"] for it in differ)))
    if kinds:
        rarest = min(kinds.items(), key=lambda pair: pair[1])
        print(f"{len(kinds)} kinds, the rarest {rarest[1]} times ({rarest[0]}); changed words {kinds['changed']}")
        print(f"left by {dict(left)}; accesses that IsAligned refuses: {dict(traps)}")
    seconds = time.time() - start
    print(f"{len(differ)} of {sum(kinds.values())} cases differ, in {seconds:.0f} s")
    sys.exit(bool(differ))


if __name__ == "__main__":
    try:
        main()
    except Broken as error:
        print(f"The test didn't work: {error}")
        sys.exit(2)
