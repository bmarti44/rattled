#!/usr/bin/env bash
# By the Rattled project. Compare both target compilers on every program refused for starting threads.
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
export LC_ALL=C
case $1 in aarch64-linux|aarch64-macos) ;; *) exit 2 ;; esac
tools/ci/use-antt
sha256sum rattle/build/rattle
# Stop when both compilers that run on x86-64 have been made. There is no native compiler in this trial.
file=rattle/targets/aarch64-linux/tests/whole.sh
grep -qx 'compiler build/rattle' "$file"
bash -c "$(sed '/^compiler build\/rattle$/q' "$file")" "$file" "$1"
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
ordered=base+options("options with ordered loads")+["--jobs=2"]
_,_,_,asked,wrong=v.listed(target)
if wrong:v.fail(str(wrong))
assert target in v.said(v.COMPILER,"--version")
print("ASK",target,len(asked),flush=True)
start=time.time()
done,stopped=v.build(base,asked,"mir")
if stopped:
    print("MIR",target,"failed",len(stopped),dict(list(stopped.items())[:20]))
assert done | set(stopped)==set(asked)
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
# Compare with https://github.com/bmarti44/rattled/actions/runs/52690844267.
previous=json.load(open("trial/ordered-programs-244.json"))[target]
regressions={k for k,s in previous.items() if not s and (k not in found or found[k] is not None)}
newly_accepted={k for k in previous if previous[k] and k in found and found[k] is None}
changed={k for k,s in bad.items() if s!=previous.get(k)}
print("Previously accepted",len(previous)-sum(map(bool,previous.values())),"of",len(previous))
print("New answers",sorted(newly_accepted))
print("Regression",sorted(regressions))
print("New reasons",sorted(changed))
print("Newly covered",sorted(set(to_check)-set(previous)))
print("Missing",sorted(set(previous)-set(to_check)))
assert not stopped and not regressions and set(previous)<=set(to_check)
for label in ("//tests/programs/counter:counter","//compiler/backend/runtime/tests:runtime_example.proved"):
    assert found[label] is None,label
if target=="aarch64-macos":
    assert found["//tests/programs/reopen:reopen"] is None
for kind in ("claim","demo"):
    label=f"//examples/ray_tracer/{kind}:{kind}"
    if found[label] is not None:
        assert "a verdict goes only with the baseline generator" in found[label],label
for k in changed:
    assert k.startswith(("//compiler/","//targets/aarch64-", "//examples/ray_tracer/")),k
print("Each remaining refusal or proof failure is reported above as NO ANSWER.")

PY
