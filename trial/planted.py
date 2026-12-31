# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Trial of tools/ci/arm64_shares.py, never for main. Two files are wrong on purpose, and one step dies.

    planted.py plant TARGET inside|outside    from now on tar gives one step of this job's half another time for its files
    planted.py uproot TARGET                  ends that, and writes planted-TARGET.json
    planted.py refuse TARGET LOADS            from now on kills the prover of one step that this job makes again
    planted.py mend LOADS FOLDER              gives the wrong file `inside` its right hash in the report, and changes nothing else
    planted.py judge FOLDER                   says what the four jobs did, from their results

The wrong archive has the right key and the right proof, but other bytes. So nothing false can be proved with it, and only a
comparison of bytes can tell. The job that makes it reports its true hash, as if the machine had made a mistake. `inside` takes
a step of the tenth that the other job makes again, and `outside` one that it takes.

No proof can be refused under a key with which it holds. So `refuse` kills the prover, as a broken machine or a limit would. For
checked.sh that is the same: the step's command fails after the step has left its mark.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools/ci"))
import arm64_shares as pairs
import kept_proofs
import shared_library as library
import shares

PLACE = Path("/opt/planted")
TAR = """#!/bin/bash
# Trial: packs the step in /opt/planted/step first as asked and then wrongly.
for word; do
  if [[ $word == */"$(< /opt/planted/step).record/packing" && $* == *" -cf "* ]]; then
    /usr/bin/tar.real "$@" || exit
    right=$(sha256sum < "$word")
    /usr/bin/tar.real "${@/#--mtime=@0/--mtime=@1}" || exit
    wrong=$(sha256sum < "$word")
    echo "${right%% *} ${wrong%% *}" >> /opt/planted/log
    exit
  fi
done
exec /usr/bin/tar.real "$@"
"""


def root(*words):
    subprocess.run(["sudo", *map(str, words)], check=True)


def plant(target, where):
    """The other job is offered what this one makes, so both know the same tenth. A crate NAME.tests has no types."""
    offered = sorted(it for it in pairs.steps(target, "plain") if not it.endswith(".tests.typing"))
    again = pairs.tenth(offered)
    step = min(again if where == "inside" else {*offered} - again)
    root("install", "-d", "-m", "777", PLACE)
    PLACE.joinpath("step").write_text(step)
    PLACE.joinpath("where").write_text(where)
    PLACE.joinpath("tar").write_text(TAR)
    root("mv", "/usr/bin/tar", "/usr/bin/tar.real")
    root("install", "-m", "755", PLACE / "tar", "/usr/bin/tar")
    print(f"Planted {step}, {where} the tenth of {len(again)} from {len(offered)} steps")


def uproot(target):
    root("mv", "/usr/bin/tar.real", "/usr/bin/tar")
    [line] = PLACE.joinpath("log").read_text().splitlines()
    right, wrong = line.split()
    said = {"step": PLACE.joinpath("step").read_text(), "where": PLACE.joinpath("where").read_text()}
    Path(f"planted-{target}.json").write_text(json.dumps(said | {"right": right, "wrong": wrong}))
    print(said, right, wrong)


def needing(step):
    """What can't be made without this step. A crate's types rest on its theorem (rattle/bazel/proofs.bzl)."""
    theorem = step.endswith(".theorem") and not step.endswith(".tests.theorem")
    return {step.removesuffix("theorem") + "typing"} if theorem else set()


def refuse(target, loads):
    """Of the steps that this job makes again it takes one of the largest crate, and leaves a process behind that waits for it.
    If it can, it takes one that no other step needs."""
    offered = json.loads(Path(f"offered-{target}-{loads}.json").read_text())
    seconds = {shares.steps_of(label): its.get(target.removeprefix("aarch64-"), 0) for label, its in pairs.table().items()}
    step = max(pairs.tenth(offered), key=lambda it: (not needing(it), seconds[it.rpartition(".")[0]], it))
    words = [sys.executable, "-B", __file__, "watch", target, step, offered[step]]
    with open("watch.txt", "wb") as said:
        subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=said, stderr=said, start_new_session=True)
    print(f"Kills the prover of {step} with the key {offered[step]}")


def provers(proc):
    for folder in Path(proc).glob("[0-9]*"):
        try:
            words = folder.joinpath("cmdline").read_bytes().decode(errors="replace").split("\0")
        except OSError:  # it has ended
            continue
        if words[0].endswith("/rattle") and "--output" in words:
            yield int(folder.name), words[words.index("--output") + 1]


def watch(target, step, key, proc="/proc"):
    """First the mark appears and then the prover, so it needn't look at all processes before."""
    file, begun = Path(f"planted-{target}-refused.json"), Path("rattle", kept_proofs.BEGUN)
    said = {"step": step, "key": key, "where": "refused", "killed": 0}
    file.write_text(json.dumps(said))
    while not any(begun.glob(f"{key}.*")):
        time.sleep(0.02)
    while not any(begun.glob(f"{key}.*.ended")):
        for number, output in provers(proc):
            if output.endswith("/" + step):
                os.kill(number, signal.SIGKILL)
                file.write_text(json.dumps(said | {"killed": number}))
                print(f"Killed {number}, which made {output}")
                return
        time.sleep(0.01)
    print("It ended first")


def planted_in(folder):
    """What was planted, by where, and in which job."""
    found = {}
    for name in pairs.JOBS:
        for file in Path(folder, f"arm64-{name}").glob("planted-*.json"):
            its = json.loads(file.read_text())
            found[its["where"]] = its | {"job": name}
    return found


def mend(loads, folder):
    its = planted_in(folder)["inside"]
    file = Path(loads, f"loads-{its['job']}.json")
    data = json.loads(file.read_text())
    [key] = data["made"][its["step"]]
    data["made"][its["step"]] = {key: its["right"]}
    file.write_text(json.dumps(data))
    print(f"{its['job']} now reports the right hash for {its['step']}")


def judge(folder):
    folder, faults, loads = Path(folder), [], Path("judged")

    def require(holds, words):
        print(f"- {'yes' if holds else '**NO**'}: {words}")
        if not holds:
            faults.append(words)

    def compared():
        """What the last job says to the reports as they are now, and its notice."""
        notice = Path(f"{library.STOP}.txt")
        notice.unlink(missing_ok=True)
        try:
            pairs.compare(loads)
        except ValueError as why:
            return str(why), notice.read_text() if notice.exists() else ""
        return "nothing", notice.read_text() if notice.exists() else ""

    loads.mkdir()
    reports, planted = {}, planted_in(folder)
    require(sorted(planted) == ["inside", "outside", "refused"], f"all three were planted: {sorted(planted)}")
    inside, outside, refused = (planted[it] for it in ("inside", "outside", "refused"))
    for name in pairs.JOBS:
        its = folder / f"arm64-{name}"
        reports[name] = data = json.loads((its / f"loads-{name}.json").read_text())
        (loads / f"loads-{name}.json").write_text(json.dumps(data))
        again = pairs.tenth(data["offered"])
        made, taken, offered = (len(data[it]) for it in ("made", "taken", "offered"))
        print(f"\n{name}: made {made}, took {taken} of {offered} offered, had to make {len(again)} again\n")
        lost = needing(refused["step"]) if name == refused["job"] else set()
        require(
            {*data["taken"]} == {*data["offered"]} - again - lost,
            f"it took all but the tenth{' and ' if lost else ''}{', '.join(lost)}",
        )
        kept = {line.split()[-1] for line in (its / f"archive-{name}.txt").read_text().splitlines() if line.endswith(".tar")}
        if name != refused["job"]:
            require(data["whole"] and data["shared"] and not data["errors"], "its report is whole and it shared")
            wanted = {f"{key}.tar" for part in ("made", "taken") for keys in data[part].values() for key in keys}
            require(kept == wanted, f"its archive has all {len(wanted)} steps")
            continue
        step, key = refused["step"], refused["key"]
        require(refused["killed"], f"the prover of {step} was killed")
        require(again - {*data["made"]} - lost == {step}, "it made all of the tenth again but that one")
        require(data["unended"] == {step: [key]}, "its report says that this one began and didn't end, and no other")
        require(
            data["errors"] == [f"{step} began with the key {key} and didn't end"], f"it is red for that alone: {data['errors']}"
        )
        require(not data["whole"] and not kept, "it leaves no archive for later runs")
    print()
    for its in (inside, outside):
        name, step, other = its["job"], its["step"], pairs.JOBS[its["job"]]
        [(key, digest)] = reports[name]["made"][step].items()
        require(digest == its["wrong"] != its["right"], f"{name} made a wrong {step}, {its['where']} the tenth")
        if its["where"] == "inside":
            require(reports[other]["made"].get(step) == {key: its["right"]}, f"{other} made the right one with the same key")
        else:
            require(reports[other]["taken"].get(step) == {key: its["wrong"]}, f"{other} took the wrong one")

    said, notice = compared()
    [key] = reports[inside["job"]]["made"][inside["step"]]
    words = f"made different files for {inside['step']} with the key {key}"
    require(words in said and words in notice, f"the comparison refuses the wrong one in the tenth: {notice or said}")
    mend(loads, folder)
    said, notice = compared()
    name, step, key = refused["job"], refused["step"], refused["key"]
    words = f"part {name} began {step} and didn't end it, but it was proved with the same key {key}"
    require(words in said and words in notice, f"with the right hash for it, the one that died leaves the notice: {notice or said}")
    data = json.loads((loads / f"loads-{name}.json").read_text())
    made = data["made"] | {step: reports[pairs.JOBS[name]]["made"][step]}
    ended = data | {"made": made, "unended": {}, "errors": [], "whole": True}
    (loads / f"loads-{name}.json").write_text(json.dumps(ended))
    said, notice = compared()
    require((said, notice) == ("nothing", ""), f"without both it finds {said}, so the one outside the tenth goes unseen")
    return bool(faults)


if __name__ == "__main__":
    actions = {"plant": plant, "uproot": uproot, "refuse": refuse, "watch": watch, "mend": mend, "judge": judge}
    sys.exit(actions[sys.argv[1]](*sys.argv[2:]))
