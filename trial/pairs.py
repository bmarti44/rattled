# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Replay real commands with a fresh output directory, unchanged build IDs and each build's own inputs."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

STEPS = {'logic':'bazel/checked_logic.logic', 'contracts':'library/core/core.contracts',
         'theorem':'library/core/core.theorem','verdict':'tests/programs/reports/reports.verdict'}


def commands(file):
    result={}
    for action in json.loads(file.read_bytes())['actions']:
        args=action.get('arguments',[])
        if '--output' not in args:
            continue
        original=args[args.index('--output')+1]
        for step, ending in STEPS.items():
            if not original.endswith('/'+ending):
                continue
            # Logic is behind a shell that only sets -e and runs the compiler. This target has no base.
            assert step not in result and action['mnemonic']=='Rattle'+step.title()
            assert args.count('--output')>=1 and '--no-module-files' not in args and '--trial' not in args
            assert step in args and not any(word.startswith('@') or word.endswith('.params') for word in args)
            words=args[args.index(step):]
            env={it['key']:it.get('value','') for it in action.get('environmentVariables',[])}
            result[step]=words,env
    if set(result)!=set(STEPS):
        raise SystemExit(f'{file} missing {set(STEPS)-set(result)}')
    return result


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(work, out, label, arm, step, command):
    root=work/arm
    cwd=work/('cache-'+arm)/'execroot/_main'
    folder=work/'outputs'
    folder.mkdir()
    args,env=command
    args=list(args)
    outputs={}
    for k,word in enumerate(args):
        if word=='--output':
            original=cwd/args[k+1]
            assert original.exists() and original.name not in outputs
            outputs[original.name]=original
            args[k+1]=str(folder/original.name)
    if step=='logic':
        (folder/Path(STEPS[step]).name).mkdir()
    prefix=f'{step}-{label}'
    os.sync()
    with (work/'log').open('w') as log:
        run=subprocess.run(['/usr/bin/time','-f','%e,%U,%S,%M,%x','-o',out/(prefix+'.time'),
                            root/'rattle/build/rattle',*args],cwd=cwd,env={**env,'RATTLED_PROOF_TIMES':'1'},
                           stdout=log,stderr=subprocess.STDOUT)
    os.sync()
    lines=(work/'log').read_text(errors='replace').splitlines()
    if run.returncode!=0:
        print('\n'.join(lines[-25:]))
        raise SystemExit(f'{prefix} exit {run.returncode}')
    (out/(prefix+'.timers')).write_text(''.join(line+'\n' for line in lines
           if line.startswith(('rattle-time-v1 ','antt-time-v1 ','proof-family-v1 '))))
    values=(out/(prefix+'.time')).read_text().strip()
    print(prefix,'wall,user,system,peak KiB,status',values,flush=True)
    files={p.name:digest(p) for p in sorted(folder.iterdir()) if p.is_file()}
    if step=='logic':
        name=Path(STEPS[step]).name
        assert any((folder/name).rglob('*.oantt'))
        for mark in ('begun','libraries'):
            files[mark]=digest(folder/name/mark)
            assert files[mark]==digest(outputs[name]/mark), f'{prefix} different logic {mark}'
    else:
        for name,original in outputs.items():
            assert files[name]==digest(original), f'{prefix} differs from Bazel for {name}'
    (out/(prefix+'.files')).write_text(json.dumps(files,sort_keys=True)+'\n')
    shutil.rmtree(folder)
    return files


def main(work,out):
    actions={arm:commands(work/(arm+'.json')) for arm in ('old','new')}
    assert actions['old']==actions['new'], 'two different workloads'
    errors=[]
    for step in STEPS:
        results=[run(work,out,str(i)+arm,arm,step,actions[arm][step])
                 for i,arm in enumerate(('old','new','new','old'),1)]
        # Two stock builds have different source and linker stamps. Save
        # both digests. The separate L/N control requires exact equality.
        print(step, 'stock equality',results[0]==results[1],flush=True)
        if results[0]!=results[3] or results[1]!=results[2]:
            errors.append(step)
    if errors:
        raise SystemExit(f'Different files: {errors}')


if __name__=='__main__':
    main(*map(Path, sys.argv[1:]))
