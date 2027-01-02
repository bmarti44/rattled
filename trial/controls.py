# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Negative controls. Run before building anything."""
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
import kernels
import steps


def refuses(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError(f)


report = ["proof-family-v1 4 begin core 2 0 10 6"]
for family in ("needs.callee", "needs.lemma"):
    report.append("proof-family-v1 4 " + family + " 1 0 5 3 4 0 10 8" + " 0" * 8)
report.append("proof-family-v1 4 end")
label = steps.LABELS[0]
same = f"INFO: From Checking the contracts of {label}:\n" + "\n".join(report) + "\n"
block = same.replace("contracts", "theorem")
assert steps.families(steps.theorem(same+block, label), "core")["needs.lemma"]["elab"] == 10
refuses(steps.theorem, same, label)
refuses(steps.theorem, block+block, label)
assert steps.families("\n".join(report), "core")["needs.lemma"]["kernel"] == 8
for bad in [report[:-1], report[1:], report[:1] + report[2:], report[:2] + report[1:]]:
    refuses(steps.families, "\n".join(bad), "core")

one = ({"reads":["x"],"rests-on":[]},b"interface",b"statement",b"shown")
other = ({"reads":["y"],"rests-on":[]},*one[1:])
compare.compare_parts(one, other, "same")
for ix,item in enumerate(({"rests-on":["ax"]},b"other",b"other",b"other")):
    refuses(compare.compare_parts, one, (*one[:ix],item,*one[ix+1:]), "fault")

def stamped(h):
    return b"rattle 123456789abcdef0 proof\n" + bytes(8) + b"RattleChecker " + h + b" Tests.antt\naxiom: x\n\0goal"
x,y = b"a"*64,b"b"*64
assert compare.stamped(stamped(x),x) == compare.stamped(stamped(y),y)
refuses(compare.stamped, stamped(x),y)
assert compare.stamped(b"passed\n",x) == b"passed\n"
for text in (b"passed",b"failed\n"):
    refuses(compare.stamped, text,x)
for fault in (stamped(y).replace(b"goal",b"changed"),stamped(y).replace(b"axiom: x",b"axiom: y")):
    assert compare.stamped(stamped(x),x) != compare.stamped(fault,y)

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "log"
    p.write_text('{"targetLabel": "broken"')
    refuses(compare.outputs, p)
    events = []
    for label in steps.LABELS:
        stem = label[2:].replace(":","/")
        for phase in ("contracts","typing","theorem"):
            main = stem+"."+phase
            files = [main]
            if phase == "theorem":
                files += [main+".cache/Rattle-c-crate-"+k+".oantt" for k in ("goals","answers","needs")]
            event = dict(targetLabel=label,mnemonic="Rattle"+phase.title(),
                         actualOutputs=[dict(path="x/bin/"+f,digest=dict(hash="h")) for f in files])
            events.append(json.dumps(event,indent=2))
    p.write_text("".join(events))
    assert len(compare.outputs(p)[0]) == 18
    for bad in (events[:-1],events+events[:1],[]):
        p.write_text("".join(bad))
        refuses(compare.outputs, p)
    names = ["Prim.a","m.a","m-crate-needs.piece'4.b.c","RattleChecker.t"]
    own = {"m","m-crate-needs.piece'4"}
    required = {"RattleChecker.t"}
    sample = "begin-check\n" + "".join(f"charge\t0\t{v}\t{n}\n" for n,v in zip(names,[2,3,5,7]))
    p.write_text(sample+sample)
    assert kernels.charges(p,own,required)["own_steps"] == 8
    refuses(kernels.charges,p,own,{"RattleChecker.missing"})
    p.write_text(sample+"begin-check\n")
    refuses(kernels.charges,p,own,required)
print("Comparison and counting controls passed")
