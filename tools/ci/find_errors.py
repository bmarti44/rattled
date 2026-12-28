#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""FINDS ERRORS ONLY, PROVES NOTHING. It is for a branch trial/..., and never for main.

find_errors.py [--OPTION...] TARGET...

A crate whose proofs are refused hides the errors of all crates above it. So this changes its own checkout: in place of
each refused definition it puts an axiom that gives anything, and tests again, until no new error shows. Bazel keeps the
crates that haven't changed, so a round costs only the others. If the statement is refused, it is replaced too, and says
that the definition gives anything. Then a use of it with arguments is an error, and the user is replaced in turn. A name
that an import can't bring in is left out of it, or the whole import if there is no such module. Outside a definition, as in
a record's field, the axiom takes the place of the expression that the error underlines, wherever that declaration has it.

errors.txt has the list after each round, with the lines of the commit. An error of a later round can be there only since
a definition below it was replaced. It is marked if it names one, or opens one. Only the proofs of the TARGETs are checked,
and the contracts and lemmas of what they need. It ends red, also without an error.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tests import RATTLE, all_events, lines_of

BANNER = "FINDS ERRORS ONLY, PROVES NOTHING"
ASSUMED = "assumed_by_trial"
IMPORT = f"from TrialAssumes use {ASSUMED}"
MINUTES = 300  # for all rounds. GitHub ends the job after 350.
MODIFIERS = r"(?:(?:pub|unfoldable|abbrev|instance|private|pattern)\s+)*"
SIGNATURE = re.compile(MODIFIERS + r"([^\s:]\S*)(?:\s+\{[^}]*\})*\s+:(?=\s)")
BLOCK = re.compile(MODIFIERS + r"(?:mod\s.*?\bwhere|mutual)[ \t]*(?:--.*)?$", re.DOTALL | re.MULTILINE)
OTHER = re.compile(MODIFIERS + r"(?:from|use|mod|mutual|data|record|axiom|infix[lr]?|syntax|ruleset)\b")


def assume():
    """Gives every crate's logic a library with one axiom, and allows that axiom in each step."""
    folder = RATTLE / "trial_assumes"
    (folder / "src").mkdir(parents=True)
    head = "By the Rattled project.\n{0} SPDX-License-Identifier: Apache-2.0\n\n"
    (folder / "src/Lib.antt").write_text(
        "-- " + head.format("--") + f"axiom pub {ASSUMED} {{𝓁}} : {{A : Type 𝓁}} → A\n",  # noqa: RUF001
        encoding="utf-8",
    )
    (folder / "antt-project.json").write_text(f'{{"name": "TrialAssumes", "axioms": ["TrialAssumes.{ASSUMED}"]}}\n')
    (folder / "BUILD.bazel").write_text(
        "# " + head.format("#") + 'load("//bazel:antt.bzl", "antt_library")\n\n'
        f'antt_library(\n    name = "trial_assumes",\n    axioms = ["TrialAssumes.{ASSUMED}"],\n)\n'
    )
    # After the compiler's own libraries, since it accepts any others only there.
    last = '        "//logic/reordering": "RattleReordering",\n'
    change("bazel/BUILD.bazel", last, last + '        "//trial_assumes": "TrialAssumes",\n')
    words = "    return [word for name in ctx.attr.axioms for word in "
    added = f'    return ["--axiom", "TrialAssumes.{ASSUMED}"] + [word for name in ctx.attr.axioms for word in '
    change("bazel/proofs.bzl", words, added)


def change(file, old, new):
    text = (RATTLE / file).read_text(encoding="utf-8")
    if text.count(old) != 1:
        sys.exit(f"error: {file} doesn't have this once any more: {old}")
    (RATTLE / file).write_text(text.replace(old, new), encoding="utf-8")


def items(lines, start=0, end=None):
    """The declarations of a file, as (kind, name, start, end), and the same of each block in it.

    The kinds are signature, unfolding, clause and other.
    """
    end = len(lines) if end is None else end
    code = [i for i in range(start, end) if lines[i].strip() and not lines[i].lstrip().startswith("--")]
    if not code:
        return []
    column = indent(lines[code[0]])
    # A closing bracket may stand in the column of what it closes.
    starts = [i for i in code if indent(lines[i]) <= column and lines[i].lstrip()[0] not in "}])"]
    found = []
    for first, after in zip(starts, [*starts[1:], end]):
        last = max(i for i in code if first <= i < after) + 1
        text = "\n".join(lines[first:last]).strip()
        if block := BLOCK.match(text):
            head = first + text[: block.end()].count("\n") + 1
            found.append(("other", None, first, head))
            found += items(lines, head, after)
        elif text.startswith("unfolding"):
            found.append(("unfolding", None, first, last))
        elif OTHER.match(text):
            found.append(("other", None, first, last))
        elif name := SIGNATURE.match(text):
            found.append(("signature", name[1], first, last))
        else:
            found.append(("clause", None, first, last))
    return found


def indent(line):
    return len(line) - len(line.lstrip())


def definition(lines, line):
    """The (name, statement, clauses, end) of the definition that has this line, or why it is in none.

    `statement` and `clauses` are where those start. An `unfolding` line is with the clauses.
    """
    found = None
    for kind, name, start, end in items(lines):
        if kind in ("signature", "other"):
            if found and found[1] <= line < found[3]:
                break
            found = (name, start, end, end) if kind == "signature" else None
        elif found:
            found = (*found[:3], end)
    if not (found and found[1] <= line < found[3]):
        return "it is in no definition"
    return found if found[2] < found[3] else f"`{found[0]}` has no clauses beside its statement"


def without_name(lines, line, column):
    """The (name, start, end, text) of the import at this place, and its text without the name there. None if there is none."""
    for kind, _, start, end in items(lines):
        text = " ".join(each.strip() for each in lines[start:end])
        if start <= line < end and kind == "other" and re.match(r"(?:pub )?from \S+(?: \{[^}]*\})? use ", text):
            head, _, names = text.partition(" use ")
            names, here = [name.strip() for name in names.split(",")], lines[line][column:]
            left = [name for name in names if not re.match(re.escape(name) + r"(?:,|\s*$)", here)]
            if not left or left == names:
                return (head.split()[-1], start, end, "")
            return (next(name for name in names if name not in left), start, end, f"{head} use {', '.join(left)}")
    return None


def without_expression(lines, line, column, text):
    """The declaration around this place with ASSUMED for the expression that the error underlines, as (what, start, end, lines).

    None if it isn't a whole expression on one line, or if it is ASSUMED already.
    """
    marked = re.search(r"^ *\|( *)(\^+)$", text, re.MULTILINE)
    what = lines[line][column : column + len(marked[2])] if marked else ""
    if not what or ASSUMED in what or any(what.count(a) != what.count(b) for a, b in ("()", "{}", "[]")):
        return None
    for kind, _, start, end in items(lines):
        if start <= line < end and kind == "other":
            whole = re.compile(r"(?<![^\s(){}\[\],])" + re.escape(what) + r"(?![^\s(){}\[\],;])")
            return (what, start, end, [whole.sub(ASSUMED, each) for each in lines[start:end]])
    return None


class Error:
    def __init__(self, crate, text, number):
        self.crate, self.text, self.round = crate, text, number
        self.because, self.name, self.outcome, self.others = [], None, None, 0
        place = re.search(r"^\s*--> (?:bazel-out/[^/]+/bin/)?(.+?):(\d+):(\d+)$", text, re.MULTILINE)
        self.file, self.line, self.column = (place[1], int(place[2]), int(place[3])) if place else ("", 0, 0)
        self.place = (self.file, self.line, self.column)
        self.key = (*self.place, text.partition("\n")[0])

    def __str__(self):
        lines = [line[:600] for line in self.text.splitlines()[:16]]
        what = f"`{self.name}`: {self.outcome}" if self.name else self.outcome
        marks = [f"MAYBE ONLY BECAUSE THESE WERE REPLACED: {', '.join(self.because)}"] if self.because else []
        if self.others:
            lines.append(f"      AND {self.others} MORE ERRORS HERE, such as in another case. The log has them")
        return "\n".join([f"{self.file}:{self.line}:{self.column}, round {self.round}. {what}", *marks, *lines])


def errors_of(crate, output, number):
    """What a step printed as errors, but for those that only say that another module has one."""
    texts = re.split(r"^(?=error: )", "\n".join(output), flags=re.MULTILINE)[1:]
    texts = [re.split(r"^(?:found \d+ errors?|warning: .*|note: .*)$", text, flags=re.MULTILINE)[0].rstrip() for text in texts]
    others = re.compile(r"error: module `[^`]*`: (?:has errors|rests on module)")
    return [Error(crate, text, number) for text in texts if not others.match(text)]


class Trial:
    def __init__(self, options, targets):
        self.options, self.targets, self.ends = options, targets, time.monotonic() + MINUTES * 60
        self.errors, self.steps, self.tests, self.why = {}, {}, {}, "it was stopped"
        self.commits = {}  # the lines of each file before a change
        self.replaced, self.hopeless = {}, set()  # by file and name. The first has its line and the round

    def test(self, number):
        """Runs one round, and returns the errors that no round before it showed."""
        events = Path("events.json").resolve()
        events.write_text("", encoding="utf-8")
        command = ["bazelisk", "test", "--noshow_progress", "--keep_going", "--norun_validations", *self.options]
        command += [f"--build_event_json_file={events}", "--build_event_publish_all_actions", *self.targets]
        left = max(1, int(self.ends - time.monotonic()))
        self.status = subprocess.run(["timeout", "--kill-after=1m", f"{left}s", *command], cwd=RATTLE).returncode
        found, failed = [], 0
        for event in all_events(events):
            if summary := event.get("testSummary"):
                self.tests[event["id"]["testSummary"]["label"]] = summary["overallStatus"]
            if action := event.get("action"):
                crate = event["id"]["actionCompleted"].get("label", "")
                step, passed = action.get("type", ""), action.get("success", False)
                if step.startswith("Rattle"):
                    self.steps.setdefault(crate, {})[step.removeprefix("Rattle")] = passed
                if not passed:
                    failed += 1
                    found += errors_of(crate, lines_of(action.get("stderr")), number) or [
                        Error(crate, f"error: {step} failed without one of the compiler's errors, so read the log", number)
                    ]
        self.failed = failed
        new = {}
        for error in found:
            if error.place in new:
                new[error.place].others += 1
            elif error.key not in self.errors:
                new[error.place] = self.errors[error.key] = error
        return list(new.values()), found

    def mend(self, error):
        """Replaces the definition that has the error. Returns whether it changed a file."""
        file = RATTLE / error.file
        if not error.file.endswith(".antt") or not file.is_file():
            error.outcome = "NOT REPLACED, since it is in no file of AnTT that is in the commit"
            return False
        lines = file.read_text(encoding="utf-8").split("\n")
        own = self.commits.setdefault(error.file, lines[:])
        found = definition(own, error.line - 1)
        if isinstance(found, str) and (left := without_name(lines, error.line - 1, error.column - 1)):
            error.name, start, end, text = left
            margin = " " * indent(lines[start])
            lines[start:end] = [margin + text if text else ""] + [""] * (end - start - 1)
            self.replaced[error.file, error.name.split(" as ")[-1]] = (None, error.round)
            error.outcome = "left out of the import" if text else "this import is left out"
            file.write_text("\n".join(lines), encoding="utf-8")
            return True
        if isinstance(found, str) and (left := without_expression(lines, error.line - 1, error.column - 1, error.text)):
            error.name, start, end, text = left
            if ASSUMED in error.text:
                error.because = [f"it names {ASSUMED}, so one that it uses"]
            if text != lines[start:end] and lines[0].startswith(("--", IMPORT)):
                lines[start:end], lines[0] = text, IMPORT
                error.outcome = "this expression is replaced in the declaration around it"
                file.write_text("\n".join(lines), encoding="utf-8")
                return True
        if isinstance(found, str):
            error.outcome = f"NOT REPLACED, since {found}"
            return False
        name, statement, clauses, end = found
        error.name, key = name, (error.file, name)
        in_statement = error.line - 1 < clauses
        if key in self.hopeless:
            error.outcome = "NOT REPLACED, since that failed before"
            return False
        if not lines[0].startswith(("--", IMPORT)):
            error.outcome = "NOT REPLACED, since the file has no comment on its first line, where the import would go"
            return False
        opened = [line for line in own[statement:end] if line.lstrip().startswith("unfolding")]
        words = set(re.split(r"[\s`(){},;.]+", error.text + " " + " ".join(opened)))
        error.because = sorted({other for (_, other), (_, since) in self.replaced.items() if since < error.round} & words - {name})
        if ASSUMED in error.text and not error.because:
            error.because = [f"it names {ASSUMED}, so one that it uses"]
        before, since = self.replaced.get(key, (None, 0))
        if since == error.round and (before == statement or not in_statement):
            error.outcome = "replaced, as an error beside this one asked for"
            return False
        if before == statement or (before and not in_statement):
            lines[statement:end] = own[statement:end]
            del self.replaced[key]
            self.hopeless.add(key)
            error.outcome = "NOT REPLACED, since this is about what replaced it. So its own text is back"
        else:
            # As many lines as before, so that each error has the commit's line.
            start, margin = clauses, " " * indent(lines[statement])
            text = [f"{margin}{name} = {ASSUMED}"]
            if in_statement:
                start, public = statement, "pub " if re.match(r"\s*" + MODIFIERS + r"(?<=pub )", lines[statement]) else ""
                text = [f"{margin}{public}{name} {{of_trial}} : {{A : Type of_trial}} → A", *text]
            lines[start:end] = text + [""] * (end - start - len(text))
            lines[0] = IMPORT
            self.replaced[key] = (start, error.round)
            error.outcome = "replaced, WITH ITS STATEMENT" if in_statement else "replaced"
        file.write_text("\n".join(lines), encoding="utf-8")
        return True

    def report(self, number):
        minutes = MINUTES - int(self.ends - time.monotonic()) // 60
        lines = [BANNER, "", f"{len(self.errors)} errors after round {number}, {minutes} minutes. The end: {self.why}.", ""]
        for crate in sorted({error.crate for error in self.errors.values()}):
            lines += [f"## {crate}", ""]
            own = [error for error in self.errors.values() if error.crate == crate]
            for error in sorted(own, key=lambda error: (error.file, error.line, error.column)):
                lines += [str(error), ""]
        lines.append("## What was reached, with the assumptions")
        for target in self.targets:
            folder = target.partition(":")[0]
            steps = {}
            for crate, each in self.steps.items():
                if crate.partition(":")[0] == folder:
                    steps |= each
            words = ", ".join(f"{step} {'passes' if ok else 'fails'}" for step, ok in sorted(steps.items()))
            words = words or ("no step of Rattle" if target in self.tests else "NOT REACHED")
            lines.append(f"{target}: {words}. The test: {self.tests.get(target, 'NO STATUS')}")
        lines += ["", BANNER]
        text = "\n".join(lines) + "\n"
        Path("errors.txt").write_text(text, encoding="utf-8")
        print(text, flush=True)

    def run(self):
        number = 0
        while True:
            number += 1
            print(f"== round {number}", flush=True)
            new, all_found = self.test(number)
            changed = [self.mend(error) for error in new]
            # An error that shows again was undone or can't be replaced. It needs no other round.
            if time.monotonic() > self.ends:
                self.why = "the time is over"
            elif not self.status:
                self.why = "all passes with the assumptions"
            elif not self.failed:
                self.why = f"NOT ALL WAS TESTED. No step failed, but Bazel ended with status {self.status}, so read the log"
            elif not any(changed):
                self.why = f"nothing new can be replaced, and {len(all_found)} errors are left"
            else:
                self.why = "it goes on"
                self.report(number)
                continue
            return self.report(number)


def main(*words):
    print(BANNER, flush=True)
    if not os.environ.get("GITHUB_REF", "").startswith("refs/heads/trial/"):
        return "error: this changes its checkout and proves nothing, so it runs only on GitHub, on a branch trial/..."
    options, targets = ([word for word in words if word.startswith("--") is wanted] for wanted in (True, False))
    if not targets:
        return "error: name the targets"
    assume()
    Trial(options, targets).run()
    return BANNER


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
