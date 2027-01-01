# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Replay real actions with their own inputs. Never pass a cache from one build to another."""
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import time

MEASURE = dict(logic=('logic','bazel/checked_logic.logic'), contracts=('contracts','library/core/core.contracts'),
               theorem=('theorem','library/core/core.theorem'), small=('theorem','tests/programs/reports/reports.theorem'),
               verdict=('verdict','tests/programs/reports/reports.verdict'))
TRAIN = dict(MEASURE, contracts=('contracts','library/std/std.contracts'), theorem=('theorem','library/std/std.theorem'))
CLOCK = '%e,%U,%S,%M,%R,%F,%w,%c,%I,%O,%x'
FIELDS = 'wall user system peak_kib minor major voluntary preempted read write exit'.split()
# Processor minutes from 53146121848. The tiny theorem stratum has under
# 15% of the action's CPU in the two worker timers in the matched run.
# It is just a proxy. Show the sensitivity to using the larger theorem
# for that stratum as well. Never count the rechecks in these minutes.
MINUTES = dict(logic=99.149, contracts=410.413, theorem=1106.613, verdict=355.898)


def need(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def commands(file, targets):
    found={}
    for action in json.loads(file.read_bytes())['actions']:
        args=action.get('arguments',[])
        if '--output' not in args:
            continue
        original=args[args.index('--output')+1]
        for label,(step,ending) in targets.items():
            if not original.endswith('/'+ending):
                continue
            need(label not in found and action['mnemonic']=='Rattle'+step.title(), 'wrong action or duplicate')
            need('--no-module-files' not in args and '--trial' not in args and step in args, 'unexpected mode')
            words=args[args.index(step):]
            need(not any(w.startswith('@') or w.endswith('.params') for w in words), 'unexpanded parameters')
            env={item['key']:item.get('value','') for item in action.get('environmentVariables',[])}
            found[label]=words,env
    need(set(found)==set(targets), f'{file} missing {set(targets)-set(found)}')
    return found


def check(path, value):
    # Establish the reference once and fail on every later mismatch.
    if not path.exists():
        with path.open('x') as f:
            json.dump(value, f, sort_keys=True)
    need(json.loads(path.read_bytes())==value, f'{path.name} differs')


def same(a,b):
    with a.open('rb') as left,b.open('rb') as right:
        while True:
            data=left.read(1024*1024)
            if data!=right.read(1024*1024):return False
            if not data:return True


def identities(path):
    # Read-only diagnostics. A stamp can also change seals and checksums.
    # Nothing is rewritten or ignored by the byte comparison.
    if not path.stat().st_size:return {}
    counts={}
    with path.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as data:
        for match in re.finditer(rb'--@ kernel antt-checked-[^\n]{1,200}\.bid-([a-f0-9]+)\n',data):
            stamp=match[1].decode('ascii')
            counts[stamp]=counts.get(stamp,0)+1
    return counts


def compare(work,out,arm,name,path):
    # Keep every real identity. Compare the actual files and never feed a
    # reference back to a compiler. Save disagreements until after refusals.
    variant='B' if arm=='Bcopy' else arm
    reference=work/'reference'/variant/name
    if not reference.exists():
        reference.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,reference)
    need(same(path,reference),f'{arm} failed to reproduce {name}')
    old=work/'reference'/os.environ.get('ENGINE_ORDER','A')[0]/name
    if arm=='E':
        need(same(work/'reference/D'/name,path),'page switch changed '+name)
    equal=same(old,path)
    with (out/'comparisons.jsonl').open('a') as f:
        row=dict(arm=arm,name=name,equal=equal,original=digest(old),actual=digest(path))
        if not equal:row.update(old_stamps=identities(old),new_stamps=identities(path))
        f.write(json.dumps(row)+'\n')


def control(work,out,name):
    # Compare primary outputs literally as well as their complete manifests.
    commands_here=commands(work/'actions.json',MEASURE)
    check(work/'measuring.json',json.loads(json.dumps(commands_here)))
    for label,(args,env) in commands_here.items():
        need('ENGINE_SIDE' not in env,'unexpected path in a stamp control')
        for i,arg in enumerate(args):
            if arg!='--output':continue
            actual=work/'bazel/execroot/_main'/args[i+1]
            for file in ([actual/'libraries',actual/'begun'] if label=='logic' else [actual]):
                need(same(work/'reference/A'/file.name,file),f'{name} differs at {file.name}')
    check(out/(name+'.exact'),True)


def require_equal(out,order=None):
    order=order or os.environ['ENGINE_ORDER']
    reports=list(out.glob('*/comparisons.jsonl'))
    need({p.parent.name for p in reports}=={a+i for a in order for i in '12'},'missing turns')
    for log in sorted(reports):
        rows=[json.loads(line) for line in log.read_text().splitlines()]
        need({'core.theorem','reports.theorem','core.contracts','reports.verdict','begun','libraries'} <=
             {row['name'] for row in rows},'missing output comparison')
        arm=log.parent.name[0]
        need(all(row['arm']==arm for row in rows),'wrong arm')
        if arm in (order[0],'N'):
            need(all(row['equal'] for row in rows),'same-stamp byte mismatch')
        else:
            # E must already match D literally. D is the same executable.
            key='D' if arm=='E' else arm
            p=out/('control-'+key+'.exact')
            need(p.is_file() and json.loads(p.read_bytes()) is True,'missing same-stamp comparison')


def startup(binary, cwd):
    # Includes process creation. No empty-run subtraction from any reported step.
    before=resource.getrusage(resource.RUSAGE_CHILDREN)
    t=time.monotonic()
    for _ in range(24):
        subprocess.run([binary,'--version'],cwd=cwd,env={},stdout=subprocess.DEVNULL,check=True)
    wall=time.monotonic()-t
    after=resource.getrusage(resource.RUSAGE_CHILDREN)
    return dict(wall=wall/24, user=(after.ru_utime-before.ru_utime)/24, system=(after.ru_stime-before.ru_stime)/24,
                minor=(after.ru_minflt-before.ru_minflt)/24, major=(after.ru_majflt-before.ru_majflt)/24)


def run(work,out,arm,label,action,mode):
    cwd=work/'bazel/execroot/_main'
    binary=work/arm/'rattle'
    fresh=work/'outputs'
    fresh.mkdir()
    args,original_env=action
    args=list(args)
    env={**original_env,'RATTLED_PROOF_TIMES':'1'}
    outputs={}
    for i,item in enumerate(args):
        if item=='--output':
            orig=cwd/args[i+1]
            need(orig.exists() and orig.name not in outputs,f'missing or duplicate {orig}')
            outputs[orig.name]=orig
            args[i+1]=str(fresh/orig.name)
    if label=='logic':
        (fresh/'checked_logic.logic').mkdir()
    prefix=out/(mode+'-'+label)
    if mode=='learn':
        env['LLVM_PROFILE_FILE']=str(work/'profiles'/arm/(label+'-%p.profraw'))
        # Serialize training alone. Production thread and resource flags stay exactly as in aquery.
        need(args.count('--threads')==1,'no thread count')
        args[args.index('--threads')+1]='1'
    if mode in ('record','replay'):
        env['ENGINE_WRITE' if mode=='record' else 'ENGINE_REPLAY']=str(work/'frames')
    timer=prefix.with_suffix('.time')
    cmd=['/usr/bin/time','-f',CLOCK,'-o',timer,binary,*args]
    if mode=='learn':
        cmd=['taskset','-c',str(min(os.sched_getaffinity(0))),*cmd]
    os.sync()
    log=work/'last.log'
    with log.open('wb') as f:
        ret=subprocess.run(cmd,cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT)
    lines=log.read_text(errors='replace').splitlines()
    prefix.with_suffix('.timers').write_text(''.join(x+'\n' for x in lines if x.startswith(
        ('rattle-time-v1 ','antt-time-v1 ','proof-family-v1 ','engine-'))))
    if ret.returncode!=(41 if mode=='replay' else 0):
        print('\n'.join(lines[-20:]))
        raise RuntimeError(f'{prefix} exit {ret.returncode}')
    if mode!='replay' and label=='theorem':
        if arm in ('L','N'):
            side='old' if arm=='L' else 'new'
            need('engine-path cut '+side in lines,'missing prefix selector')
            need(all(x.endswith(' '+side) for x in lines if x.startswith('engine-path ')),'wrong selector')
        if arm in ('D','E'):
            need('engine-pages '+arm in lines,'wrong page selector')
    if mode=='replay':
        seen=[x for x in lines if re.fullmatch('engine-checked [1-9][0-9]*',x)]
        need(len(seen)==1,'replay did not finish exactly once')
        check(out.parent/'answers.json',seen)
        print(arm,seen[0],flush=True)
    else:
        need(not any('this is no verdict' in x for x in lines),'missing verdict')
        results={name:digest(fresh/name) for name in outputs if (fresh/name).is_file()}
        files={}
        if label=='logic':
            name='checked_logic.logic'
            need(any((fresh/name).rglob('*.oantt')), 'empty logic')
            for mark in ('begun','libraries'):
                results[mark]=digest(fresh/name/mark)
                files[mark]=fresh/name/mark
                need(same(files[mark],outputs[name]/mark), 'changed logic marker')
        else:
            need(outputs and len(results)==len(outputs), 'missing primary output')
            for name,original in outputs.items():
                files[name]=fresh/name
                need(same(files[name],original),f'{prefix} differs from Bazel for {name}')
        check(prefix.with_suffix('.files'),results)
        if mode!='learn':
            for name,path in files.items():compare(work,out,arm,name,path)
        if mode=='learn':
            need(any((work/'profiles'/arm).glob(label+'-*.profraw')), 'training counters missing')
        print(arm,mode,label,timer.read_text().strip(),flush=True)
    shutil.rmtree(fresh)


def collect(work,out,arm,turn):
    train=turn=='learn'
    actions=commands(work/'actions.json',TRAIN if train else MEASURE)
    canonical=json.loads(json.dumps(actions))
    for _,env in canonical.values():
        need(env.pop('ENGINE_SIDE',None)==(arm if arm in ('L','N','D','E') else None),'wrong action path')
    check(work/('training.json' if train else 'measuring.json'),canonical)
    binary=work/arm/'rattle'
    need(digest(binary)==digest(Path('rattle/build/rattle')), 'other compiler')
    here=out/turn if not train else out/arm
    here.mkdir()
    if not train:
        check(here/'startup.json',startup(binary,work))
    for label in (TRAIN if train else MEASURE):
        for i in range(1 if train or label not in ('small','verdict') else 3):
            run(work,here,arm,label,actions[label],'learn' if train else f'run{i}')
    if not train:
        if turn==os.environ['ENGINE_ORDER'][0]+'1':
            run(work,here,arm,'theorem',actions['theorem'],'record')
        check(out/'tape.json',{'sha256':digest(work/'frames'),'bytes':(work/'frames').stat().st_size})
        run(work,here,arm,'theorem',actions['theorem'],'replay')


def metrics(path):
    row=dict(zip(FIELDS,map(float,path.read_text().strip().split(',')),strict=True))
    need(row['exit']==0,'time caught a failure')
    row['cpu']=row['user']+row['system']
    return row


def project(report,comparison,tiny):
    weight=dict(MINUTES)
    weight['theorem']-=tiny
    weight['small']=tiny
    return {k:n*report[k][comparison]['cpu']['fraction_saved'] for k,n in weight.items()}


def summary(out):
    order=os.environ['ENGINE_ORDER']
    turns=[a+'1' for a in order]+[a+'2' for a in order[::-1]]
    pairs={'AB':'fresh','AC':'stale','BC':'age_effect','AD':'combined','BD':'v3_effect',
           'DE':'pages_effect','AE':'all','LN':'levels'}
    selected={(order.index(a),order.index(b)):name for (a,b),name in pairs.items() if a in order and b in order}
    report={}
    for label in [*MEASURE,'startup']:
        rows=[]
        for turn in turns:
            fold=out/turn
            if label=='startup':
                row=json.loads((fold/'startup.json').read_text())
                row['cpu']=row['user']+row['system']
            else:
                n=3 if label in ('small','verdict') else 1
                samples=[metrics(fold/f'run{i}-{label}.time')for i in range(n)]
                row={k:sum(s[k] for s in samples)/n for k in samples[0]}
            rows.append(row)
        data={'observed':rows}
        for (i,j),name in selected.items():
            block={}
            for k in rows[0]:
                a=rows[i][k]+rows[-i-1][k]
                b=rows[j][k]+rows[-j-1][k]
                block[k]={'base':a/2,'variant':b/2,'fraction_saved':1-b/a if a else None}
            data[name]=block
        report[label]=data
    (out/'summary.json').write_text(json.dumps(report,indent=1))
    for label,entry in report.items():
        print(label, *(entry[arm]['cpu'] for arm in selected.values()))
    estimates={}
    for comparison in selected.values():
        estimates[comparison]={}
        for small in (0,78.4):
            minutes=project(report,comparison,small)
            print('Estimated CPU min saved, January mix, small theorem min',small,comparison,sum(minutes.values()),minutes)
            estimates[comparison][small]=minutes
    (out/'estimated-minutes.json').write_text(json.dumps(estimates,indent=1))


if __name__=='__main__':
    if sys.argv[1]=='control':
        control(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    elif sys.argv[1]=='summary':
        summary(Path(sys.argv[2]))
    elif sys.argv[1]=='require-equal':
        require_equal(Path(sys.argv[2]))
    else:
        collect(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4])
