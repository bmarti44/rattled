#!/usr/bin/env python3
"""Two independent hosted jobs for one outside project. Only next.proofs crosses jobs."""
from pathlib import Path
import sys, subprocess, os, time, hashlib, json, re, traceback, shutil
import projects

root=Path(__file__).resolve().parents[2]
home=Path('/outside')
assert os.geteuid()!=0 and Path.home()==home and os.environ['USE_BAZEL_VERSION']
out=home/'results'
out.mkdir()
project=next(x for x in json.loads((root/'tools/ci/edit_trials.json').read_text()) if x['way']=='github')
folder=home/'systems'
script=root/'rattle/rattle-run'
records={}
def sha(data):
    return hashlib.sha256(data).hexdigest()
def trial(step, mode):
    key=step+'-'+mode
    program=home/'program'
    cmd=[script,'--disk-cache=off','--output',program]
    if mode=='save':
        cmd+=['--save-proofs',home/'next.proofs']
    if mode=='kept':
        cmd+=['--suggested-proofs',root/'incoming/next.proofs']
    start=time.monotonic()
    ran=subprocess.run([*cmd,folder],cwd=home,capture_output=True,timeout=1800)
    elapsed=round(time.monotonic()-start,4)
    (out/(key+'.stderr')).write_bytes(ran.stderr)
    note=re.compile(rb'(?m)^(?:note: )?arithmetic proofs used (\d+), refused (\d+), unused (\d+), available (\d+)\n')
    counts=note.findall(ran.stderr)
    diagnostics=note.sub(b'',ran.stderr)
    result=dict(diagnostic=sha(diagnostics),stdout=sha(ran.stdout),status=ran.returncode)
    if step=='mistake':
        assert ran.returncode==1 and not program.exists() and (b'has goals' in diagnostics or b'the goal is false' in diagnostics),diagnostics[-980:]
    else:
        assert ran.returncode==0 and program.is_file() and b'rattle-run: proved' in diagnostics,diagnostics[-980:]
        result['executable']=sha(program.read_bytes())
        env=subprocess.run([program],cwd=home,capture_output=True,timeout=45)
        assert env.returncode>=0
        result['ran']=[env.returncode,sha(env.stdout),sha(env.stderr)]
    records[key]=dict(seconds=elapsed,counts=[[int(v) for v in row] for row in counts],result=result)
    (out/'timing.json').write_text(json.dumps(records,indent=2))
    print(key,elapsed,counts,flush=True)
    return result
def run():
    checked=home/'pinned'
    projects.fetch(project,checked)
    for part in ('src','specs','proofs','lemmas'):
        source=checked/part
        if not source.exists():continue
        assert source.is_dir() and not source.is_symlink()
        assert all(not p.is_symlink() and (p.is_dir() or p.is_file()) for p in source.rglob('*'))
        shutil.copytree(source,folder/part)
    file=folder/project['source']
    src=file.read_text()
    if sys.argv[1]=='producer':
        seed=trial('seed','clean')
        saved=trial('seed','save')
        assert saved==seed,(saved,seed)
        path=home/'next.proofs'
        data=path.read_bytes()
        assert data.startswith(b'rattled arithmetic 1\n') and 0<len(data)<=1048576
        (out/'next.proofs').write_bytes(data)
        print('rows',len(data.splitlines())-1,'digest',sha(data))
    else:
        assert sys.argv[1]=='consumer'
        proof=root/'incoming/next.proofs'
        initial=proof.read_bytes()
        assert initial.startswith(b'rattled arithmetic 1\n') and len(initial)<=1048576
        print('rows',len(initial.splitlines())-1,'digest',sha(initial))
        for number,case in enumerate(('body','contract','mistake')):
            before,after=project[case]
            assert src.count(before)==1
            value=src.replace(before,after)
            file.write_text(value)
            compared=[]
            for mode in (('kept','clean') if number%2==0 else ('clean','kept')):
                compared.append(trial(case,mode))
                assert file.read_text()==value and proof.read_bytes()==initial
            assert compared[0]==compared[1],compared
        assert any(row[0]>0 for key,r in records.items() if key.endswith('-kept') for row in r['counts']),'no suggested sums were used'
try: run()
except Exception:
    (out/'problem.txt').write_text(traceback.format_exc())
    raise

