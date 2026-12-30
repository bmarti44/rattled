#!/usr/bin/env bash
# By the Rattled project. Compare both target compilers on every program refused for starting threads.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
case $1 in aarch64-linux|aarch64-macos) ;; *) exit 2 ;; esac
tools/ci/use-antt
sha256sum rattle/build/rattle
# Stop when both compilers that run on x86-64 have been made. There is no native compiler in this trial.
bash rattle/targets/aarch64-linux/tests/whole.sh "$1" --cross-only
sha256sum rattle/build/rattle{,.ordered}
rattle/build/rattle --version
rattle/build/rattle.ordered --version
mkdir -p answers
python3 -u - "$1" <<'PY'
import os, re, sys, time, json
from pathlib import Path
sys.path.insert(0,str(Path('rattle/targets').resolve()))
import verdicts as v
target=sys.argv[1]
about=(v.RATTLE / "targets" / target / "verdict.txt").read_text()
def options(key):
    return re.search("^"+key+": (.*)$",about,re.MULTILINE)[1].split()
base=options("options")+["--define=checked=off"]
ordered=base+options("options with ordered loads")
reasons,_,_,asked,wrong=v.listed(target)
if wrong:v.fail(str(wrong))
assert target in v.said(v.COMPILER,"--version")
print("ASK",target,len(asked),flush=True)
start=time.time()
done,stopped=v.build(base,asked,"mir")
assert target == "aarch64-macos"
assert len(asked)==len(set(asked))==987
expected_failure="error: nothing named `linux` is in scope"
expected={k:r for k,r in reasons.items() if r==expected_failure}
assert len(expected)==20
print('MIR refusal check',len(stopped),'found of',len(expected),'expected')
assert stopped==expected,(stopped.keys()^expected.keys(),stopped)
assert all(v.judged(k,r,reasons,[]) is None for k,r in stopped.items())
assert not done & set(stopped) and done | set(stopped)==set(asked)
v.write_answers("answers/unsupported.tsv", stopped)
root=v.said("bazelisk","info",*base,"execution_root").strip()
plain={}
for i in range(0,len(done),210):
    labels=sorted(done)[i:i+210]
    paths=v.files_of_mir(base,labels)
    for label in labels:plain[label]=v.refusal(root,label,paths[label])
to_check=sorted(k for k,s in plain.items() if s and " starts a thread, which a verdict by this compiler doesn't allow" in s)
print("PLAIN",target,len(done),"of",len(asked),"ordered needed",len(to_check),"elapsed",round(time.time()-start))
v.write_answers("answers/why.tsv",{k:plain[k] for k in to_check})
assert len(to_check)>70 and "//tests/programs/counter:counter" in to_check
found=dict.fromkeys(to_check,"not checked")
ordinary=v.COMPILER.with_name("rattle.plain")
alternative=v.COMPILER.with_name("rattle.ordered")
start=time.time()
os.replace(v.COMPILER,ordinary)
try:
    os.replace(alternative,v.COMPILER)
    try:
        assert target in v.said(v.COMPILER,"--version")
        v.ask(ordered,found)
    finally:
        os.replace(v.COMPILER,alternative)
finally:
    os.replace(ordinary,v.COMPILER)
    v.write_answers("answers/ordered.tsv",found)
assert sorted(found)==to_check
bad={k:s for k,s in found.items() if s is not None}
print("ORDERED",target,len(found)-len(bad),"of",len(found),"elapsed",round(time.time()-start))
for label,why in bad.items():print("NO ANSWER",label,why[:400])
print("Only the separate verdict.sh invocation checks the proof with both kernels.")
# Replay the entire set of thread answers from 52742720627.
with open('trial/ordered-mac-336.json') as f: saved=json.load(f)
assert len(found)==98 and {k:plain[k] for k in to_check}==saved['reasons']
assert found==saved['answers'],sorted(k for k,r in found.items() if r!=saved['answers'].get(k))
# A different failure and a new success each call for review.
assert sum(r is None for r in found.values())==89
for label in ('//tests/programs/reopen:reopen','//tests/programs/counter:counter','//compiler/backend/runtime/tests:runtime_example.proved'):
    assert found[label] is None,label
print('All 98 thread answers matched, including the nine refusals. Twenty unrelated MIR failures matched their named exceptions.')
PY
