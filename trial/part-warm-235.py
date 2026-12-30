#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Test the transfer and comparison code against two pinned archives from the earlier trial."""
from pathlib import Path
import json, os, sys, tempfile
sys.path.insert(0,"tools/ci")
import target_proofs as proofs

target = "x86_64-part-"+os.environ["PART"]
pair = target, "plain"
base = Path("prev/measurements")
where = proofs.RATTLE / proofs.kept_proofs.KEPT

if sys.argv[1]=="get":
    # Trial runs aren't eligible in Tests. Supply just the pinned item here.
    pinned = json.loads(os.environ["PINS"])[os.environ["PART"]]
    assert pinned["workflow_run"]["id"] == 52720686028
    assert pinned["name"] == "kept-"+os.environ["PART"]
    proofs.find = lambda key: pinned
    proofs.get(*pair)
    expected = dict(line.split()[::-1] for line in (base/"entries").read_text().splitlines())
    sample = json.loads((where/"sample.json").read_text())
    present = {p.name for p in where.glob("*.tar")}
    assert len(expected) > 50 and len(sample)==(len(expected)+9)//10
    assert set(expected) == set(sample) | present and present.isdisjoint(sample)
    assert all(expected[key] == digest for key,digest in sample.items())
    print("Verified the set of proof steps and the sample", len(sample), "of",len(expected))
else:
    proofs.compare(*pair, "success")
    assert not (proofs.RATTLE/proofs.FOLDER).exists()
    # Work with a separate copy of the expected hashes after Bazel has finished.
    with tempfile.TemporaryDirectory(dir=".") as fresh:
        old=Path.cwd()
        original = proofs.RATTLE.resolve()
        sample=json.loads((where/"sample.json").read_text())
        names = {p.name for p in (original/"bazel-bin").glob("**/*.record/*.tar")}
        assert set(sample) <= names
        changed = sorted(sample)[0]
        sample[changed]="f"*64
        root = Path(fresh).resolve()
        folder = root/proofs.kept_proofs.KEPT
        folder.mkdir(parents=True)
        (folder/"sample.json").write_text(json.dumps(sample))
        for item in where.glob("*.tar"):
            os.link(item, folder/item.name)
        (root/"bazel-bin").symlink_to((original/"bazel-bin").resolve())
        os.chdir(root)
        try:
            proofs.RATTLE = root
            try:
                proofs.compare(*pair,"failure")
            except ValueError as error:
                assert "differs from the earlier proof" in str(error),error
            else:
                raise AssertionError("differing result was missed")
            assert changed in (root/("disagreement-"+target+"-plain.txt")).read_text()
            print("Rejected one deliberately changed sample hash and left the stop notice")
        finally:
            os.chdir(old)
