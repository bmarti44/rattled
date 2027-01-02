#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""rows.py FOLDER ROWS: compares the scoped digests that the builder's two halves wrote with main and with the join: FOLDER/main-1, main-2, join-1, join-2.

Each row is a file, a group's name and its two digests. The workers write in any order, so the rows are sorted, and repeated ones stay and count. Together
the halves have to have exactly ROWS rows. Then the same comparison gets three planted differences on these rows, and has to refuse each."""
import hashlib
import re
import sys
from collections import Counter
from pathlib import Path

ROW = re.compile(r"[^\t]+\.antt\t[^\t]*\t[0-9a-f]{64}\t[0-9a-f]{64}")


def read(file):
    rows = file.read_text().split("\n")
    assert rows.pop() == "", (file, "ends within a row")
    assert all(map(ROW.fullmatch, rows)), (file, next(it for it in rows if not ROW.fullmatch(it)))
    return sorted(rows)


def differences(one, two):
    """What only one side has, with how often"""
    one, two = Counter(one), Counter(two)
    return [f"only main, {n} times: {it}" for it, n in sorted((one - two).items())] + [f"only join, {n} times: {it}" for it, n in sorted((two - one).items())]


def main(folder, wanted):
    number, all_rows = 0, []
    for half in "12":
        one, two = (read(folder / f"{arm}-{half}") for arm in ("main", "join"))
        found = differences(one, two)
        assert one and not found, (half, len(found), found[:5])
        assert one == two
        again = sum(n - 1 for n in Counter(one).values())
        text = "".join(f"{it}\n" for it in one).encode()
        print(f"half {half}: {len(one)} rows from {len({it.split(chr(9))[0] for it in one})} files, {again} of them repeat another, the same in both, sorted sha256 {hashlib.sha256(text).hexdigest()}")
        number += len(one)
        all_rows += one
    assert number == wanted, (number, "rows, not", wanted)
    all_rows.sort()
    text = "".join(f"{it}\n" for it in all_rows).encode()
    print(f"both halves: {number} rows, sorted sha256 {hashlib.sha256(text).hexdigest()}")
    # planted: one digit of a digest, a row that is missing, and one more copy of a row that is there
    last = all_rows[-1]
    digit = all_rows[:-1] + [last[:-1] + ("0" if last[-1] != "0" else "1")]
    for name, planted in {"another digit": digit, "a missing row": all_rows[1:], "a row twice": [*all_rows, last]}.items():
        found = differences(all_rows, planted)
        assert len(found) == (2 if name == "another digit" else 1), (name, found)
        print(f"planted, {name}: refused, {found[0][:90]}...")


if __name__ == "__main__":
    main(Path(sys.argv[1]), int(sys.argv[2]))
