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
r.without_verdicts()
programs={rule['name']:rule for rule in rules if r.runs_program(rule)}
print('Programs',len(programs),flush=True)
existing=set(r.query(r.WITH_PROOFS))
together=set(r.query(r.WITH_PROVER,'--noimplicit_deps','--notool_deps'))
for platform,n in [('aarch64-macos',6),('aarch64-linux',12)]:
    r.ON_MACOS='macos' in platform
    r.BUILD_PROVER=900 if r.ON_MACOS else 570
    r.MISSING=path.parents[2]/platform/'tests/missing.txt'
    r.SECONDS=r.MISSING.with_name('seconds.txt')
    listed,folders=r.missing()
    rules={l:it for l,it in programs.items() if not (l.startswith(folders) or listed.get(l,'').startswith(r.NEVER))}
    part=rules.keys() & existing
    used=rules.keys() & together
    print(platform,len(rules),'tests',len(part),'need proofs','prover',sorted(used))
    assert len(used)==2
    for shared in [set(),used]:
        weights=r.seconds(rules,part,shared)
        grouped=r.divide(weights,n,part,shared)
        assert sorted(l for g in grouped for l in g)==sorted(rules)
        assert sum(bool(part.intersection(g)) for g in grouped)==1
        print('with prover', [len(set(s) & used) for s in grouped], 'timing', [int(r.lasts([weights[l] for l in s])) for s in grouped])
        if shared:
            assert sum(bool(used.intersection(g)) for g in grouped)==1
            print("all prover tests on one machine, proof tests on one machine, and every test assigned exactly once")
if used:
    Path('facade-tests').write_text('\n'.join(sorted(used)))
PY
cd rattle
bazelisk test --noshow_progress --test_output=errors --norun_validations --target_pattern_file=../facade-tests --profile=/tmp/together.gz
python3 - <<'PY'
import gzip,json
a=json.load(gzip.open('/tmp/together.gz'))['traceEvents']
b=[x['name'] for x in a if x.get('cat')=='action processing' and 'Compiling Rust rlib antt_elab (' in x['name']]
print('Rust builds of antt_elab',b)
assert len(b)==1
PY
