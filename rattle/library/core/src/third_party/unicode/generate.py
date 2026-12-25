#!/usr/bin/env -S python3 -I
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Makes tables.rt and properties.rt from the Unicode Character Database, so that they say what Rust does.

For the next version, put its FILES from https://www.unicode.org/Public/VERSION/ucd/ into a folder,
run `./generate.py FOLDER`, and set the three counts that it prints in proofs/Values/Text/Char/Properties.antt.
Then take the expected texts of rattle/tests/library/text/{unicode,escapes}.rt from a Rust compiler with that version, and
name it in the README of core and in rattle/NOTICE. The LICENSE here is Unicode's text, with the years that it has then.
"""

import re
import sys
import textwrap
from pathlib import Path

FILES = "UnicodeData.txt", "DerivedCoreProperties.txt", "PropList.txt", "SpecialCasing.txt"
CODES = 0x110000
HERE = Path(__file__).parent


def fields(path):
    """The fields of each line that isn't a comment."""
    for line in path.read_text(encoding="utf-8").splitlines():
        if line := line.split("#")[0].strip():
            yield [field.strip() for field in line.split(";")]


def having(path):
    """The characters that have each property of a file."""
    found = {}
    for codes, name, *_ in fields(path):
        first, _, last = codes.partition("..")
        found.setdefault(name, set()).update(range(int(first, 16), int(last or first, 16) + 1))
    return found


def number(text):
    return int(text, 16)


def read(folder):
    """The version, each character's byte of properties, and its other cases."""
    category, lower, upper, start = ["Cn"] * CODES, {}, {}, 0
    for code, name, kind, *_, upper_case, lower_case, _ in fields(folder / "UnicodeData.txt"):
        code = number(code)
        # A large block has a line for its first character and one for its last.
        start = start if name.endswith(", Last>") else code
        category[start : code + 1] = [kind] * (code + 1 - start)
        start = code
        if lower_case:
            lower[code] = number(lower_case)
        if upper_case:
            upper[code] = number(upper_case)

    core, listed = having(folder / "DerivedCoreProperties.txt"), having(folder / "PropList.txt")
    # What depends on a language or on the text around it is left out, as in Rust.
    special = [line for line in fields(folder / "SpecialCasing.txt") if not line[4]]
    longer = {number(line[0]): [number(code) for code in line[3].split()] for line in special}
    longer = {code: text for code, text in longer.items() if len(text) > 1}
    # char/unicode.rt has the only long lowercase itself.
    assert [line[0] for line in special if " " in line[1]] == ["0130"], "another long lowercase"
    del lower[0x130]

    # Rust's rule in `char::escape_debug_ext`, with its two exceptions. ASCII has code of its own.
    escaped = core["Default_Ignorable_Code_Point"] | core["Grapheme_Extend"] | listed["White_Space"]
    escaped |= {code for code, kind in enumerate(category) if kind in ("Cc", "Cf", "Cn", "Co", "Cs")}
    escaped -= {0xFF9E, 0xFF9F, *range(0x20, 0x7F)}

    # The bits of char/unicode.rt, from the lowest.
    bits = [
        core["Alphabetic"],
        {code for code, kind in enumerate(category) if kind[0] == "N"},
        core["Lowercase"],
        core["Uppercase"],
        # A final sigma passes over what has both, so only the next bit counts there.
        core["Cased"] - core["Case_Ignorable"],
        core["Case_Ignorable"],
        escaped,
        longer,
    ]
    properties = [0] * CODES
    for bit, codes in enumerate(bits):
        for code in codes:
            properties[code] |= 1 << bit
    upper = {code: other for code, other in upper.items() if code not in longer}
    heading = (folder / "PropList.txt").read_text(encoding="utf-8")
    return re.match(r"# PropList-([\d.]+)\.txt", heading)[1], properties, lower, upper, longer


def runs(cases):
    """Each run's word and target. A run is as long as it can be, and one of every other code has no case between."""
    words, targets, done = [], [], set()
    for first in sorted(cases):
        if first in done:
            continue
        step = 1 if first + 1 in cases else 2
        last = first
        for code in range(first + step, first + 0x80, step):
            if cases.get(code) != cases[first] + code - first or (step == 2 and code - 1 in cases):
                break
            last = code
        done.update(range(first, last + 1))
        words.append(first << 8 | (last - first) | (0x80 if step == 2 and last > first else 0))
        targets.append(cases[first])
    return words, targets


def shared(items, size):
    """The blocks of this size, each once, and which of them each place has."""
    blocks = {}
    places = [blocks.setdefault(tuple(items[at : at + size]), len(blocks)) for at in range(0, len(items), size)]
    return list(blocks), places


def flat(blocks):
    return [item for block in blocks for item in block]


def filled(words, width):
    return textwrap.fill(" ".join(words), width, initial_indent="    ", subsequent_indent="    ")


def table(name, kind, items, form="{}", width=99, visible=""):
    listed = filled([form.format(item) + "," for item in items], width)
    return f"{visible}const {name}: &[{kind}; {len(items)}] = &[\n{listed}\n];\n"


def small(items):
    return "u8" if max(items) < 0x100 else "u16"


def head(path):
    """What stands before the first table. That is written by hand, apart from the version."""
    return re.split(r"(?m)^(?:///.*\n)*(?:pub\(crate\) )?const ", path.read_text(encoding="utf-8"))[0]


def tables(lower, upper, longer):
    def pair(name, cases):
        words, targets = runs(cases)
        return (
            table(f"{name}_RUNS", "u32", words, "0x{:08x}", 119, "pub(crate) "),
            table(f"{name}_TARGETS", "u32", targets, "0x{:05x}", 119, "pub(crate) "),
        )

    lower_runs, lower_targets = pair("LOWERCASE", lower)
    words = ["".join(f"\\u{{{code:x}}}" for code in [first, *text]) for first, text in sorted(longer.items())]
    text = filled(words, 117).replace("\n", " \\\n")
    return "\n".join(
        [
            "/// The byte is the offset of the run's last code, plus 0x80 if the run has only every other one.\n" + lower_runs,
            "/// What the first of each run becomes.\n" + lower_targets,
            *pair("UPPERCASE", upper),
            "/// Each word is a character, and then the two or three of its uppercase.\n"
            f'pub(crate) const LONG_UPPERCASE: &str = "\\\n{text} ";\n',
        ]
    )


def tree(properties):
    cells, cell_of = shared(properties, 16)
    rows, row_of = shared(cell_of, 8)
    pages, page_of = shared(row_of, 32)
    print(f"{len(pages)} pages, {len(rows)} rows and {len(cells)} cells")
    words = [int.from_bytes(bytes(cell[at : at + 8]), "little") for cell in cells for at in (0, 8)]
    row_of, cell_of = flat(pages), flat(rows)
    return "\n".join(
        [
            "/// A page has 4,096 codes.\n" + table("PAGE_OF", small(page_of), page_of),
            "/// A row has 128 codes, and each page lists its 32 rows.\n" + table("ROW_OF", small(row_of), row_of),
            "/// A cell has 16 codes, and each row lists its 8 cells.\n" + table("CELL_OF", small(cell_of), cell_of),
            "/// Each cell is two words, with the first code's byte lowest.\n" + table("CELLS", "u64", words, "0x{:016x}"),
        ]
    )


def main():
    folder = Path(sys.argv[1])
    for name in FILES:
        if not (folder / name).exists():
            sys.exit(f"{folder} has no {name}")
    version, properties, lower, upper, longer = read(folder)
    for name, text in ("tables.rt", tables(lower, upper, longer)), ("properties.rt", tree(properties)):
        path = HERE / name
        start = re.sub(r"(data of Unicode )[\d.]+\d", rf"\g<1>{version}", head(path))
        path.write_text(start + text, encoding="utf-8")


if __name__ == "__main__":
    main()
