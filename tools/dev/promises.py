"""Finds which promises a change takes back, so that a judge has to say why that is right.

Promises are contracts, specifications and expected results. New ones take nothing back, and code is
held to its promises by proofs and tests, so neither is listed. This finds the usual ways to take one
back and not every way, so whoever reads the change still looks for others.
"""

import ast
import csv
import re
from collections import Counter

# What contracts mean, what theorems say, and what tests expect: one test lies in prune/pass/selected/. Only a text in a
# crate's proofs/ is held to others.
FIXED = re.compile(r"(.*/)?(specs|tests|fixtures|prune/pass/selected)/|(?!.*/proofs/).*\.antt$")
# In a Rattle file: a comment, or a string or a character, either of which could hold what looks like code.
HIDDEN = re.compile(r"""(//[^\n]*|/\*.*?\*/)|\bb?r(#*)".*?"\2|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])'""", re.DOTALL)
# A function, whose name a macro may give; a mark that is part of a contract; a brace or a semicolon; or a clause up to
# its brace.
PART = re.compile(
    r"\bfn \$?(\w+)|#!?\[(?:total|never_panics|partial|unconfined|dialect|targets)\b[^\]\n]*\]|[{};]"
    r"|\b(?:requires|ensures|ghost|spec|total_if|panics_only_if|canceled|always)\b[^{}\n]*(?=\{)"
)
VALUE = re.compile(r"\s*=\s*(?=\{)")  # it follows the type of a ghost declaration
# A constant of the code as a contract or a specification names it, for `git grep --word-regexp`, and where the code sets it.
CITES = r"types\.([A-Za-z0-9_]+[.-])*[A-Z][A-Z0-9_]+"
CONSTANT = re.compile(r"\b(?:const|static) ([A-Z][A-Z0-9_]+)(\s*:.*?);[ \t]*$", re.DOTALL | re.MULTILINE)
# Any other part that a contract gains may ask more of callers, or replace a mark of the whole crate.
GAINS = ("ensures", "#[total", "#[never_panics", "#![total", "#![never_panics")
# What a Bazel target may change without proving or testing less.
HARMLESS = {"deps", "jobs", "large", "proof_megabytes", "test_deps", "threads", "visibility"}


def home(file):
    """The place of a file. Someone else's lies at third_party/NAME/PLACE, and a link at PLACE leads to it."""
    return re.sub(r"third_party/[^/]+/", "", file)


def closing(text, start):
    """Where the braces that open at `start` close."""
    depth = 0
    for brace in re.compile("[{}]").finditer(text, start):
        depth += 1 if brace[0] == "{" else -1
        if not depth:
            return brace.end()
    return len(text)


def without_comments(text):
    return HIDDEN.sub(lambda found: " " * len(found[0]) if found[1] else found[0], text)


def contracts(text):
    """The parts of each contract in a Rattle file, by the function's name. What stands outside of functions is under ""."""
    text = without_comments(text)
    code = HIDDEN.sub(lambda found: " " * len(found[0]), text)
    found, marks, name, at = {"": []}, [], "", 0
    while part := PART.search(code, at):
        start, at = part.span()
        if part[1]:
            name = part[1]
            found.setdefault(name, []).extend(marks)
            marks = []
        elif part[0][0] == "#":
            (found[""] if part[0][1] == "!" else marks).append(text[start:at])
        elif part[0] in "{};":
            found[""] += marks  # those of a type, for example
            marks = []
            if part[0] != ";":  # which may also stand in a parameter's type
                # After a function's name and clauses comes its body, which proofs hold to them.
                at = closing(code, start) if name and part[0] == "{" else at
                name = ""
        else:
            at = closing(code, at)
            while value := VALUE.match(code, at):
                at = closing(code, value.end())
            found[name].append(" ".join(text[start:at].split()))
    return found


def constants(text):
    """Each constant of a Rattle file, with its type and value. Several may share a name."""
    return {(name, " ".join(rest.split())) for name, rest in CONSTANT.findall(without_comments(text))}


def targets(text):
    """Each statement of a Bazel file that makes targets, by the first one's name, without what is harmless."""
    found = {}
    for statement in ast.parse(text).body:
        names = []
        for call in ast.walk(statement):
            if isinstance(call, ast.Call):
                names += [ast.unparse(word.value) for word in call.keywords if word.arg == "name"]
                call.keywords = [word for word in call.keywords if word.arg not in HARMLESS]
        if names:
            found[names[0]] = ast.unparse(statement)
    return found


def blocking(text):
    """The status of each known problem that blocks 1.0, by its id."""
    return {row["id"]: row["status"] for row in csv.DictReader(text.splitlines()) if row["blocks_1.0"] == "yes"}


def taken_back(file, old, new, cited=set):
    """What a file that was there before no longer promises. `new` is empty if the file is gone, and `cited` gives the constants
    that contracts name: they say something else once such a constant changes."""
    if FIXED.match(home(file)):
        yield file
    elif file == "docs/known-problems.csv":
        after = blocking(new)
        for name, was in blocking(old).items():
            if after.get(name) not in (was, "fixed", "refused"):
                yield f"{name}, which blocks 1.0, in {file}"
    elif file.endswith("BUILD.bazel"):
        after = targets(new)
        yield from (f"the target {name} in {file}" for name, was in targets(old).items() if after.get(name) != was)
    elif file.endswith((".rt", ".rs")):
        after = contracts(new)
        for name, parts in contracts(old).items():
            was, now = Counter(parts), Counter(after.get(name, []))
            gains = GAINS if name else (*GAINS, "ghost", "spec")
            if was - now or any(not part.startswith(gains) for part in now - was):
                yield f"{f'the contract of {name}' if name else 'a mark or a ghost declaration'} in {file}"
        sets = constants(old)
        changed = {name for name, _ in sets - constants(new)}
        cited = set(cited()) if changed else set()  # it has to read every file
        while more := {word for name, rest in sets if name in cited for word in re.findall(r"\b[A-Z][A-Z0-9_]+\b", rest)} - cited:
            cited |= more  # a constant may be made from others
        yield from (f"the contracts that rest on {name} in {file}" for name in sorted(changed & cited))
