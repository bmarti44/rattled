#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""lay.py ARM CRATE OUT ZIP...: lays out the checked files that one compiler made for a crate, for antt-core.

Each ZIP is what trial/shorter-needs-joined-3 kept in run 53288313064 (`kept` in its batch.py): every module once, under the SHA-256 of its file, and
index.json, which says for the compilers A and B which folder had which module. Together the two zips of a crate have all that its theorem rests on.
This checks each file against its name, gives each folder a place of its own in OUT, and writes OUT/inputs: the folders, each after those that it uses.
It fails if a module that another one imports isn't there or only comes later, if the folders use each other in a circle, or if a smaller logic isn't part
of the crate's."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path


def lay(arm, crate, out, zips):
    folders, files = {}, {}
    for zipped in map(zipfile.ZipFile, zips):
        for folder, it in json.loads(zipped.read("index.json"))[arm].items():
            mine = folders.setdefault(folder, {})
            for name, digest in it["modules"].items():
                assert mine.setdefault(name, digest) == digest, (folder, name)
                files[digest] = zipped
    logics = sorted((it for it in folders if it.endswith(".logic")), key=lambda it: len(folders[it]))
    logic = logics[-1]
    for it in logics[:-1]:  # the steps of the libraries below had less, but the same
        assert folders[it].items() <= folders[logic].items(), (it, logic)
        del folders[it]
    theorem = [it for it in folders if it.endswith(f"/{crate}.theorem.cache")]
    assert len(theorem) == 1 and any("-crate-needs" in it for it in folders[theorem[0]]), theorem

    # In the kernels' order: what a file imports or saw. `where` has the folders of each module, since steps that share a library each have its files.
    where = {}
    for folder, modules in folders.items():
        for name in modules:
            where.setdefault(name, set()).add(folder)
    heads, uses, shared, size = {}, {}, [], 0
    for folder, modules in folders.items():
        uses[folder] = set()
        for name, digest in modules.items():
            if digest not in heads:
                data = files[digest].read(digest)
                assert hashlib.sha256(data).hexdigest() == digest, digest
                size += len(data)
                head = data.partition(b"\n--@ body ")[0].decode()
                heads[digest] = re.search(r"(?m)^--@ module (\S+)$", head)[1], re.findall(r"(?m)^--@ (?:import|saw) (\S+)", head)
            module, named = heads[digest]
            assert module == name, (folder, name, module)
            for it in named:
                if it.split(".")[0] != "Prim" and it not in modules:
                    assert it in where, ("a module that isn't there", folder, name, it)
                    if len(where[it]) == 1:
                        uses[folder] |= where[it]
                    else:
                        shared.append((folder, it))
    order, state = [], {}

    def after(folder):
        assert state.get(folder) != "open", ("a circle", folder)
        if folder not in state:
            state[folder] = "open"
            for it in sorted(uses[folder]):
                after(it)
            state[folder] = "done"
            order.append(folder)

    for folder in [logic, *sorted(folders)]:
        after(folder)
    for folder, it in shared:
        assert min(map(order.index, where[it])) < order.index(folder), ("no copy stands before", folder, it)

    out.mkdir(parents=True)
    with (out / "inputs").open("w") as inputs:
        for number, folder in enumerate(order, 100):
            place = out / f"{number}-{folder.rsplit('/', 1)[-1]}"
            place.mkdir()
            for name, digest in folders[folder].items():
                (place / f"{name}.oantt").write_bytes(files[digest].read(digest))
            print(place, file=inputs)
    own = folders[theorem[0]]
    print(
        f"{crate} {arm}: {len(order)} folders, {len(where)} modules, {size / 1e6:.0f} MB, each with its SHA-256; its theorem: {len(own)} modules,"
        f" {sum('-crate-needs' in it for it in own)} of them proofs"
    )
    (out / "modules").write_text(f"{len(where)}\n")


if __name__ == "__main__":
    lay(sys.argv[1], sys.argv[2], Path(sys.argv[3]), sys.argv[4:])
