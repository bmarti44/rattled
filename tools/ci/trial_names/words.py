# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""What the one image says of wrong programs, and of a program whose files change under a warm cache, in each of its forms.

words.run(rattle, cwd, words, env, work, out, forms, rounds), where `words` are those of a build's logic step and `env` its environment.
"""

import shutil
from contextlib import contextmanager
from pathlib import Path

from forms import differences, form_said, listing, run as run_step, write

EITHER = object()
NATURALS = "from Prim.Native.Nat use ℕ, suc, ◌+◌\nfrom std.Path use ◌≡◌, refl\n"
MAIN = "fn main() {}\n"
SPECS = "Rattle.app.specs"


def nested(levels, before, middle, after):
    return before * levels + middle + after * levels


# name: (the program, the files of specs/, the words that the refusal has to have; None: it is accepted; EITHER: that depends on the machine)
REFUSED = {
    "accepted": (MAIN, {"Lib": NATURALS + "one : ℕ\none = 1\n"}, None),
    # names and spellings
    "unknown name": (MAIN, {"Lib": NATURALS + "one : ℕ\none = onne\n"}, "onne"),
    "a name like another": (MAIN, {"Lib": NATURALS + "seven : ℕ\nseven = 7\neight : ℕ\neight = suc sevn\n"}, "sevn"),
    "imported, not exported": (MAIN, {"Lib": f"pub mod A\nfrom {SPECS}.A use eight\n", "A": NATURALS + "pub seven : ℕ\nseven = 7\n"}, "eight"),
    "twice in a file": (MAIN, {"Lib": NATURALS + "one : ℕ\none = 1\none : ℕ\none = 2\n"}, "one"),
    "a constructor of two types": (
        MAIN,
        {"Lib": NATURALS + "data One : Type 0 where\n  same : One\ndata Two : Type 0 where\n  same : ℕ → Two\nit : ℕ\nit = same\n"},
        "same",
    ),
    "a constructor named like a definition": (MAIN, {"Lib": NATURALS + "same : ℕ\nsame = 1\ndata One : Type 0 where\n  same : One\n"}, "same"),
    "a name from two modules": (
        MAIN,
        {
            "Lib": f"pub mod A\npub mod B\n{NATURALS}from {SPECS}.A use *\nfrom {SPECS}.B use *\nit : ℕ\nit = seven\n",
            "A": NATURALS + "pub seven : ℕ\nseven = 7\n",
            "B": NATURALS + "pub seven : ℕ\nseven = 8\n",
        },
        "seven",
    ),
    # real elaboration
    "a wrong type": (MAIN, {"Lib": NATURALS + "one : ℕ\none = refl\n"}, "one"),
    "a wrong proof": (MAIN, {"Lib": NATURALS + "same : 1 ≡ 2\nsame = refl\n"}, "2"),
    "a variable named like a module": (
        MAIN,
        {"Lib": f"pub mod Sizes\n{NATURALS}from {SPECS}.Sizes use seven\nsame : (Sizes n : ℕ) → Sizes + n ≡ seven\nsame Sizes n = refl\n", "Sizes": NATURALS + "pub seven : ℕ\nseven = 7\n"},
        "Sizes",
    ),
    "a tactic finds nothing": (MAIN, {"Lib": NATURALS + "same : (n : ℕ) → n ≡ suc n\nsame n = omega\n"}, "omega"),
    "a wrong lemma under a right program": (
        "fn seven() -> u8 ensures { result ≡ 7 } { 7 } " + MAIN,
        {"Lib": NATURALS + "same : (n : ℕ) → n + 1 ≡ n\nsame n = refl\n"},
        "same",
    ),
    # what a module takes
    "no argument for a module": (MAIN, {"Lib": f"pub mod A\n{NATURALS}from {SPECS}.A use it\nhere : ℕ\nhere = suc it\n", "A": "from Prim.Native.Nat use ℕ\nmod A (n : ℕ) where\npub it : ℕ\nit = n\n"}, "it"),
    "an argument too many": (MAIN, {"Lib": f"pub mod A\n{NATURALS}from {SPECS}.A 3 use it\nhere : ℕ\nhere = it\n", "A": NATURALS + "pub it : ℕ\nit = 1\n"}, "A"),
    "a wrong argument for a module": (
        MAIN,
        {"Lib": f"pub mod A\n{NATURALS}from {SPECS}.A ℕ use it\nhere : ℕ\nhere = it\n", "A": "from Prim.Native.Nat use ℕ\nmod A (n : ℕ) where\npub it : ℕ\nit = n\n"},
        "A",
    ),
    # goals of a program
    "a goal without an answer": ("fn f(a: u8) -> u8 { a / 2 + 1 }\n" + MAIN, {}, "has goals that proofs/"),
    "a wrong contract": ("fn f() -> u8 ensures { result ≡ 3 } { 7 }\n" + MAIN, {}, "f"),
    # limits
    # The first is too deep to read, the second to elaborate. The limit is the stack's, so it isn't at the same depth on each machine.
    "the limit of depth": (MAIN, {"Lib": NATURALS + "deep : ℕ\ndeep = " + nested(3_000_000, "suc (", "0", ")") + "\n"}, "deeper than the reader can follow"),
    **{
        f"the limit of depth, {levels} operators": (MAIN, {"Lib": NATURALS + "deep : ℕ\ndeep = " + nested(levels, "1 + (", "0", ")") + "\n"}, wanted)
        for levels, wanted in ((300_000, EITHER), (400_000, EITHER), (600_000, EITHER), (900_000, EITHER), (3_000_000, "nested deeper than"))
    },
    "the limit of a search": (MAIN, {"Lib": NATURALS + "same : (a b c : ℕ) → a + b ≡ c → c ≡ a + b\nsame a b c p = search steps 1\n"}, "search"),
}

A = NATURALS + "pub seven : ℕ\nseven = 7\n"
LATER = "pub mod A\npub mod B\npub mod C\n"
C = NATURALS + "pub apart : (n : ℕ) → n ≡ n\napart n = refl\n"
TAKES = "from Prim.Native.Nat use ℕ\nmod A (n : ℕ) where\n" + NATURALS.replace("ℕ, ", "") + "pub seven : ℕ\nseven = n\n"


def user(line, name="seven"):
    return f"{NATURALS}from {SPECS}.A {line}\npub same : ℕ\nsame = suc {name}\n"


FIRST = {"Lib": LATER, "A": A, "B": user("use seven"), "C": C}
SECOND = {"Lib": LATER, "A": TAKES, "B": user("7 use seven"), "C": C}
# name: (files, the files after the change, words of the refusal; None: it is accepted)
CHANGED = {
    "an imported name is spelled otherwise": (FIRST, {**FIRST, "A": A.replace("seven", "septem")}, "seven"),
    "so is its use": (FIRST, {**FIRST, "A": A.replace("seven", "septem"), "B": user("use septem", "septem")}, None),
    "it is imported under another name": (FIRST, {**FIRST, "B": user("use seven as septem", "septem")}, None),
    "another has come before it": (FIRST, {**FIRST, "A": NATURALS + "pub five : ℕ\nfive = 5\n" + A[len(NATURALS) :]}, None),
    "a constructor has its name too": (FIRST, {**FIRST, "A": A + "pub data Odd : Type 0 where\n  seven : Odd\n"}, "seven"),
    "the module takes a number now": (FIRST, {**FIRST, "A": TAKES}, "seven"),
    "the module takes a number, and is given one": (FIRST, SECOND, None),
    "the module takes none any more": (SECOND, {**SECOND, "A": A}, "A"),
    "the module takes two": (SECOND, {**SECOND, "A": TAKES.replace("(n : ℕ)", "(n m : ℕ)")}, "seven"),
    "the module is given another number": (SECOND, {**SECOND, "B": user("8 use seven")}, None),
    "the parameter has another name": (SECOND, {**SECOND, "A": TAKES.replace("(n : ℕ)", "(k : ℕ)").replace("= n", "= k")}, None),
    "the parameter has another type": (SECOND, {**SECOND, "A": TAKES.replace("(n : ℕ)", "(n : Type 0)").replace("= n", "= 7")}, "A"),
}


class Words:
    def __init__(self, rattle, cwd, words, env, work, out):
        self.rattle, self.cwd, self.env, self.work, self.out = rattle, cwd, env, work, out
        # the folders of the logic, with the hashes that they have to have
        pairs = list(zip(words, words[1:], strict=False))
        self.logic = [it for pair in pairs if pair[0] in ("--logic", "--logic-hashes") for it in pair]
        assert self.logic.count("--logic-hashes") == 1 and self.logic.count("--logic") > 20
        self.checked = work / "words-logic"
        self.threads = words[words.index("--threads") + 1]
        self.red = []

    @contextmanager
    def goes_on(self, name):
        """A case that is red is told, and the others still run. `run` fails at the end."""
        try:
            yield
        except AssertionError as error:
            self.red.append(name)
            print("RED", name, str(error)[-3000:], flush=True)

    def check_logic(self, form, words):
        words = list(words)
        words[words.index("--output") + 1] = str(self.checked)
        self.checked.mkdir()
        log = self.work / "words.log"
        assert run_step([self.rattle, *words], self.cwd, {**self.env, "NAMES_FORM": form}, log) == 0, log.read_text()[-2000:]

    def theorem(self, form, folder, program, files):
        """Writes the program's files and checks them. It gives the status and all words but the line that says the form."""
        source = self.work / "words-source"
        shutil.rmtree(source, ignore_errors=True)
        source.mkdir()
        (source / "main.rt").write_text(program)
        given = []
        for name, text in files.items():
            (source / f"{name}.antt").write_text(text)
            given += ["--spec", f"{name}.antt={source / name}.antt"]
        command = [
            *(self.rattle, "theorem", "--crate-name", "app", "--library-crates", "app", "--threads", self.threads),
            *("--output", folder / "app.theorem", *self.logic, "--checked-logic", self.checked, *given, "--untracked", source / "main.rt"),
        ]
        log = self.work / "words.log"
        status = run_step(command, self.cwd, {**self.env, "NAMES_FORM": form}, log)
        form_said(log, form)
        text = log.read_text(errors="replace").replace(f"names-form {form}\n", "")
        return status, text.replace(str(folder), "FOLDER")

    def judged(self, what, status, text, wanted):
        """Whether it has ended as it has to, and why."""
        if wanted is EITHER and status == 1:
            wanted = "nested deeper than"
        if wanted is None or wanted is EITHER:
            assert status == 0, (what, status, text[-3000:])
        else:
            assert status == 1 and wanted in text and "compiler bug" not in text and "panicked" not in text, (what, status, text[-3000:])


def fresh(path):
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir()
    return path


def refusals(it, forms, only):
    for name, (program, files, wanted) in REFUSED.items():
        if only and not any(word in name for word in only):
            continue
        with it.goes_on(name):
            said = {}
            for form in forms:
                said[form] = it.theorem(form, fresh(it.work / "words-output"), program, files)
                (it.out / f"refused.{name.replace(' ', '-').replace(',', '')}.{form}").write_text(f"{said[form][0]}\n{said[form][1]}")
                it.judged(name, *said[form], wanted)
            assert all(said[form] == said[forms[0]] for form in forms), (name, said)
            print("the same words in all forms:", name, "| status", said[forms[0]][0], "|", len(said[forms[0]][1]), "characters", flush=True)


def module_files(folder, module):
    found = [path for path in folder.rglob("*.oantt") if path.name == f"Rattle-app-specs.{module}.oantt"]
    return {str(path.relative_to(folder)): path.stat().st_mtime_ns for path in found}


def warm(it, forms, only):
    for name, (files, changed, wanted) in CHANGED.items():
        if only and not any(word in name for word in only):
            continue
        with it.goes_on(name):
            said = {}
            for form in forms:
                cache = fresh(it.work / "words-warm")
                it.judged(name + ", at first", *it.theorem(form, cache, MAIN, files), None)
                untouched = module_files(cache, "C")
                assert untouched, [str(path) for path in cache.rglob("*.oantt")][:20]
                after = it.theorem(form, cache, MAIN, changed)
                reused = module_files(cache, "C") == untouched
                anew = fresh(it.work / "words-output")
                alone = it.theorem(form, anew, MAIN, changed)
                it.judged(name, *alone, wanted)
                assert after == alone, (name, form, "the warm cache says something else", after, alone)
                one, other = listing(cache), listing(anew)
                unlike = [key for key in differences(one, other) if key in other]
                stale = [key for key in one if key not in other]
                said[form] = (alone, other)
                print("warm as fresh:", name, form, "| status", alone[0], "| C reused:", reused, "| files unlike:", unlike[:4], "| left over:", len(stale), flush=True)
                assert reused, (name, form, "nothing came from the cache")
                if wanted is None:
                    assert not [key for key in unlike if "/" not in key], (name, form, unlike)
            assert all(said[form][0] == said[forms[0]][0] for form in forms), (name, "other words", said)
            for form in forms[1:]:
                apart = differences(said[forms[0]][1], said[form][1])
                assert not apart, (name, form, apart[:8])


def run(rattle, cwd, words, env, work, out, forms, only=()):
    it = Words(rattle, cwd, words, env, work, out)
    it.check_logic(forms[0], words)
    refusals(it, forms, only)
    warm(it, forms, only)
    assert not it.red, ("red", it.red)
    for name in ("words-logic", "words-source", "words-output", "words-warm"):
        shutil.rmtree(work / name, ignore_errors=True)
    write(out / "words.done", sorted([*REFUSED, *CHANGED]))
