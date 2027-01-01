# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Whether each shard of variants_test ran once, and which programs it finished.

Bazel divides the test into shards, and has one word for all of them together. Each shard says in its log which one it was, of
how many and of which share of the programs, and what it finished (note_shard in variants.sh). That has to agree with the
shards that Bazel names. So none that ran twice stands in for one that didn't run.

Bazel can run the whole test several times (--runs_per_test), and no run completes another. Within a run it can repeat a shard
that failed, and then the last attempt counts.
"""

import os
import re
from collections import Counter
from pathlib import Path

SAID = "variants-shard-v1"
SCRIPTS = Path(__file__).resolve().parents[2] / "rattle/tests/programs"


def programs():
    """Those that there are: variants.sh checks one with each of its functions `check_...`, and with those of its other scripts."""
    text = (SCRIPTS / "variants.sh").read_text(encoding="utf-8")
    others = re.findall(r'^source "\$scripts/(.*)"$', text, re.MULTILINE)
    texts = [text, *((SCRIPTS / name).read_text(encoding="utf-8") for name in others)]
    return [name for each in texts for name in re.findall(r"^check_(\w+)\(\) ", each, re.MULTILINE)]


def asked_for(options):
    """The share or the programs that Bazel's options name, as variants.sh gets them. Without any it checks the whole."""
    named = [word.split("=", 2) for word in options if word.split("=", 2)[:2] == ["--test_env", "VARIANTS"]]
    return (named[-1][2] if named and named[-1][2:] else os.environ.get("VARIANTS") if named else "") or "1/1"


def said(lines):
    """What each shard whose log these lines are from says of itself, or None for a line that is damaged."""
    found = []
    for first, *words in (line.split("\t") for line in lines):
        if first == SAID:
            it = dict(word.partition("=")[::2] for word in words)
            try:
                its = {"share": it["share"], "shard": int(it["shard"]), "of": int(it["of"]), "programs": it["programs"].split()}
            except (KeyError, ValueError):
                its = None
            found.append(its)
    return found


def ran(logs):
    """What the results keep: each attempt that Bazel names, by its run, shard and number, with what its log says."""
    found = []
    for (run, shard, attempt), lines in logs:
        says = said(lines)
        found.append({"run": run, "shard": shard, "attempt": attempt, "says": says[0] if len(says) == 1 else None})
    return found


def that_count(shards):
    """What each shard said in its last attempt, by its run and its number."""
    return {(it["run"], it["shard"]): it["says"] for it in sorted(shards, key=lambda it: it["attempt"])}


def wrong_with(shards, runs=0, of=0, wanted=""):
    """What is wrong with the shards of one share, in a test that passed.

    Bazel says how many `runs` there were and `of` how many shards, and its options which share was `wanted`. Where only the
    results are left, their reader doesn't know these three. Programs that were named are also the share's name.
    """
    found = that_count(shards)
    if not found:
        return ["no shard has a log"]
    if silent := sorted(which for which, says in found.items() if not says):
        return [f"shard {shard} of run {run} doesn't say what it finished" for run, shard in silent]
    times = Counter((it["run"], it["shard"], it["attempt"]) for it in shards)
    wrong = [f"shard {shard} of run {run} is there {n} times" for (run, shard, _), n in sorted(times.items()) if n > 1]
    for run, shard, attempt in sorted(times):  # Bazel counts all three from 1
        if min(run, shard, attempt) < 1 or run > (runs or run):
            wrong.append(f"shard {shard} of run {run}, attempt {attempt}, is none that Bazel counted")
    if len({(says["share"], says["of"]) for says in found.values()}) > 1:
        return [*wrong, "the shards are of different shares, or of different numbers of shards"]
    share, its_of = next((says["share"], says["of"]) for says in found.values())
    if (wanted or share, of or its_of) != (share, its_of):
        return [*wrong, f"these are the shards of {share} in {its_of}, and not of {wanted or share} in {of or its_of}"]
    if not share.strip():
        return [*wrong, "no program was named"]
    of, finished = its_of, {}
    names = programs() if wanted == "1/1" else [] if "/" in share else share.split()
    for run in range(1, max([runs, *(run for run, _ in found)]) + 1):
        its = {shard: says for (number, shard), says in found.items() if number == run}
        wrong += [f"shard {shard} of {of} didn't run in run {run}" for shard in range(1, of + 1) if shard not in its]
        for shard, says in sorted(its.items()):
            if says["shard"] != shard or shard > of:
                wrong.append(f"shard {shard} of run {run} says that it is {says['shard']} of {of}")
            if not says["programs"] and "/" in share:  # with a named program the others have nothing to do
                wrong.append(f"shard {shard} of run {run} finished no program")
        finished[run] = Counter(program for says in its.values() for program in says["programs"])
        wrong += [f"{program} ran in {n} shards of run {run}" for program, n in sorted(finished[run].items()) if n > 1]
        if finished[run] != finished[1]:
            wrong.append(f"run {run} finished other programs than run 1")
        wrong += [f"{program} didn't run in run {run}" for program in sorted({*names} - finished[run].keys())]
        if names:
            wrong += [f"{program} ran in run {run}, and wasn't asked for" for program in sorted(finished[run].keys() - {*names})]
    return wrong


def wrong_together(shares, names=()):
    """What is wrong with all shares of a run, if each passed. One machine with the whole test has one, and no name for it.

    If `names` has all programs, each has to be in one share.
    """
    wrong, times = [], Counter()
    for share in shares:
        which, shards = share.get("variants"), share.get("shards", [])
        wrong += [f"share {which}: {it}" if which else it for it in wrong_with(shards)]
        says = [says for says in that_count(shards).values() if says]
        if which:
            wrong += [f"share {which} ran as {it}" for it in sorted({it["share"] for it in says} - {which})]
        times.update({program for it in says for program in it["programs"]})
    wrong += [f"{program} ran in {n} shares" for program, n in sorted(times.items()) if n > 1]
    if names:
        wrong += [f"{program} ran in no share" for program in sorted({*names} - times.keys())]
        wrong += [f"{program} ran, and is no program of variants.sh" for program in sorted(times.keys() - {*names})]
    return wrong
