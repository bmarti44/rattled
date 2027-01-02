"""Give ready machines work in whole programs after their shares of the proofs."""

import json
from collections import Counter, defaultdict
from pathlib import Path

import pace

# Processor seconds on a 9V74. The cost of a stem includes its builds and tests. It is the median of runs 53146121848,
# 53114260998, 53097867180 and 52993165883. Only first_error_test is newer and has its cost in run 53255590711. Use the
# middle cost of its rule class below 40 processor seconds. The fixed amount per part includes its proof, waiting and
# work without a matching stem, at 3.4 busy processors. It is halfway from the median of those four runs to the amount
# in 53255590711, with the wait that the part would have there on the processors of six runs. That run alone is a poor
# guide, since chance changes a part by three to four minutes. Part 3 has only that run's amount, since its longest test
# is faster than in the four. Part 8 is explained below. A price never adds or removes a target.
PRICES = Path(__file__).with_name("programs.json")
SHARES = Path(__file__).with_name("shares.json")
BEFORE_PROOFS = "//tests/before_proofs:before_proofs"


def stem(label, rules):
    folder, name = label.split(":", 1)
    base = folder + ":" + name.removesuffix("_test").partition(".")[0]
    return base if base in rules else label


def families(rules, through=()):
    """The program, its other builds and every target that uses it. A test can join two programs."""
    children = defaultdict(list)
    links = defaultdict(set)
    beside = {rule["name"]: rule for rule in through if rule["name"] not in rules}
    # Bazel follows both branches of select. BEFORE_PROOFS is the optional compiler, never the program being tested.
    # A program marked `manual` is no target of a full run, and its tests are.
    every = [*rules.items(), *beside.items()]
    programs = {label for label, rule in every if label != BEFORE_PROOFS and rule["ruleClass"].endswith(("binary", "join"))}
    # Nor is NAME.tests a target, which is a crate with its tests. Its users on two machines would prove it twice.
    crates = {label for label, rule in beside.items() if label not in programs and proved(rule)}
    known = programs.union(rules, crates)
    # Follow what isn't a target, and output files, only from a consumer. In particular a file group that lists all the
    # verdicts for the query doesn't require anyone to build them together.
    via = {label: rule.get("ruleInput", ()) for label, rule in beside.items()}
    for label, rule in every:
        for output in rule.get("ruleOutput", ()):
            via[output] = [label]
    for label, rule in rules.items():
        base = stem(label, known)
        links[label].add(base)
        links[base].add(label)
        inputs = set(rule.get("ruleInput", ()))
        seen = set()
        while inputs:
            dep = inputs.pop()
            if dep in known:
                children[dep].append(label)
            if dep in via and dep not in seen:
                seen.add(dep)
                inputs.update(via[dep])
    todo = list(programs)
    while todo:
        program = todo.pop()
        for child in children[program]:
            links[child].add(program)
            links[program].add(child)
            if child not in programs:
                programs.add(child)
                todo.append(child)
    # Only the users themselves. One can be a library, on which everything rests.
    for crate in crates:
        for child in children[crate]:
            links[child].add(crate)
            links[crate].add(child)
    seen = set()
    for label in sorted(rules):
        if label in seen:
            continue
        group = {label}
        todo = [label]
        while todo:
            new = links[todo.pop()] - group
            todo.extend(new)
            group.update(new)
        seen.update(group)
        yield sorted(name for name in group if name in rules)


def above(crates, rules, through=()):
    """All targets that need one of these crates, however far below them. What only names BEFORE_PROOFS doesn't need it."""
    users = defaultdict(set)
    for label, rule in [*rules.items(), *((rule["name"], rule) for rule in through)]:
        for dep in rule.get("ruleInput", ()):
            users[dep].add(label)
        users[label].update(rule.get("ruleOutput", ()))
    found, todo = set(crates), list(crates)
    while todo:
        if (label := todo.pop()) != BEFORE_PROOFS:
            new = users[label] - found
            found |= new
            todo += new
    return found


def says(rule, name):
    return any(it["name"] == name and it.get("booleanValue") for it in rule.get("attribute", ()))


def proved(rule):
    """Whether it is a crate or program of Rattle's with a proof."""
    return rule["ruleClass"] in ("_binary", "_conditional_binary", "_library") and says(rule, "proved")


def proves(label, rule, handed):
    """Whether building this target surely makes a proof that no other part hands over. A program that has one needs it. A
    library can leave its own to others. What a target needs only through others doesn't count here."""
    if rule["ruleClass"] == "_theorem_test":
        return handed.isdisjoint(rule["ruleInput"])
    return proved(rule) and label not in handed and (rule["ruleClass"] != "_library" or says(rule, "proves_on_build"))


def machine(value):
    time, _, delay = str(value).partition("+")
    return int(time), int(delay or 0)


def divide(rules, initial, readings, pinned, through=(), alone=(), lacking=()):
    """Use the cheapest predicted finish for each group, longest first. A queued machine gets at most its old load.

    The parts in `alone` take no proof from another. So they get no group that needs one of the crates in `lacking`.
    """
    prices = json.loads(PRICES.read_text(encoding="utf-8"))
    owners = {label: p for p, labels in enumerate(initial, 1) for label in labels}
    speed, delay = {}, {}
    for p, value in readings.items():
        speed[p], delay[p] = machine(value)
    # A waiting machine may be as slow as a 7763. Budget as if it could be as fast as a 9V45 when removing work.
    duration = {p: speed[p] or max(pace.MODELS.values()) for p in speed}
    # Part 8 uses separate means for setup, upload and take together (clock seconds) and the remaining
    # work (processor seconds). At 3.4 busy processors and a rate in hundredths, round once per part.
    load = {}
    for p, rate in duration.items():
        price = prices["fixed"][p - 1]
        if isinstance(price, dict):
            price = round(price["processor"] + 340 * price["clock"] / rate)
        load[p] = price * rate + 340 * delay[p]
    left = dict.fromkeys(speed, 0)
    moves, stays, chosen = {}, {}, {}
    barred = above(lacking, rules, through)
    several = {label for label, count in Counter(label for labels in initial for label in labels).items() if count > 1}

    def put(group, dest):
        load[dest] += moves[group] * duration[dest]
        left[dest] -= moves[group]
        chosen.update(dict.fromkeys(group, dest))

    for group in families(rules, through):
        bases = {stem(label, rules) for label in group}
        costs = {name: prices["units"].get(name, prices["classes"].get(rules[name]["ruleClass"], 0)) for name in bases}
        fixed = {owners[label] for label in group if label in pinned}
        # What several parts share is in their fixed amounts.
        if any(owners[label] not in load or label in several for label in group) or len(fixed) > 1:
            for name, cost in costs.items():
                p = owners[name]
                if p in load and name not in several:
                    load[p] += cost * duration[p]
            continue
        moves[tuple(group)] = cost = sum(costs.values())
        for name, weight in costs.items():
            left[owners[name]] += weight
        if fixed or not cost:
            stays[tuple(group)] = next(iter(fixed), owners[group[0]])
    # A part without a target is red. So is one whose receipts name no proof that it made (receipts.report), and part 11 has
    # no share, nor has any part if all jobs start again. So each keeps its cheapest program with such a proof, if it has one.
    handed = {label for group in json.loads(SHARES.read_text(encoding="utf-8")) for label in group}
    own = {label for label, rule in rules.items() if proves(label, rule, handed)}
    keeps = set()
    for group in sorted(moves, key=lambda group: (own.isdisjoint(group), group not in stays, moves[group], group)):
        if (part := stays.get(group, owners[group[0]])) not in keeps:
            keeps.add(part)
            stays[group] = part
    for group, part in stays.items():
        put(group, part)
    # left tracks how much of the original cost has yet to be reassigned, including the work that stays put.
    if any(left[p] < 0 for p in left if not speed[p]):
        return initial
    for group in sorted(moves.keys() - stays.keys(), key=lambda group: (-moves[group], group)):
        old, cost = owners[group[0]], moves[group]
        fits = barred.isdisjoint(group)
        possible = (p for p in load if (speed[p] or left[p] >= cost) and (fits or p not in alone))
        put(group, min(possible, key=lambda p: (load[p] + cost * duration[p], p != old, p)))
    # Charge four seconds per job of observing and reading the plan at four processors.
    saved = sum(amount * (speed[p] or min(pace.MODELS.values())) for p, amount in left.items())
    if saved <= 100 * 4 * 4 * (len(initial) + 1):
        return initial
    result = [[] for _ in initial]
    for i, labels in enumerate(initial, 1):
        for label in labels:
            result[chosen.get(label, i) - 1].append(label)
    # All that a part had can belong to the programs of others, or its only proof can be one that `proves` isn't sure of.
    if any(new != old and own.isdisjoint(new) for old, new in zip(initial, result)):
        return initial
    return result
