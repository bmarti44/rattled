# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare the same integer instructions and states with AnTT, a real processor and Arm's model in Sail.

record ANTT OUTPUT SEED runs on ARM64. check EMULATOR RECORD... runs where the C snapshot was built.
Each record is the kind, the input word and PC, then NZCV, SP and X0..X30 both before and after.
"""

import collections
import json
import pathlib
import subprocess
import sys
import tempfile

import cases
import compare

KINDS = (  # noqa: SIM905
    "logic sum shift madd msub csel csinc movz movk ubfm sbfm bfm adc ror div umulh extr clz rbit subi ccmp "
    "bitwise constant sums half sumi carry movw field extract shifts divs madds long high turn select ccmpi fromsp movesp"
).split()
PER_KIND = 100
FIELDS = ["NZCV", "SP", *(f"X{i}" for i in range(31))]


class Recorder(compare.Test):
    """Keep precisely the answers on which AnTT checked the verdict. The driver runs one batch at a time."""

    def run(self, some):
        self.ends = super().run(some)
        return self.ends


def line(case, end):
    initial = case["line"].split()
    if end[34] != "trap" or int(end[35], 16) != int(end[0], 16) + 4:
        raise compare.Broken(f"no normal next instruction after {case['word']:08x}")
    before = [initial[1], *end[2:34]]
    after = end[36:69]
    if compare.IS_MAC:
        # As in compare.Test.term, X18 is reserved. No generated instruction on the Mac may use it.
        after[2 + 18] = before[2 + 18]
    return " ".join([case["kind"], initial[0], end[0], *before, *after])


def record(antt, output, seed):
    print(f"seed {seed}", flush=True)
    made = []
    for kind in KINDS:
        made.extend(cases.make(f"{seed}/{kind}", PER_KIND, [kind], compare.USABLE))
    with tempfile.TemporaryDirectory() as folder, pathlib.Path(output).open("x", encoding="ascii") as saved:
        test = Recorder(pathlib.Path(antt).resolve(), compare.HERE.parent, folder)
        for offset in range(0, len(made), compare.SIZE):
            batch = made[offset : offset + compare.SIZE]
            for case in batch:
                case["seed"] = seed
            _, different = test.compare(batch)
            if different:
                pathlib.Path(output).with_name("differ.json").write_text(json.dumps(different, indent=1), encoding="ascii")
                raise compare.Broken(f"AnTT disagrees with the processor at seed {seed}: {different[0]}")
            if len(test.ends) != len(batch):
                raise compare.Broken(f"AnTT gave {len(test.ends)} final states for {len(batch)} cases")
            for case, end in zip(batch, test.ends):
                print(line(case, end), file=saved)
    print(f"AnTT and the processor agree on {len(made)} cases in {len(KINDS)} groups")


def records(path):
    rows = []
    for number, raw in enumerate(pathlib.Path(path).read_text(encoding="ascii").splitlines(), 1):
        try:
            kind, *values = raw.split()
            fields = [int(word, 16) for word in values]
        except ValueError as error:
            raise compare.Broken(f"invalid register case in {path}, line {number}") from error
        if (
            len(fields) != 2 + 2 * len(FIELDS)
            or any(word < 0 or word >= 1 << 64 for word in fields)
            or fields[0] >= 1 << 32
            or (fields[0] >> 25) & 15 not in (5, 8, 9, 13)  # Data processing, register or immediate.
            or max(fields[2], fields[2 + len(FIELDS)]) > 15
        ):
            raise compare.Broken(f"invalid register case in {path}, line {number}")
        rows.append((kind, fields[: -len(FIELDS)], fields[-len(FIELDS) :]))
    if collections.Counter(row[0] for row in rows) != dict.fromkeys(KINDS, PER_KIND):
        raise compare.Broken(f"wrong number of cases or kinds in {path}")
    return rows


def check(emulator, path):
    rows = records(path)
    text = "".join(" ".join(f"{value:x}" for value in before) + "\n" for _, before, _ in rows)
    result = subprocess.run([emulator], input=text, text=True, stdout=subprocess.PIPE, check=True, timeout=300)
    answers = result.stdout.splitlines()
    if len(answers) != len(rows):
        raise compare.Broken(f"Sail gave {len(answers)} answers for {len(rows)} cases in {path}")
    for number, ((kind, before, expected), raw) in enumerate(zip(rows, answers), 1):
        got = [int(word, 16) for word in raw.split()]
        if len(got) != len(FIELDS):
            raise compare.Broken(f"incomplete Sail state for {path}, line {number}")
        for reg, seen, wanted in zip(FIELDS, got, expected):
            if seen != wanted:
                where = f"{path}, line {number}, {kind} {before[0]:08x}"
                sys.exit(f"{where}: {reg} is {seen:x} in Sail, {wanted:x} on the processor and in AnTT")
    print(f"{path}: Sail agrees with AnTT and the processor on {len(rows)} instructions, {len(KINDS)} groups")


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "record":
        record(*sys.argv[2:])
    elif len(sys.argv) >= 4 and sys.argv[1] == "check":
        for source in sys.argv[3:]:
            check(sys.argv[2], source)
    else:
        sys.exit(__doc__)
