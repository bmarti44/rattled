"""Whether a change is right so far: the repository's rules, and the tests of the AnTT crates that it touches."""

import csv
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pinned

UPSTREAM = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
# All that lies in the repository's root.
ROOT = {
    *(".agents", ".claude", ".github", ".gitignore", "AGENTS.md", "CLAUDE.md", "INTENT.md", "LICENSE", "NOTICE", "README.md"),
    *("ROADMAP.md", "SECURITY.md", "antt", "dev", "docs", "rattle", "skills", "tools", "x86-model"),
}
# Files that end in one of these words, such as `a.json` and a test's `stdout`, can't hold a comment. NOTICE speaks for them.
NO_COMMENTS = {"json", "lock", "svg", "png", "txt", "csv", "stdin", "stdout", "stderr", "status", "output"}
# A license's text stays as its owner wrote it. rattle/NOTICE names this one's years.
UNICODE_LICENSE = "rattle/library/core/src/third_party/unicode/LICENSE"


class Tree:
    """The files to check, which needn't be the ones that this script lies among."""

    def __init__(self, root, since):
        self.root = Path(root).resolve()
        self.base = self.git("merge-base", "HEAD", since).strip()
        self.files = self.names("ls-files", "--cached", "--others", "--exclude-standard")
        self.files = [file for file in self.files if (self.root / file).is_file()]
        upstream = set(self.names("ls-tree", "-r", "--name-only", UPSTREAM))
        self.ours = [file for file in self.files if file not in upstream]
        self.changed = [
            *self.names("diff", "--name-only", "--no-renames", self.base),
            *self.names("ls-files", "--others", "--exclude-standard"),
        ]

    def git(self, *arguments):
        command = ["git", "-c", "core.quotePath=false", *arguments]
        return subprocess.run(command, cwd=self.root, check=True, capture_output=True, text=True).stdout

    def lines(self, *arguments):
        return self.git(*arguments).splitlines()

    def names(self, command, *arguments):
        """File names that git lists. Without -z it puts odd ones in quotes, and no rule would know them."""
        return self.git(command, "-z", *arguments).split("\0")[:-1]

    def read(self, file):
        return (self.root / file).read_text(encoding="utf-8", errors="replace")

    def run(self, command, folder="."):
        """The command's output if it fails, and nothing if it passes."""
        env = pinned.environment()
        done = subprocess.run(command, cwd=self.root / folder, env=env, capture_output=True, text=True, errors="replace")
        return [(done.stdout + done.stderr).strip() or f"exit status {done.returncode}"] if done.returncode else []


# ---- The rules. Each gives a list of what is wrong.


def python(tree):
    files = [file for file in tree.ours if file.endswith(".py") or file == "dev"]
    ruff = [pinned.path("ruff"), "--config", tree.root / "tools/dev/ruff.toml"]
    return tree.run([ruff[0], "check", "--quiet", *ruff[1:], *files]) + tree.run(
        [ruff[0], "format", "--diff", "--quiet", *ruff[1:], *files]
    )


def shell(tree):
    files = [file for file in tree.ours if file.startswith("tools/") and tree.read(file).startswith("#!/usr/bin/env bash")]
    return tree.run([pinned.path("shellcheck"), *files]) if files else []


def rust(tree):
    """AnTT's sources that rustfmt would write differently. It says so in seconds, and a crate's tests can take an hour."""
    files = [tree.root / file for file in tree.changed if re.fullmatch(r"antt/(crates|kernels|tools)/.*\.rs", file)]
    files = [file for file in files if file.is_file() and not file.is_symlink()]
    # Rustup would let the tree's own antt/rust-toolchain.toml say which program that is, but for a version after a `+`.
    return tree.run(["rustfmt", f"+{pinned.rust()}", "--check", *files], "antt") if files else []


def workflows(tree):
    files = [file for file in tree.ours if re.fullmatch(r"\.github/workflows/.*\.yml", file)]
    return tree.run([pinned.path("actionlint"), "-shellcheck", pinned.path("shellcheck"), *files])


def root(tree):
    """Cargo and others look there for settings, and the hash that names a compiler leaves those out."""
    names = {file.split("/")[0] for file in tree.names("ls-files", "--cached", "--others", "--exclude-standard")}
    return [f"{name}: put it into a folder. The root holds only what ROOT in tools/dev/check.py lists" for name in names - ROOT]


def anchors(text):
    """The names that GitHub gives a page's headings."""
    text = re.sub(r"^```.*?^```", "", text, flags=re.MULTILINE | re.DOTALL)
    names = Counter(re.findall(r"<a (?:id|name)=\"([^\"]+)\"", text))
    for heading in re.findall(r"^#+ +(.*?)\s*$", text, re.MULTILINE):
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).lower()
        name = re.sub(r"[^\w\- ]", "", plain).replace(" ", "-")
        names[f"{name}-{names[name]}" if names[name] else name] += 1
    return names


def links(tree):
    """Links between pages, upstream's too, since moving a file breaks those."""
    wrong, known = [], {}
    for page in tree.files:
        if not page.endswith(".md") or "/third_party/" in page or "/fixtures/" in page:
            continue
        text = re.sub(r"```.*?```|`[^`\n]*`", "", tree.read(page), flags=re.DOTALL)
        for link in re.findall(r"\]\(([^()\s]+)\)", text):
            if re.match(r"[a-z]+:", link):
                continue
            file, _, anchor = link.partition("#")
            target = ((tree.root / page).parent / file).resolve() if file else (tree.root / page).resolve()
            if not target.exists():
                wrong.append(f"{page}: {link} leads nowhere")
            elif anchor and target.suffix == ".md":
                if target not in known:
                    known[target] = anchors(target.read_text(encoding="utf-8"))
                if anchor not in known[target]:
                    wrong.append(f"{page}: {link} names no heading")
    return wrong


def problems(tree):
    """Every known problem has a phase, and what is closed says by what."""
    file, wrong = "docs/known-problems.csv", []
    rows = list(csv.DictReader(tree.read(file).splitlines()))
    ids = {row["id"] for row in rows}
    if len(ids) != len(rows):
        wrong.append(f"{file}: two rows have one id")
    for row in rows:
        id, status, closed_by = row["id"], row["status"], row["closed_by"]
        if status not in ("open", "fixed", "refused", "limit", "split"):
            wrong.append(f"{file}: {id} has the status {status!r}")
        elif status == "open" and not re.fullmatch(r"[1-9]|10|11", row["phase"]):
            wrong.append(f"{file}: {id} is open and has no phase")
        elif status in ("limit", "split") and not closed_by:
            wrong.append(f"{file}: {id} is a {status} and closed_by is empty")
        elif status == "limit" and (row["silent"], row["phase"]) != ("no", "-"):
            wrong.append(f"{file}: {id} is a limit, which we state, so silent is 'no' and its phase is '-'")
        elif status in ("fixed", "refused") and not (closed_by and (tree.root / closed_by.split()[0]).exists()):
            wrong.append(f"{file}: {id} is {status}, so closed_by has to start with the path of what shows it")
        if row["silent"] == "yes" != row["blocks_1.0"]:
            wrong.append(f"{file}: {id} is silent, so it blocks 1.0")
        if None in row or None in row.values():
            wrong.append(f"{file}: {id} hasn't as many fields as the heading. A text with a comma needs quotes")
    if tree.lines("ls-tree", "--name-only", tree.base, file):
        before = {row["id"] for row in csv.DictReader(tree.lines("show", f"{tree.base}:{file}"))}
        wrong += [f"{file}: {id} is gone. A closed problem keeps its row" for id in sorted(before - ids)]
    return wrong


def notices(tree):
    """The license wants a notice in each file of upstream's that we change, also if it moved."""
    # If many files are new or gone, Git stops looking for those that moved. antt/mathlib alone had 11,491.
    moved = ["--find-renames", "-l0", "--diff-filter=MR", UPSTREAM, "--", ":(exclude)antt/mathlib"]
    changes = [line.split("\t") for line in tree.lines("diff", "--name-status", *moved)]
    return [
        f"{file}: we changed it, so it needs a line such as 'Changed by the Rattled project'"
        for file in [change[-1] for change in changes if change[0] != "R100" and change[-1] != UNICODE_LICENSE]
        if re.split("[./]", file)[-1] not in NO_COMMENTS and not re.search(r"[Cc]hanged .*\bRattled\b", tree.read(file))
    ]


def merged(tree):
    """What a merge can leave behind without a word: Git's markers, a second notice, and both forms of one change."""
    wrong, page = [], "docs/CHANGES.md"
    for file in sorted({*tree.changed} & {*tree.files}):
        text = tree.read(file)
        if re.search(r"^(<{7}|>{7}|\|{7})( |$)", text, re.MULTILINE):
            wrong.append(f"{file}: has the markers of a merge that somebody has to finish")
        if text[:3000].count("Changed by the Rattled project") > 1:
            wrong.append(f"{file}: has two lines 'Changed by the Rattled project'. Make them one")
    rows = [line.split("|") for line in tree.read(page).splitlines() if line.startswith("| ")]
    starts = Counter(row[2].strip()[:60] for row in rows if len(row) > 2)
    return wrong + [
        f"{page}: two rows start with {start!r}. Keep the newer one. If they are two changes, let them start differently"
        for start, count in starts.items()
        if count > 1
    ]


def owner(tree):
    """Only the owner changes INTENT.md. If they ask an agent to, its commit quotes them."""
    if not tree.lines("ls-tree", "--name-only", tree.base, "INTENT.md"):
        return []
    # Each commit goes in, so each counts, even if a later one takes back what it does.
    log = tree.git("log", "-z", "--full-history", "--format=%B", f"{tree.base}..HEAD", "--", "INTENT.md")
    commits = [text for text in log.split("\0") if text]
    asked = all(re.search(r'^Owner: "[^"]*\w[^"]*"', message, re.MULTILINE) for message in commits)
    if asked and not tree.lines("status", "--porcelain", "--", "INTENT.md"):
        return []
    return ['INTENT.md: only the owner changes this file. If they asked for this, quote them in the commit, as in: Owner: "words"']


def short(tree):
    count = len(tree.read("AGENTS.md").splitlines())
    return [f"AGENTS.md: {count} lines. Keep it to 60, since every agent reads all of it"] if count > 60 else []


def private(tree):
    """Nothing that names a person's machine or address goes public."""
    home = re.compile(r"(?:/Users|/home)/(?!runner\b)\w+")
    wrong = [f"{file}: names a home folder" for file in tree.ours if Path(file).suffix != ".csv" and home.search(tree.read(file))]
    # An author from outside signs with an address of their own, but what goes in is committed by us.
    for line in tree.lines("log", "--first-parent", "--format=%h %ce", f"{tree.base}..HEAD"):
        commit, address = line.split()
        if not re.search(r"\bnoreply(\.|@)github\.com$", address):
            wrong.append(f"commit {commit}: use the GitHub no-reply address")
    return wrong


def quiet(tree):
    """On GitHub, a commit's message that names an issue or a pull request puts a note on its page. We send others nothing."""
    page = re.compile(r"([\w.-]+/[\w.-]+)(?:#|/(?:issues|pull|discussions)/)\d")
    commits = [text.partition(" ") for text in tree.git("log", "-z", "--format=%h %B", f"{tree.base}..HEAD").split("\0") if text]
    return [
        f"commit {commit}: GitHub would put a note on a page of {name}. Name it in words, such as 'upstream's pull request 171'"
        for commit, _, message in commits
        for name in sorted(set(page.findall(message)) - {"bmarti44/rattled"})
    ]


def generated(tree):
    """What macOS's std has of Linux's lists is up to date. This runs our own script, which only reads the tree.

    A branch that changes the script is judged by it only once it is merged.
    """
    return own(tree, "rattle/library/std/generate-allowances.py", "macos", "--check")


def copied(tree):
    """The test that compares ARM64's rules for threads with Arm's has a copy of ours, and somebody has compared the two."""
    return own(tree, "rattle/targets/cpu/arm64/threads/tests/order.py", "copied")


def own(tree, script, *arguments):
    """Runs a script of ours if the tree has the same one, so a stranger's doesn't run."""
    same = script in tree.files and tree.read(script) == (pinned.ROOT / script).read_text(encoding="utf-8")
    return tree.run([sys.executable, "-B", pinned.ROOT / script, *arguments, tree.root / "rattle"]) if same else []


def calls(tree):
    """ARM64's compiler refuses a program whose call has no entry there, and only a run on such a machine would show it."""
    lists, table = "rattle/library/std/specs/Allows.antt", "rattle/targets/aarch64-linux/runtime/src/kernel.rt"
    names = set(re.findall(r'"(\w+)"', " ".join(re.findall(r"\bcalls_named \[([^\]]*)\]", tree.read(lists)))))
    if not names:
        return [f"{lists}: no call is found in it. Does `calls_named [` have another name now?"]
    # The runtime has a routine of its own for this one, made of several calls.
    missing = names - set(re.findall(r'"(\w+)"', tree.read(table))) - {"start_process"}
    return [f"{table}: std makes the call {name}, which has no entry here" for name in sorted(missing)]


def boundary(tree):
    """No shared package names a target, so that a new one changes no shared build file. Bazel refuses only what is declared
    in a target's folder, and the settings of `//targets:` have to be public."""
    # A target's part of the logic lies in `logic/macos`, beside Linux's. Only `targets/` may name that.
    inside = ("rattle/targets/", "rattle/logic/macos/")
    # It shows that the prover refuses the record of another target than its own, so it needs one.
    needs_another = "rattle/tests/prover/BUILD.bazel"
    # These are the same whatever the target is. x86-64 Linux's files are the shared ones.
    neutral = r"(?:all\.bzl|stated\.bzl|chosen|target|crate_files|x86_64_linux|__pkg__|__subpackages__)"
    start = r"""["'](?:@@?\w*)?//"""
    folder = re.compile(start + r"""(?:targets/|targets:(?:cpu|os)/|logic/macos\b)[^"']*""")
    setting = re.compile(start + rf"""targets:(?!{neutral}["'])[^"']*""")
    found = []
    for file in tree.files:
        if file.endswith((".bazel", ".bzl")) and not file.startswith(inside):
            for number, line in enumerate(tree.read(file).splitlines(), 1):
                line = re.sub(r"(^|\s)#.*", "", line)
                named = file != needs_another and folder.search(line)
                # What a test expects can differ for a target.
                named = named or (not file.startswith("rattle/tests/") and setting.search(line))
                if named:
                    found.append(f"{file}:{number}: {named[0][1:]} names a target. Its table in rattle/targets can do that instead")
    return found


RULES = [
    python,
    shell,
    rust,
    workflows,
    root,
    links,
    problems,
    notices,
    merged,
    owner,
    short,
    private,
    quiet,
    generated,
    copied,
    calls,
    boundary,
]


# ---- The tests


def crates(tree, path):
    """The AnTT crates that the change touches, each with the tests to run, as cargo's options."""
    files = [tree.root / file for file in tree.changed if file.startswith("antt/")]
    files = [file for file in files if not path or tree.root / path in [file, *file.parents]]
    if not files:
        return {}
    ask = ["cargo", "metadata", "--no-deps", "--format-version", "1"]
    done = subprocess.run(ask, cwd=tree.root / "antt", env=pinned.environment(), capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"FAIL {' '.join(ask)}\n{done.stderr.strip()}")
    packages = {Path(package["manifest_path"]).parent: package for package in json.loads(done.stdout)["packages"]}
    found = {}
    for file in files:
        # The nearest folder, since a crate can lie in another's.
        if package := next((packages[folder] for folder in file.parents if folder in packages), None):
            starts = {Path(target["src_path"]): target["name"] for target in package["targets"] if target["kind"] == ["test"]}
            # A test program is one file, or a folder with a main.rs.
            program = starts.get(file) or next((starts[f / "main.rs"] for f in file.parents if f / "main.rs" in starts), None)
            # All 204 test programs of the crate antt would take 25 GB to build.
            others = "--bins" if package["name"] == "antt" else ""
            found.setdefault(package["name"], set()).add(f"--test={program}" if program else others)
    # With no options, Cargo runs all of a crate's tests and the examples in its documentation.
    return {name: [] if "" in tests else sorted(tests) for name, tests in found.items()}


def test_crates(tree, tests):
    if tests and (found := tree.run(["cargo", "check", "--quiet", "--workspace"], "antt")):
        return found  # a crate that uses a touched one may not compile any more
    for name, options in tests.items():
        lint = ["cargo", "clippy", "--quiet", "--package", name, *(options or ["--all-targets"]), "--", "-D", "warnings"]
        if found := tree.run(lint, "antt") or tree.run(["cargo", "test", "--quiet", "--package", name, *options], "antt"):
            return found
    return []


def not_run(tree, touched):
    """What the change touches and isn't tested here."""
    untested = re.compile(r"(rattle/[^/]+|x86-model/[^/]+|antt/(?!crates/|kernels/|tools/agda2antt/)[^/]+)")
    parts = sorted({match[1] for match in map(untested.match, tree.changed) if match})
    return parts + (["the test programs of the crate antt"] if "--bins" in touched.get("antt", []) else [])


def main(path=None, root=pinned.ROOT, tests=True, since="origin/main", mac=False):
    if pinned.missing():
        print(f"FAIL check: {', '.join(pinned.missing())} isn't installed\n  Try: ./dev setup")
        return 1
    tree = Tree(root, since)
    if path:
        target = Path(path).resolve()
        if not target.exists() or tree.root not in [target, *target.parents]:
            print(f"FAIL check: {path} isn't a file or folder of this repository")
            return 1
        path = str(target.relative_to(tree.root)) if target != tree.root else None
    touched = crates(tree, path) if tests else {}
    with ThreadPoolExecutor() as pool:
        failures = {name: found for name, found in pool.map(lambda rule: (rule.__name__, rule(tree)), RULES) if found}
    if not failures and (found := test_crates(tree, touched)):
        failures["crates"] = found
    if not failures and tests and mac:
        import mac_compiler

        if found := mac_compiler.check(tree):
            failures["Mac compiler"] = found
    if failures:
        # Not in the tree that is checked, where a stranger's link could lead the log to any file.
        log = pinned.state() / f"check-{tree.root.name}.log"
        log.write_text("\n\n".join(f"== {name}\n" + "\n".join(found) for name, found in failures.items()), encoding="utf-8")
        print(f"FAIL {', '.join(failures)}")
        print("\n".join("\n".join(next(iter(failures.values()))).splitlines()[:30]))
        option = " --mac-compiler" if mac else ""
        print(f"  Again: ./dev check{option}{f' {path}' if path else ''}\n  All of it: {log}")
        return 1
    names = [f"{name} ({' '.join(options)})" if options else name for name, options in touched.items()]
    checked = "the rules" + (f" and the tests of {', '.join(names)}" if names else "")
    if tests and mac:
        checked += " and the program tests of the edited Mac compiler"
    commit = tree.git("rev-parse", "--short", "HEAD").strip()
    print(f"PASS {checked}, at {commit}{' with uncommitted changes' if tree.git('status', '--porcelain') else ''}")
    if tests and (parts := not_run(tree, touched)):
        if mac and "rattle/compiler" in parts:
            parts[parts.index("rattle/compiler")] += " (proofs and tests that run no program)"
        print(f"  Not tested: {', '.join(parts)}. ./dev test runs those tests on GitHub")
    return 0


if __name__ == "__main__":
    # The rules only read the files, so they are safe on a stranger's change. Tests would run its code.
    sys.exit(main(root=sys.argv[1], tests="--rules" not in sys.argv))
