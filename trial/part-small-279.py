#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Test the transfer and comparison code against two pinned archives from the earlier trial."""
from pathlib import Path
import json, os, sys, tempfile
sys.path.insert(0,"tools/ci")
import target_proofs as proofs

pair = proofs.COMPILER
target, language = pair
base = Path("prev/measurements")
where = proofs.library.destination(proofs.RATTLE, proofs.THEOREMS)

if sys.argv[1]=="select":
    import hashlib, zipfile
    records = json.loads((base/"records").read_text())
    known = dict(line.split()[::-1] for line in (base/"entries").read_text().splitlines())
    chosen = {}
    used=0
    seconds=0
    for key, label, size, cpu in sorted(records,key=lambda row:(-row[3]/row[2],row[1])):
        if key not in known or not label.startswith("compiler/") or not label.endswith(".theorem"):
            continue
        if used+size<=1_250_000_000 and cpu>0:
            chosen[key]=size
            used+=size
            seconds+=cpu
    print("Selected",len(chosen),"steps",used,"bytes",seconds,"CPU seconds")
    assert len(chosen)>=70 and seconds>17500
    source=json.loads(os.environ["EARLIER"])
    assert source["workflow_run"]["id"]==52720686028 and source["name"]=="kept-2"
    path=Path("before.zip")
    proofs.download(source,path)
    out=Path("selected")
    out.mkdir()
    with zipfile.ZipFile(path) as z:
        for key,size in chosen.items():
            assert Path(key).name == key and z.getinfo(key).file_size==size
            data=z.read(key)
            assert hashlib.sha256(data).hexdigest()==known[key]
            (out/key).write_bytes(data)
    sys.exit()
if sys.argv[1]=="get":
    import subprocess
    prior=os.environ["THEOREMS"]
    url="repos/bmarti44/rattled/actions/artifacts/"+prior
    item=json.loads(subprocess.check_output(["gh","api",url]))
    assert item["workflow_run"]["head_sha"]==os.environ["GITHUB_SHA"]
    assert str(item["workflow_run"]["id"])==os.environ["GITHUB_RUN_ID"]
    assert str(item["id"])==prior and item["name"]=="compiler-theorems" and not item["expired"]
    assert item["digest"].removeprefix("sha256:")==os.environ["DIGEST"].removeprefix("sha256:")
    assert 0<item["size_in_bytes"]<1_251_000_000
    proofs.find=lambda key, limit:item
    proofs.get(*pair)
    expected=dict(line.split()[::-1] for line in (base/"entries").read_text().splitlines())
    sample=json.loads((where/"sample.json").read_text())
    present={p.name for p in where.glob("*.tar")}
    common=set(expected)&(present|set(sample))
    print("All",len(present)+len(sample),"shared",len(common),"sample",len(common&set(sample)))
    assert len(common)>35 and common&set(sample) and common&present
    assert all(expected[key]==sample[key] for key in common&set(sample))
else:
    proofs.compare(*pair, "success")
    assert not (proofs.RATTLE/proofs.FOLDER).exists()
    # Work with a separate copy of the expected hashes after Bazel has finished.
    with tempfile.TemporaryDirectory(dir=".") as fresh:
        old=Path.cwd()
        original = proofs.RATTLE.resolve()
        sample=json.loads((where/"sample.json").read_text())
        names = {p.name for p in (original/"bazel-bin").glob("**/*.compiler-record/*.tar")}
        assert set(sample) & names
        changed = sorted(set(sample) & names)[0]
        sample[changed]="f"*64
        root = Path(fresh).resolve()
        folder = root/proofs.THEOREMS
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
            assert changed in (root/("disagreement-"+target+"-compiler.txt")).read_text()
            print("Rejected one deliberately changed sample hash and left the stop notice")
        finally:
            os.chdir(old)
