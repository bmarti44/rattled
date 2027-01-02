# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One image in its three forms: each makes the same steps from nothing, and every file that they leave has to be the same.

same.run(rattle, cwd, actions, work, out, steps), where an action is the words and the environment that a build gave the step.
"""

import shutil
import sys
from pathlib import Path

from forms import FORMS, READ_LATER, differences, form_said, kinds, left_by, prepared, run as run_step, words_of, write

# A file of this size or less is kept from the first form, so that a difference can be looked at.
SMALL = 64 << 20


def first_difference(one, other):
    at = 0
    with open(one, "rb") as a, open(other, "rb") as b:
        while True:
            x, y = a.read(1 << 20), b.read(1 << 20)
            if x != y:
                i = next((i for i, (v, w) in enumerate(zip(x, y)) if v != w), min(len(x), len(y)))
                return f"byte {at + i}: {x[max(0, i - 24) : i + 24]!r} and {y[max(0, i - 24) : i + 24]!r}"
            if not x:
                return "the same bytes"
            at += len(x)


def one_pass(rattle, cwd, actions, work, out, steps, form, name, kept):
    """All steps in this form. It gives what each has left, and removes that again."""
    folder, found = work / "fresh", {}
    folder.mkdir()
    try:
        for label in steps:
            before = {it.name for it in folder.iterdir()}
            target = prepared(folder, label)
            words, env = actions[label]
            log = out / f"{name}.{label}.log"
            status = run_step([rattle, *words_of(folder, label, words)], cwd, {**env, "NAMES_FORM": form}, log)
            if status:
                print(log.read_text(errors="replace")[-3000:])
                raise SystemExit(f"{name}: {label} ended with {status}")
            form_said(log, form)
            found[label] = left_by(folder, label, before)
            write(out / f"{name}.{label}.files", found[label])
            files = [it for it in found[label].values() if it[0] == "file"]
            print(name, label, len(files), "files,", sum(it[2] for it in files), "bytes", kinds(found[label]), flush=True)
            for key, it in found[label].items():
                if it[0] != "file" or key.endswith(".oantt") or it[2] > SMALL:
                    continue
                copy = kept / label / key
                if name == FORMS[0]:
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(folder / key, copy)
                elif copy.exists() and (said := first_difference(copy, folder / key)) != "the same bytes":
                    print("DIFFERENT", name, label, key, said, flush=True)
            cache = Path(f"{target}.cache")
            if cache.exists():
                shutil.rmtree(cache)
        for ending in READ_LATER:
            where = [label for label in steps if any(key.endswith("/" + ending) for key in found[label])]
            print(name, ending, "is left by", where, flush=True)
            assert where, ending
        return found
    finally:
        shutil.rmtree(folder)


def run(rattle, cwd, actions, work, out, steps):
    kept = work / "kept"
    kept.mkdir()
    found = {form: one_pass(rattle, cwd, actions, work, out, steps, form, form, kept) for form in FORMS}
    different = {
        (form, label): keys
        for form in FORMS[1:]
        for label in steps
        if (keys := differences(found[FORMS[0]][label], found[form][label]))
    }
    for (form, label), keys in different.items():
        print("DIFFERENT", form, label, len(keys), keys[:12], flush=True)
    if different:
        # Is it the form, or does no second run of the first form leave the same either?
        again = one_pass(rattle, cwd, actions, work, out, steps, FORMS[0], "again", kept)
        for label in steps:
            keys = differences(found[FORMS[0]][label], again[label])
            print("the first form once more", label, len(keys), keys[:12], flush=True)
        raise SystemExit("the forms leave different files")
    shutil.rmtree(kept)
    for label in steps:
        print("the same in all forms:", label, len(found[FORMS[0]][label]), "entries", kinds(found[FORMS[0]][label]), flush=True)


if __name__ == "__main__":
    sys.exit("same.py is used by others")
