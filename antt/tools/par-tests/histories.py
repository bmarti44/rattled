"""The builder lists the cases before the division. The last job checks what actually finished.

    histories.py list PROGRAMS SHA256 REQUIRED
    histories.py check REQUIRED PARTS ACCOUNT...

There is no input from the division into starts or the estimates of their costs. Each ordinary
case is a test named by the executable. For the large oracles also check the precise edit
(including its replacement and worker), chain or file against the sources of this checkout.
"""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = "incremental_oracle_every_edit_of_the_fixture"
BROKEN = "incremental_oracle_edits_behind_a_broken_proof"
TICKET = "tests::edits::every_edit_with_a_ticket_for_each_place"
PRINT = "tests::print::the_prints_of_the_accepted_fixtures_and_the_library_read_back"
BUILD = "tests::build::every_group_of_the_fixtures_and_the_library_is_rebuilt_the_same"
WALK = "tests::term_names::the_walk_of_a_file_and_the_scope_checker_agree"
# The ordinary Linux jobs set ANTT_ORACLE_THREADS. The other gates keep the oracle's default.
WORKERS = 4
PARTS = {FIXTURE: 4, BROKEN: 2, TICKET: 2, PRINT: 2, BUILD: 2, WALK: 2}
PIECES = {f"{name}_{i + 1}" for name, parts in PARTS.items() for i in range(parts)}

# Programs with neither a test harness nor their own --list and --logfile. Require the last line
# of the parent process as well as a successful exit, even for a program which exits in its children.
BARE = {
    "antt-process-sys:copies": r"copies: ok" if sys.platform == "linux" else r"this system makes no copies of a process",
    "antt-terms:no_room_for_the_large_stack": r"no_room_for_the_large_stack: ok",
    "antt-elab:uncaught_limit": r"uncaught_limit: ok",
    "antt:one_session_oracle": (
        r"ONE-SESSION-ORACLE: [1-9]\d* checks of a project in one session said and left "
        "what a check of each library by itself does"
    ),
}


def histories():
    """Serial numbers in the fixture and behind a broken proof start at one. Ticket indices start at zero."""
    cases = {piece: [] for piece in sorted(PIECES)}

    def add(name, index, case):
        cases[f"{name}_{index % PARTS[name] + 1}"].append(case)

    edits = ROOT / "fixtures/surface/libraries/incr/EDITS.jsonl"
    # The unpartitioned oracle at 4425895ff, seed 1, on the text after the first edit.
    # Each line is [chain number, file, kind, site, byte start, byte end, replacement].
    # Do not use a draw from the program under test to decide what it should have drawn.
    draws = Path(__file__).with_name("second-edits.jsonl").read_text().splitlines()
    chain = 0
    for index, line in enumerate(edits.read_text().splitlines()):
        edit = json.loads(line)
        tail = [edit[k] for k in ("site", "start", "end", "text")]
        file, kind = edit["file"], edit["kind"]
        worker = index % 6
        add(TICKET, worker, [worker, index, file, kind, *tail])
        serial = index + 1
        worker = serial % WORKERS
        first = [file, kind, *tail]
        add(FIXTURE, worker, [worker, serial, None, [first]])
        if kind == "body-retyped":
            for second, same in (("comment", True), ("comment", False), ("body-retyped", False)):
                chain += 1
                worker = chain % WORKERS
                number, *draw = json.loads(draws[chain - 1])
                if number != chain or len(draw) != 6 or draw[1] != second or (same and draw[0] != file):
                    raise ValueError(f"wrong reference draw for chain {chain}")
                add(BROKEN, worker, [worker, chain, same, [first, draw]])
    if len(draws) != chain:
        raise ValueError("the second edits do not cover exactly the broken-proof chains")

    for name in (PRINT, WALK, BUILD):
        roots = ["fixtures/surface/accept", "lib/src"]
        if name == BUILD:
            roots.extend(["fixtures/surface/reject", "fixtures/surface/report"])
        # Rust sorts Path by component, not by the bytes of the joined string.
        paths = sorted(p for root in roots for p in (ROOT / root).rglob("*.antt") if p.is_file())
        for index, path in enumerate(paths):
            add(name, index, str(path.relative_to(ROOT)))
    if not all(cases.values()):
        raise ValueError("an empty set of histories")
    return cases


def program_id(p):
    return f"{p['name']} ({p['shown']})"


def listed(p, *more):
    lines = subprocess.check_output([p["program"], "--list", "--format", "terse", *more], cwd=p["folder"], text=True).splitlines()
    names = {line.rpartition(": ")[0] for line in lines if line.endswith((": test", ": benchmark"))}
    if len(names) != len(lines):
        raise ValueError(f"{p['name']} listed a duplicate or an unknown kind of test")
    return names


def digests(text):
    """One hash per archive, in the builder's order. Never reuse a scalar for every share."""
    values = json.loads(text)
    if not isinstance(values, list) or not values:
        raise ValueError("expected the builder's list of archive digests")
    if not all(isinstance(s, str) and re.fullmatch("[a-f0-9]{64}", s) for s in values):
        raise ValueError("missing or invalid digest of the programs")
    return values


def required(programs, sha256):
    sha256 = digests(sha256)
    extra = Path(__file__).with_name("landing-skip-tests.txt")
    include = {}
    for line in extra.read_text().splitlines():
        if line.startswith("["):
            targets = include[line.strip("[]")] = set()
        elif line and not line.startswith("#"):
            targets.add(line)

    cases = {}
    for p in programs:
        key = program_id(p)
        if key in cases:
            raise ValueError(f"two programs named {key}")
        if not p["harness"] and p["name"] != "antt:walks_oracle":
            if p["name"] not in BARE:
                raise ValueError(f"no completion check for {key}")
            cases[key] = [p["name"]]
            continue
        tests, ignored = listed(p), listed(p, "--ignored")
        more = include.pop(p["name"], set())
        if not more <= ignored <= tests:
            raise ValueError(f"inconsistent ignored tests in {key}")
        cases[key] = sorted(tests - ignored | more)
    if include or not {t for names in cases.values() for t in names} >= PIECES:
        raise ValueError("the programs lack required tests")
    # A share names whole programs by target and source, split ones by target alone.
    # Keep both from the builder. Target names can themselves contain parentheses.
    targets = {program_id(p): p["name"] for p in programs}
    return {"sha256": sha256, "programs": targets, "cases": cases, "histories": histories()}


def evidence(completed, sha256):
    logs = {}
    for p in completed:
        if "records" in p:
            [test] = p["tests"]
            if test in logs:
                raise ValueError(f"two starts of {test}")
            logs[test] = p["records"]
    return {"sha256": sha256, "ran": [[p["id"], p["ran"]] for p in completed], "histories": logs}


def ordered(rows):
    # Workers may finish in either order. Within each worker even a permutation is wrong.
    # Files have no order or shared state.
    return json.dumps(sorted(rows, key=lambda row: row[0] if isinstance(row, list) else row))


def check_share(expected, account):
    """Match this machine's completions to its own assignment before pooling the shares."""
    here = account["here"]
    whole = []
    split = {target: [] for target in here if target}
    targets = expected["programs"]
    for target in split:
        if list(targets.values()).count(target) != 1:
            raise ValueError(f"missing or ambiguous split program {target}")
    logs = set()
    for key, names in account["ran"]:
        if key not in targets:
            raise ValueError(f"unknown program {key}")
        target = targets[key]
        if target in split:
            if not names:
                raise ValueError(f"empty start of {key}")
            split[target].extend(names)
        else:
            whole.append(key)
            if sorted(names) != expected["cases"][key]:
                raise ValueError(f"incomplete or different tests of {key}")
        for test in names:
            if test in expected["histories"]:
                if names != [test] or test not in expected["cases"][key]:
                    raise ValueError(f"wrong start for {test}")
                logs.add(test)
    if sorted(whole) != here[""] or any(sorted(names) != here[target] for target, names in split.items()):
        raise ValueError(f"completions differ from the assignment of share {account['share']}")
    if logs != account["histories"].keys():
        raise ValueError(f"history logs differ from the completed tests of share {account['share']}")


def division(machines, plans):
    """Commit to every share before starting any test. The last job has each actual assignment separately."""
    given = [p["here"] for p in sorted(plans, key=lambda p: p["share"])]
    digest = hashlib.sha256(json.dumps([machines, given], sort_keys=True).encode()).hexdigest()
    return {"machines": machines, "sha256": digest}


def check(expected, parts, accounts):
    if parts < 1 or sorted(a["share"] for a in accounts) != [[i + 1, parts] for i in range(parts)]:
        raise ValueError(f"expected one account for each of {parts} shares")
    plan = division(accounts[0]["division"]["machines"], accounts)
    if any(a["division"] != plan for a in accounts):
        raise ValueError("the shares disagree about the machines or the original division")
    sums = expected["sha256"]
    if not isinstance(sums, list) or len(sums) != parts:
        raise ValueError("missing or extra archive digest")
    cases, done = {}, {}
    for account in accounts:
        if account["sha256"] != sums[account["share"][0] - 1]:
            raise ValueError("a share ran different programs")
        check_share(expected, account)
        for key, names in account["ran"]:
            if key in cases and (not names or not cases[key]):
                raise ValueError(f"extra start of {key}")
            cases.setdefault(key, []).extend(names)
        for test, rows in account["histories"].items():
            if test in done:
                raise ValueError(f"two starts of {test}")
            done[test] = rows
    if cases.keys() != expected["cases"].keys():
        raise ValueError(f"missing or unexpected program(s) {cases.keys() ^ expected['cases'].keys()}")
    for key, names in cases.items():
        if sorted(names) != expected["cases"][key]:
            raise ValueError(f"missing, doubled or unexpected test(s) in {key}")
    if done.keys() != expected["histories"].keys():
        raise ValueError("missing or unexpected history logs")
    for test, rows in done.items():
        if ordered(rows) != ordered(expected["histories"][test]):
            raise ValueError(f"missing, doubled, reordered or different histories in {test} ({len(rows)} reported)")
    print(f"Checked {len(cases)} programs, {sum(map(len, cases.values()))} cases and {sum(map(len, done.values()))} histories")


if __name__ == "__main__":
    if sys.argv[1:2] == ["list"] and len(sys.argv) == 5:
        _, _, programs, sha256, out = sys.argv
        Path(out).write_text(json.dumps(required(json.loads(Path(programs).read_text()), sha256)))
    elif sys.argv[1:2] == ["check"] and len(sys.argv) >= 5:
        _, _, path, parts, *files = sys.argv
        expected = json.loads(Path(path).read_text())
        if expected["histories"] != histories():
            sys.exit("the builder listed different histories from this checkout")
        check(expected, int(parts), [json.loads(Path(f).read_text()) for f in files])
    else:
        sys.exit("histories.py list PROGRAMS SHA256 REQUIRED | check REQUIRED PARTS ACCOUNT...")
