#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Measure which program tests ask Bazel to compile the prover into the executable
# and whether giving those tests one builder changes the count of tests.
set -euo pipefail
python3 -B - <<'PY'
import importlib.util,json,sys
from collections import Counter
from pathlib import Path
path=Path('rattle/targets/aarch64-linux/tests/run.py')
spec=importlib.util.spec_from_file_location('runner',path)
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
rules=[json.loads(line)['rule'] for line in r.query(f"kind('_test rule$', {r.ALL})", "--output=streamed_jsonproto")]
programs={rule['name']:rule for rule in rules if r.runs_program(rule)}
print('Programs',len(programs),flush=True)
existing=set(r.query(r.WITH_PROOFS))
group="kind('_test rule$', rdeps(//..., //compiler/antt-facade))"
for root in ("//compiler/antt", "//compiler/antt-facade"):
    group=f"kind('^_crate_test rule$', rdeps(//..., {root}))"
    options=['--noimplicit_deps','--notool_deps']
    print(root)
    together = programs.keys() & set(r.query(group,*options))
    print(options,len(together),'that use the prover',len(existing & together),'both',flush=True)
    if len(together) < 80:
        print(sorted(together))
    else:
        print(Counter(l.split('/')[2] for l in together).most_common(10))
for label in ('//compiler/antt/tests:antt_tests_run','//compiler/backend/abi/tables/tests/deep:deep.baseline_test','//compiler/proving/drafts/tests:drafts_tests_run'):
    print('via',label, r.query(f"somepath({label},//compiler/antt-facade)")[:18])
print("rule types",Counter(p["ruleClass"] for p in programs.values()))
for platform,n in [('aarch64-macos',6),('aarch64-linux',12)]:
    r.ON_MACOS='macos' in platform
    r.MISSING=path.parents[2]/platform/'tests/missing.txt'
    r.SECONDS=r.MISSING.with_name('seconds.txt')
    listed,folders=r.missing()
    rules={l:it for l,it in programs.items() if not (l.startswith(folders) or listed.get(l,'').startswith(r.NEVER))}
    part=rules.keys() & existing
    used=rules.keys() & together
    print(platform,'proofs',sorted(part)[:9],len(part),'prover',sorted(used)[:13],len(used))
    for which in (part,part|used):
        weights=r.seconds(rules,which)
        sets=r.divide(weights,n,which)
        print('DIVIDED', [len(s) for s in sets], 'facade', [len(set(s) & used) for s in sets], 'timing', [int(r.lasts([weights[l] for l in s])) for s in sets])
PY

