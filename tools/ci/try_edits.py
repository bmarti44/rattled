#!/usr/bin/env python3
"""Compare the fifteen edits of edit_trials.json. Runs as outside in the trial only."""
import os, subprocess, sys, json, time, hashlib, re, shutil, traceback
from pathlib import Path
import projects

repo=Path(__file__).resolve().parents[2]
cases=json.loads((repo/'tools/ci/edit_trials.json').read_text())
work=Path('/outside')
assert os.geteuid()!=0 and Path.home()==work and os.environ.get('USE_BAZEL_VERSION')
out=work/'results'
out.mkdir(exist_ok=True)
def run(words,cwd,key,env=None):
    start=time.monotonic()
    task=subprocess.run(words,cwd=cwd,env=env,capture_output=True,timeout=2400)
    elapsed=time.monotonic()-start
    (out/(key+'.stdout')).write_bytes(task.stdout)
    (out/(key+'.stderr')).write_bytes(task.stderr)
    return task, round(elapsed,4)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def refusal(message):
    return "has goals" in message or "the goal is false" in message or "the goal does not follow" in message

def test(c):
    name=c["target"].split(':')[1]
    folder=work/name
    projects.fetch(c,folder)
    source=folder/c['source']
    assert source.is_file() and source.resolve()==source
    text=source.read_text()
    def change(case):
        if case=='seed': return text
        before,after=c[case]
        assert text.count(before)==1
        return text.replace(before,after)
    def runner(case,how,key):
        exe=work/'program'
        env=dict(os.environ,XDG_CACHE_HOME=str(work/'proof-cache'))
        cmd=[repo/'rattle/rattle-run','--output',exe]
        if how=='clean': cmd+=['--disk-cache=off']
        run1,seconds=run([*cmd,folder],work,key,env)
        message=run1.stderr.decode(errors='replace')
        reused='rattle-run: takes the proofs' in message
        message='\n'.join(s for s in message.splitlines() if not s.startswith("rattle-run: takes the proofs"))
        if case=='mistake':
            assert run1.returncode==1 and not exe.exists() and refusal(message),message[:1010]
        else:
            assert run1.returncode==0 and exe.is_file() and 'rattle-run: proved' in message,message[:900]
        assert reused==(case!='seed' and how=='kept'),message[:1000]
        outputs={}
        if not run1.returncode:
            outputs[exe.name]=sha(exe)
            ran,unused=run([exe],work,key+'-ran')
            outputs['status']=ran.returncode
            assert ran.returncode>=0
            for label,data in (('output',ran.stdout),('errors',ran.stderr)):
                outputs[label]=hashlib.sha256(data).hexdigest()
        return seconds, dict(outputs=outputs,diagnostics=message,status=run1.returncode,stdout=run1.stdout.hex())
    def bazel(case,how,key):
        mode='report' if how=='kept' else 'off'
        cmd=['bazelisk','--ignore_all_rc_files','build',f'--override_module=rattle={repo}/rattle','--lockfile_mode=off','--noshow_progress','--worker_sandboxing','--worker_max_instances=RattleEdits=1','--strategy=RattleEdits=worker','--color=no','--jobs=3',f'--define=proof_worker={mode}',c['target']]
        r,seconds=run(cmd,folder,key)
        message=r.stderr.decode(errors='replace')
        details=[s for s in message.splitlines() if any(x in s for x in ('Rattle proof worker','made:','again:'))]
        print(key,seconds,r.returncode,details[:6],flush=True)
        outputs={}
        if case=='mistake':
            assert r.returncode==1 and refusal(message),message[-1550:]
        else:
            assert r.returncode==0,message[-1450:]
            for path in sorted((folder/'bazel-bin').glob(name+'.*')):
                if path.is_file() and path.suffix != '.params': outputs[path.name]=sha(path)
            assert name+'.theorem' in outputs,outputs
        if how=='clean':
            assert 'Rattle proof worker' not in message,message[-1230:]
        elif case!='seed':
            assert 'Rattle proof worker resumed' in message,message[-1230:]
        else:
            assert 'Rattle proof worker' in message,message[-1230:]
        diagnostics=''
        if case=='mistake':
            lines=message.splitlines()
            first=next(i for i,s in enumerate(lines) if refusal(s))
            last=next((i for i,s in enumerate(lines) if i>first and s.startswith(('Rattle proof worker','Target ','INFO:','ERROR:'))),len(lines))
            diagnostics='\n'.join(lines[first:last]).strip()
        return seconds,dict(outputs=outputs,diagnostics=diagnostics,status=r.returncode)
    step=runner if c["way"]=='runner' else bazel
    results={}
    for how in ('kept','clean'):
        for case in ('body','contract','mistake'):
            for attempt in ('seed',case):
                key='-'.join((name,how,case,attempt))
                if attempt=='seed' and c['way']=='runner':
                    cache=work/'proof-cache'
                    if cache.exists(): shutil.rmtree(cache)
                value=change(attempt)
                source.write_text(value)
                seconds,result=step(attempt,how,key)
                assert source.read_text()==value
                results[key]=dict(seconds=seconds,result=result)
                (out/(name+'.json')).write_text(json.dumps(results,indent=2))
                print(key,seconds,flush=True)
                if how=='clean':
                    earlier=results[key.replace('-clean-','-kept-')]['result']
                    assert earlier==result,(earlier,result)
    if c['way']=='bazel': subprocess.run(['bazelisk','--ignore_all_rc_files','shutdown'],cwd=folder)
case=next(c for c in cases if c['target']=='//:'+sys.argv[1])
try: test(case)
except Exception:
    (out/'problem.txt').write_text(traceback.format_exc())
    sys.exit(1)
