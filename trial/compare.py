"""compare.py OUT: whether all runs of the part had the same results and the same bytes, and what they cost."""

# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
import gzip
import json
import sys
from pathlib import Path

out, legs, red = Path(sys.argv[1]), ("W", "A1", "B1", "B2", "A2"), []


def packed(file):
    return json.loads(gzip.decompress(file.read_bytes()))


results, sums, hashes = {}, {}, {}
for leg in legs:
    found = json.loads(next((out / leg).glob("results-*.json")).read_text())
    found = found.get("targets", found)
    results[leg] = {label: it["status"] for label, it in found.items()}
    sums[leg] = {line[66:]: line[:64] for line in (out / leg / "sums").read_text().splitlines()}
    hashes[leg] = packed(next((out / leg).glob("proofs-*.json.gz")))
proofs = {leg: it["outputs"] for leg, it in hashes.items()}
for name, kept in (("results", results), ("executables", sums), ("files of proof steps", proofs)):
    first = kept["W"]
    for leg in legs[1:]:
        lacks, more = first.keys() - kept[leg].keys(), kept[leg].keys() - first.keys()
        other = [it for it in first.keys() & kept[leg].keys() if first[it] != kept[leg][it]]
        # The recorder has only a while for its hashes, so its lists may differ in length, and `sums` has every executable.
        if other or (name != "files of proof steps" and (lacks or more)):
            counts = f"{len(other)} differ, {len(lacks)} missing, {len(more)} more"
            red.append(f"{leg} has other {name} than W: {counts}: {[*other, *lacks, *more][:5]}")
    print(f"- {name}: {', '.join(f'{leg} {len(kept[leg])}' for leg in legs)}")
states = {}
for status in results["W"].values():
    states[status] = states.get(status, 0) + 1
print(f"- of W's results: {states}")

steps, rows = {}, []
for leg in legs[1:]:
    cost, whole = packed(out / leg / f"costs-leg-{leg}.json.gz"), json.loads((out / leg / f"leg-{leg}.json").read_text())
    verdicts = [it for name, it in cost["steps"].items() if name.endswith(".verdict")]
    peaks = json.loads((out / f"peaks-{leg}.json").read_text())
    steps[leg] = hashes[leg]["kinds"]["RattleVerdict"]
    most = {kind: max((kib for kib, each in peaks.values() if bool(each) is kind), default=0) / 1024 for kind in (True, False)}
    rows.append(
        f"| {leg} | {whole['minutes']} | {cost['busy'] / 60:.1f} | {steps[leg][0]} | {sum(it[1] for it in verdicts) / 60:.1f} "
        f"| {steps[leg][1] / 60:.1f} | {most[False]:.0f} | {most[True]:.0f} | {whole['memory_gib']} |"
    )
heads = "Leg|Minutes|Processor min, whole machine|Verdict steps|Their processor min, by the ledger|by Bazel"
heads += "|Largest separate step, MiB|Largest shared one, MiB|Whole machine, GiB"
print(f"\n|{heads}|")
print("|---|---|---|---|---|---|---|---|---|", *rows, sep="\n")
sample = packed(out / "W/costs-sample.json.gz")
print(f"\nThe sample took {sample['busy'] / 60:.1f} processor min, {sample['seconds'] / 60:.1f} by the clock.")
if not steps["A1"][0] == steps["A2"][0] > steps["B1"][0] == steps["B2"][0]:
    red.append(f"the numbers of verdict steps are {steps}")
print("\n".join(["ALL THE SAME"] if not red else [f"RED: {it}" for it in red]))
sys.exit(bool(red))
