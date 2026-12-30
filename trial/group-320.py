#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare sets of existing numbered parts with the same labels run together."""
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import zipfile

# Artifacts of run 52696929288 at b4cc7e51870da71da63f007704697dd1c300e275
PINS = {'part-17': [18222977118, '95bc2e8841b9bacaf6148092e85e7726ef63425f082bef3f9b5827cafade2516'], 'part-20': [18222107300, '649f83ff7ed9f7aa992577b8aa753e6dbd7d8d3906f2ac6fec1328fc2c4f7f74'], 'part-18': [18221799814, '8a2a27a43f5d30bc2b52ad130c619caf36c0d0e2974c4e02d1f6a4c16b2d02c6'], 'part-15': [18221743109, 'ea835b129fbe1f71f653bf9b8750f66dd0375f7598a84c3c8402ba9cf5e9b968'], 'part-19': [18221578610, 'be2488e55535fd049236d9672878f59d14594f290d58f673f0aee3a7c420f8ae'], 'part-16': [18221562167, 'f2a52d3400e8455be51e13611373036e3f2ce74857c51e635e344e933d3afbc3'], 'part-14': [18221176024, '3c6ec904b8471867026fada6987aa64726cd65946bb6e6e60fc638ed7d9b4d03'], 'compiler': [18219463372, '1bebd999a14c57115466711bb062ee52aa97d8f9cec7201e06fe05db9913a1ed']}
BANDS = (1, 1, 1, 1, 1, 3, 2, 2, 1)
GROUPS = {14: (14, 15, 16), 15: (17, 18), 16: (19, 20)}
part = int(sys.argv[2])
parts = GROUPS[part]


def fetch(name):
    number, want = PINS[name]
    data = subprocess.check_output(["gh", "api", f"repos/bmarti44/rattled/actions/artifacts/{number}/zip"])
    assert hashlib.sha256(data).hexdigest() == want, name
    return zipfile.ZipFile(io.BytesIO(data))


def setup():
    Path("compiler").mkdir()
    with fetch("compiler") as z:
        for name in ("rattle", "antt"):
            Path("compiler", name).write_bytes(z.read(name))
    wanted = {}
    outputs = {}
    cpu = {}
    for n in parts:
        with fetch(f"part-{n}") as z:
            result = json.loads(z.read(f"results-{n}-of-21.json"))
            proof = json.loads(gzip.decompress(z.read(f"proofs-{n}.json.gz")))
        assert not (set(wanted) & set(result))
        wanted.update((key, x["status"]) for key,x in result.items())
        for path,value in proof["outputs"].items():
            assert outputs.setdefault(path,value) == value, path
        for kind, (_, seconds) in proof["kinds"].items():
            cpu[kind] = cpu.get(kind,0) + (seconds or 0)
    assert set(wanted.values()) <= {"PASSED","BUILT"}
    assert outputs
    Path("original.json").write_text(json.dumps([wanted,outputs,cpu]))
    print("ORIGINAL",parts,len(wanted),len(outputs),sum(cpu.values()),cpu.get("RattleTheorem"),cpu.get("RattleVerdict"))


def test():
    sys.path.insert(0,"tools/ci")
    import tests
    original = tests.part_of

    def grouped(weights, alone, n, total):
        assert len(alone)==8 and total==17 and n==part
        rank=n-1-len(alone)
        begin=1+len(alone)+sum(BANDS[:rank])
        numbers=tuple(range(begin,begin+BANDS[rank]))
        assert numbers==parts
        chosen=sorted(label for k in numbers for label in original(weights,alone,k,21))
        assert chosen==sorted(json.loads(Path("original.json").read_text())[0])
        return chosen
    tests.part_of=grouped
    extra=[tests.TOGETHER] if part==16 else []
    sys.exit(tests.main(str(part),"17","--define=checked=off","--cache_test_results=no",*extra))


def compare():
    root=Path("measurements")
    wanted, hashes, cpu=json.loads(Path("original.json").read_text())
    result=json.loads((root/f"results-{part}-of-17.json").read_text())
    found={key:x["status"] for key,x in result.items()}
    proof=json.load(gzip.open(root/f"proofs-{part}.json.gz"))
    made=proof["outputs"]
    now={kind:(sec or 0) for kind,(_,sec) in proof["kinds"].items()}
    meta=json.loads((root/f"part-{part}.json").read_text())
    print("TIME",meta["minutes"],"DISK",meta["disk_gib"],"MEMORY",meta["memory_gib"])
    print("CPU",round(sum(cpu.values())),round(sum(now.values())))
    for k in ["RattleTheorem","RattleVerdict","RattleContracts","TestRunner"]:
        print(k,round(cpu.get(k,0)),round(now.get(k,0)))
    bad=[name for name in sorted(set(wanted)|set(found)) if wanted.get(name)!=found.get(name)]
    failures=[name for name in hashes if made.get(name)!=hashes[name]]
    extras=set(made)-set(hashes)
    print("RESULTS",len(found),"TESTS",list(found.values()).count("PASSED"),"DIFFER",len(bad),bad[:5])
    print("HASHES",len(hashes),"DIFFER",len(failures),failures[:5],"EXTRA",len(extras),sorted(extras)[:4])
    assert not bad and not failures
    print("Every prior result and recorded output matches")

{"setup":setup,"test":test,"compare":compare}[sys.argv[1]]()
