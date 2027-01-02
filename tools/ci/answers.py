# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Account for calls inside proof actions, independently of handovers of whole Bazel outputs."""

import json
import os
from collections import Counter
from pathlib import Path

import earlier
import kept_proofs
import receipts


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def roles(large):
    arm = {f"aarch64-{system}-{loads}" for system in ("linux", "macos") for loads in ("plain", "ordered")}
    return arm | {"macos", "rest"} | {str(i + 1) for i in range(1 if large else 17)}


def binding(known, question, answer):
    require(receipts.HASH.fullmatch(question) and receipts.HASH.fullmatch(answer), "malformed answer")
    if known.setdefault(question, answer) != answer:
        receipts.disagree(f"two answers to {question}")


def validate(actions, role, mode, allowed, known, counts):
    """Three independent observations. Entry of check, entry of the prover and completed decisions."""
    fresh = {}
    for _, _, step, calls, asked, decisions in actions:
        require(calls and calls == "1" * len(decisions), f"missing or incomplete calls in {step}")
        expected = []
        for i, (question, answer, source) in enumerate(decisions):
            require(type(source) is int and source >= 0, "bad run number")
            if source:
                require(mode == "take" and role != "rest", f"unexpected hit in {role}")
                require(allowed.get((source, role, question)) == answer, f"unconfirmed answer from {source} in {step}")
            else:
                expected.append(str(i))
            counts[source] += 1
            if question == "-":
                require(answer == "-" and not source, "unnamed hit")
                continue
            if answer == "-" and not source:
                require(receipts.HASH.fullmatch(question), "malformed refusal")
                continue
            binding(known, question, answer)
            if not source:
                fresh[question] = answer
        require(asked == expected, f"false hit or missing check in {step}")
    return fresh


def outputs(rattle):
    """Independently inventory every primary output, including twins of grouped verdicts."""

    def fail(error):
        raise error

    for folder, dirs, files in os.walk(rattle / "bazel-out", onerror=fail):
        where = Path(folder).relative_to(rattle)
        if len(where.parts) < 3:
            if len(where.parts) == 2:
                dirs[:] = [d for d in dirs if d == "bin"]
            continue
        dirs[:] = [d for d in dirs if not d.endswith((".runfiles", ".record", ".compiler-record", ".cache", ".checked"))]
        for name in [*files, *dirs]:
            if receipts.STEP.fullmatch(name) or name.endswith(".verdict"):
                path = Path(folder, name)
                if not path.is_symlink():
                    require(path.is_dir() if receipts.LOGIC.fullmatch(name) else path.is_file(), path)
                    yield str(where / name)
        dirs[:] = [d for d in dirs if not receipts.LOGIC.fullmatch(d)]


def report(root, role, mode):
    """Preserve decisions even after a stop. Only a receipt for a whole handover excuses zero calls."""
    rattle = kept_proofs.RATTLE
    steps, errors = receipts.read(rattle)
    verdicts, wrong = receipts.read(rattle, verdicts=root / "verdicts")
    errors += wrong
    made, records, actions, found = {}, [], [], []
    for it in steps + verdicts:
        identity = [it.id, it.configuration, it.step]
        names = [it.place(name) for name in it.outputs if receipts.STEP.fullmatch(name) or name.endswith(".verdict")]
        records.append([*identity, it.what, names])
        if it.what != "taken":
            made[it.id] = identity
    try:
        found = list(outputs(rattle)) if (rattle / "bazel-out").exists() else []
    except (OSError, ValueError) as why:
        errors.append(str(why))

    def read(path):
        try:
            return path.read_text(encoding="ascii")
        except (OSError, ValueError) as why:
            errors.append(str(why))
            return ""

    for folder in (root / "trace").iterdir():
        decisions = []
        for line in read(folder / "answers").splitlines():
            try:
                q, a, run = line.split()
                decisions.append([q, a, int(run)])
            except ValueError as why:
                errors.append(str(why))
        actions.append(
            [*made.get(folder.name, [folder.name, "", ""]), read(folder / "calls"), read(folder / "asked").splitlines(), decisions]
        )
    data = dict(
        run=int(os.environ["GITHUB_RUN_ID"]), role=role, mode=mode, actions=actions, receipts=records, outputs=found, errors=errors
    )
    Path(f"questions-{role}.json").write_text(json.dumps(data), encoding="utf-8")


def reconcile(data, role):
    seen, made, expected = set(), set(), []
    require(not data["errors"], f"{role} receipt errors {data['errors'][:1]}")
    for number, config, step, what, names in data["receipts"]:
        require(number not in seen and receipts.NAME.fullmatch(f"{number}.{what}"), "duplicate or invalid receipt")
        seen.add(number)
        require(receipts.CONFIGURATION.fullmatch(config) and f"{config}/{step}" in names, "wrong configuration or step")
        expected.extend(names)
        require(what in ("made", "taken"), f"unfinished {step}")
        if what == "made":
            made.add((number, config, step))
    require(seen or role == "rest", f"no proof receipts in {role}")
    require(len(set(expected)) == len(expected) and sorted(data["outputs"]) == sorted(expected), "unaccounted output")
    trace = [tuple(action[:3]) for action in data["actions"]]
    require(len(trace) == len(made) and set(trace) == made, "missing, duplicated or unreceipted action")


def audit(folder, run, jobs, mode, allowed, known, seal=None):
    """Compare even partial evidence before failing for missing reports, receipts or calls."""
    counts, fresh, reports, errors, refused = Counter(), {}, {}, [], set()
    used = set()
    for role in sorted(jobs):
        try:
            data = json.loads((folder / f"questions-{role}.json").read_bytes())
            require((data["run"], data["role"], data["mode"]) == (run, role, mode), f"wrong run, job or policy in {role}")
            reports[role] = data
            for *_, decisions in data["actions"]:
                for key, answer, source in decisions:
                    if source:
                        used.add((role, source))
                    if key != "-" and source == 0:
                        if answer == "-":
                            refused.add(key)
                        else:
                            binding(known, key, answer)
        except (OSError, ValueError, LookupError, TypeError) as why:
            errors.append(str(why))
    for key in refused.intersection(known):
        receipts.disagree(f"fresh refusal of accepted question {key}")
    require(not errors, f"incomplete comparison {errors[:1]}")
    require({p.name for p in folder.iterdir()} == {f"questions-{role}.json" for role in jobs}, "incomplete answer accounts")
    for role, data in reports.items():
        reconcile(data, role)
        fresh[role] = validate(data["actions"], role, mode, allowed, known, counts)
    made = counts.pop(0, 0)
    require(made or counts, "no calls to AnTT")
    if seal is not None:
        seal(fresh, used)
    earlier.tell(
        f"AnTT answers in run {run} — {made} fresh, {sum(counts.values())} taken.",
        *(f"- {n} from run {number}" for number, n in sorted(counts.items())),
    )
    return fresh
