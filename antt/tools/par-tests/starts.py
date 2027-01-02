"""What par_tests.py starts, and in which share: each program once, or a large one in pieces, by the names of its tests.

A program that long-tests.txt names is cut. Each test that stands there under its name is a start of its own, and the others go by
turns to a few piles, each a start too. All other programs are one start each, with one more for the ignored tests that they are to
run. A start is one of the dicts that `par_tests.py build` writes for a program, with
    name       which start it is, for people, and unlike any other's
    of         the name of the program, if this is a piece of it
    arguments  what the program is given
    tests      the names of the tests that it has to run, if that is known. par_tests.py holds the program's own log to it
    seconds    of processor time, by slow-first.txt or long-tests.txt, or 3 if it stands in neither
    threads    how many of the machine's processors it can keep busy

Processor time, since by the clock a program takes longer or shorter by what runs beside it: one that computes on one thread took
three times as long beside one with sixteen. The shares are to be even, and each machine is busy to the end.

`account` says what a share was given out of what, and `missing` holds the accounts of all shares together.
"""

import hashlib
import json

UNKNOWN = 3  # seconds
PILES = 2  # for each share: the smaller they are, the more evenly they fill the shares

# Relative processor time for the same start (9V74 = 100). Fit the 339 starts common to
# 52988948786, 53013757558, 53044144755, 53114260998, 53146121848, 53159156359, 53167619358,
# 53194431278, 53195506760, 53209959065, 53227094172 and 53275181052, excluding calm retries.
# Alternate total seconds / total rates for each start and total seconds / total start costs
# for each model. In table order, 6, 6, 5, 3, 7 and 2 runs.
RATES = {"9V45": 82, "6975P": 85, "9V74": 100, "8573C": 115, "7763": 130, "8370C": 124}


def table(path, columns):
    """The lines of the file under each line '[PROGRAM]', split into so many columns. Those above the first are under ''."""
    found = {"": []}
    name = ""
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1]
            found.setdefault(name, [])
        elif line and not line.startswith("#"):
            words = line.split(maxsplit=columns - 1)
            if len(words) != columns or not all(word.isdecimal() for word in words[:-1]):
                raise ValueError(f"{path}:{number}: it takes {columns - 1} number(s) and a name")
            found[name].append((*map(int, words[:-1]), words[-1]))
    return found


def in_pieces(program, wanted, longest, seconds, piles, processors):
    """The starts of a program that is cut. Together they run each test of `wanted` once."""
    known = {test: (its_seconds, threads) for its_seconds, threads, test in longest if test in wanted}
    others = sorted(set(wanted) - set(known))
    given = [(test, [test], *known[test]) for test in known]
    deals = [others[first::piles] for first in range(piles)]
    given += [
        (f"pile {number} of {piles}", tests, seconds / piles, min(processors, len(tests)))
        for number, tests in enumerate(deals, 1)
        if tests
    ]
    return [
        dict(
            program,
            of=program["name"],
            name=f"{program['name']} {which}",
            shown=f"{program['shown']} {which}",
            # (with --exact a name is matched whole, so it can't also match a longer one that contains it)
            arguments=["--include-ignored", "--exact", *tests],
            tests=tests,
            seconds=its_seconds,
            threads=min(processors, threads),
            rerun=f"{program['rerun']} -- --include-ignored --exact {tests[0]}" if len(tests) == 1 else program["rerun"],
        )
        for which, tests, its_seconds, threads in given
    ]


def of_all(programs, seconds, longest, wanted, parts, processors):
    """Every start of the whole run. `seconds`: for a program its processor seconds, and how many processors it can keep busy.
    `wanted`: the names of the tests to run, for each program that is cut."""
    found = []
    for program in programs:
        name = program["name"]
        its_seconds, threads = seconds.get(name, (UNKNOWN, processors))
        if name in wanted:
            found += in_pieces(program, wanted[name], longest[name], its_seconds, PILES * parts, processors)
        else:
            found.append(dict(program, seconds=its_seconds, threads=min(processors, threads)))
    return found


def by_speed(shares, machines):
    """Only the programs in pieces are in every archive. Keep all the others on their original machines."""
    rates = [RATES.get(model) for model in machines.split()]
    if len(rates) != len(shares) or None in rates or len(set(rates)) == 1:
        return shares
    before = [sum(s["seconds"] for s in share) * rate for share, rate in zip(shares, rates)]
    given = [[s for s in share if "of" not in s] for share in shares]
    load = [sum(s["seconds"] for s in share) * rate for share, rate in zip(given, rates)]
    # As in tools/ci/balance.py, give the longest remaining start to the machine that can finish it first.
    pieces = [(i, s) for i, share in enumerate(shares) for s in share if "of" in s]
    for old, piece in sorted(pieces, key=lambda p: (-p[1]["seconds"], p[1]["name"], p[1]["shown"])):
        cost = piece["seconds"]
        to = min(range(len(load)), key=lambda i: (load[i] + cost * rates[i], i != old, i))
        given[to].append(piece)
        load[to] += cost * rates[to]
    # Cover six seconds of observation per four-processor machine, both in total and on the last one.
    overhead = 6 * 4 * 100
    if not all(given) or max(before) - max(load) <= overhead or sum(before) - sum(load) <= len(shares) * overhead:
        return shares
    return given


def divided(starts, parts, machines="fixed"):
    """The starts of each share, those that take longest by the clock first. Each goes where the machine has the least to do.

    The order in which cargo listed the programs plays no part, since it differs from machine to machine."""
    shares, work = [[] for _ in range(parts)], [0] * parts
    for start in sorted(starts, key=lambda s: (-s["seconds"], s["name"], s["shown"])):
        to = work.index(min(work))
        work[to] += start["seconds"]
        shares[to].append(start)
    shares = by_speed(shares, machines)
    return [sorted(share, key=lambda s: (-s["seconds"] / s["threads"], s["name"], s["shown"])) for share in shares]


def account(starts, mine, wanted, part, parts):
    """What this share was given, and a digest of all that the shares have to run together."""
    whole = [f"{s['name']} ({s['shown']})" for s in starts if "of" not in s]
    everything = {"": whole, **wanted}
    here = {name: [] for name in everything}
    for start in mine:
        if "of" in start:
            here[start["of"]] += start["tests"]
        else:
            here[""].append(f"{start['name']} ({start['shown']})")
    return {
        "share": [part, parts],
        "all": {name: [len(names), digest(names)] for name, names in everything.items()},
        "here": {name: sorted(names) for name, names in here.items()},
    }


def digest(names):
    return hashlib.sha256(json.dumps(sorted(names)).encode()).hexdigest()


def missing(accounts, parts):
    """What is wrong with the accounts of so many shares: nothing if each program and test was given to exactly one."""
    if not accounts:
        return ["there is no account"]
    everything = accounts[0]["all"]
    # (the programs that run whole have to be there, also if each one is cut up, and something has to run)
    wrong = [] if "" in everything and any(count for count, _ in everything.values()) else ["no test program was to run"]
    if sorted(a["share"] for a in accounts) != [[part, parts] for part in range(1, parts + 1)]:
        wrong.append(f"these aren't the shares 1 to {parts}: " + ", ".join("{}/{}".format(*a["share"]) for a in accounts))
    if any(a["all"] != everything for a in accounts):
        wrong.append("the shares didn't divide the same programs and tests")
    for name, (count, sum_of_names) in everything.items():
        ran = [test for a in accounts for test in a["here"].get(name, [])]
        what = f"tests of {name}" if name else "programs"
        if twice := sorted({test for test in ran if ran.count(test) > 1}) if len(set(ran)) != len(ran) else []:
            wrong.append(f"{what} in more than one share: " + " ".join(twice[:20]))
        if (len(set(ran)), digest(set(ran))) != (count, sum_of_names):
            wrong.append(f"{what}: {count} were to run, and the shares name {len(set(ran))}, which aren't those")
    return wrong
