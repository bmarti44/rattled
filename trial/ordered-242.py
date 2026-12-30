#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Test the transfer and comparison code against the ordered builds of this trial."""
from pathlib import Path
import json, os, sys, tempfile
sys.path.insert(0,"tools/ci")
import target_proofs as proofs

target = "aarch64-"+os.environ["OS"]
pair = target, "ordered"
base = Path("prev/measurements")
where = proofs.RATTLE / proofs.kept_proofs.KEPT

if sys.argv[1]=="get":
    # This trial takes its own exact producer. Ordinary Tests require green main ancestry.
    import earlier
    number=int(os.environ["GITHUB_RUN_ID"])
    key=proofs.name(*pair)
    assert (base/"key").read_text().strip()==key, key
    found=json.loads(earlier.get(f"runs/{number}/artifacts?per_page=100"))["artifacts"]
    [pinned]=[item for item in found if item["name"]==key and not item["expired"]]
    assert pinned["workflow_run"]["id"]==number
    assert pinned["workflow_run"]["head_sha"]==os.environ["GITHUB_SHA"]
    assert 0<pinned["size_in_bytes"]<=proofs.LIMIT
    print("Taking",pinned["size_in_bytes"],"bytes",pinned["digest"],flush=True)
    proofs.find = lambda key: pinned
    proofs.get(*pair)
    expected = dict(line.split()[::-1] for line in (base/"entries").read_text().splitlines())
    sample = json.loads((where/"sample.json").read_text())
    present = {p.name for p in where.glob("*.tar")}
    assert len(expected) > 100 and len(sample)==(len(expected)+9)//10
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
        assert names == set(sample)
        changed = sorted(names)[0]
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
            assert changed in (root/("disagreement-"+target+"-ordered.txt")).read_text()
            print("Rejected one deliberately changed sample hash and left the stop notice")
        finally:
            os.chdir(old)
