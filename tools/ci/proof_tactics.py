# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Reads what a timed check says of the calls of tactics (antt-facade/src/check/times/tactics.rs), for proof_ranking.py.

AnTT keeps the five dearest calls of each declaration of 10,000 steps or more, and whether each gave the term. All else that a
family did is in its row `rest`. The steps are AnTT's own counts and overlap nowhere. The time of a call is an estimate: its
declaration's measured elaboration, split by steps.
"""

import re

FAMILIES = ("answers", "proofs")
ROW = re.compile(r"(?:^|\s)proof-tactic-v1 (\d{1,10}) (begin|end|gave|failed|rest|declaration)\b(.*)")
WORD = r" ([\w.?-]{1,160})"
CALLS, DECLARATION = re.compile(WORD * 2 + r" (\d{1,20})" * 3), re.compile(WORD + r" (\d{1,20})" * 5 + WORD * 2)


class Block:
    def __init__(self):
        self.calls = {}  # by family, tactic and result: their number, steps and microseconds
        self.dearest = []  # elaboration and kernel in microseconds, steps, failed calls and their steps, family and name

    def fits(self, families):
        """Whether all of a family's steps and time are here."""
        for family in FAMILIES:
            sums = [sum(row[i] for key, row in self.calls.items() if key[0] == family) for i in (1, 2)]
            row = families.get(family)
            if sums != ([row[6], row[2]] if row else [0, 0]):
                return False
        return True


def blocks(lines):
    """Each check's report. A ValueError says what is wrong with one."""
    block = pid = None
    for line in lines:
        if not (found := ROW.search(line.rstrip())):
            raise ValueError("a row on tactics is damaged")
        if (found[2] == "begin") != (block is None) or (block and found[1] != pid):
            raise ValueError("rows on tactics of two checks are mixed, or one is cut off")
        if found[2] == "begin":
            block, pid, rows = Block(), found[1], 0
        elif found[2] == "end":
            if found[3] != f" {rows}":
                raise ValueError("rows on tactics are missing")
            yield block
            block = None
        elif found[2] == "declaration" and (row := DECLARATION.fullmatch(found[3])):
            family, *numbers, module, name = row.groups()
            block.dearest.append((*map(int, numbers), family, f"{module}.{name}"))
            rows += 1
        elif found[2] != "declaration" and (row := CALLS.fullmatch(found[3])) and row[1] in FAMILIES:
            # Two names can have the same short form.
            count, steps, micros = block.calls.get((row[1], row[2], found[2]), (0, 0, 0))
            block.calls[row[1], row[2], found[2]] = count + int(row[3]), steps + int(row[4]), micros + int(row[5])
            rows += 1
        else:
            raise ValueError("a row on tactics is damaged")
    if block:
        raise ValueError("rows on tactics are cut off")


def named(tactic, result):
    return "in no call that AnTT kept" if result == "rest" else f"{tactic} {'gave the term' if result == 'gave' else 'failed'}"
