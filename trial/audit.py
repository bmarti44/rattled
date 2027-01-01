# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Cross-check the number of exchanges and count code pages occupied by frequently called functions."""
from collections import Counter
from pathlib import Path
import json
import os
import re
import subprocess
import sys

def tally(path):
    total=Counter()
    with path.open('rb') as f:
        def take(n):
            data=f.read(n)
            if len(data)!=n: raise ValueError('truncated input')
            return data
        def number():return int.from_bytes(take(8),'little')
        while tag:=f.read(1):
            k=number()
            arg=number()
            if tag==b'K':
                total['sessions']+=1
            elif tag==b'D':
                total['doors']+=1
            elif tag==b'X':
                src,reply=number(),number()
                stood=take(1)
                if stood not in (b'\0',b'\1'):
                    raise ValueError('bad status')
                take(src)
                data=take(reply)
                total['questions']+=1
                total['input_bytes']+=src
                total['answer_bytes']+=reply
                total['status_'+str(data[0] if data else 'empty')]+=1
            else:raise ValueError(f'bad event {tag!r}, {k} {arg}')
    if not min(total[k] for k in ('sessions','doors','questions','input_bytes','answer_bytes')):
        raise ValueError('no complete exercise')
    return total

def records(lines):
    # The pair is LLVM's instrumented name and control flow hash. This
    # describes the training corpus. The optimizer can still ignore a record.
    records={}
    name=signature=None
    for line in lines:
        m=re.fullmatch(r'  (\S+):\n?',line)
        if m:
            name,signature=m.group(1),None
        elif name and (m:=re.fullmatch(r'    Hash: (\S+)\n?',line)):
            signature=m.group(1)
        elif name and ('Function count:' in line or 'Block counts:' in line):
            key=name,signature
            records[key]=max([records.get(key,0),*(int(s) for s in re.findall(r'\d+',line))])
    return {k:v for k,v in records.items() if v}

def drift(fresh,old):
    shared=fresh.keys() & old.keys()
    return dict(fresh_live=len(fresh),old_live=len(old),common=len(shared),
                current_mass=sum(fresh.values()),retained_mass=sum(fresh[k] for k in shared))

def layout(symbols,stats):
    # IR counters need not have an entry count. Rank by the largest observed
    # block count. This favours tight loops. The spread is a proxy, not faults.
    calls={}
    for (raw,_),count in stats.items():
        name=raw.rsplit(';',1)[-1]
        calls[name]=max(count,calls.get(name,0))
    entries=[]
    text=set()
    for line in symbols:
        parts=line.strip().split(maxsplit=3)
        if len(parts)!=4 or parts[2] not in ('T','t'):continue
        at,size=int(parts[0],16),int(parts[1],16)
        pages=set(range(at//4096, (at+size+4095)//4096))
        text.update(pages)
        if calls.get(parts[-1]):
            entries.append((calls[parts[-1]],at,pages))
    result=dict(text_pages=len(text),matched=len(entries),profile_names=len(calls))
    for limit in (100,500,2000):
        hits=set()
        for _,_,pages in sorted(entries,key=lambda row:(-row[0],row[1]))[:limit]:hits.update(pages)
        result[f'pages_top_{limit}']=len(hits)
    return result

if __name__=='__main__':
    work,out=map(Path,sys.argv[1:])
    record=tally(work/'frames')
    if json.loads((out/'answers.json').read_text())!=[f"engine-checked {record['questions']}"]:
        raise ValueError('incomplete replay')
    (out/'questions.json').write_text(json.dumps(record,indent=1))
    print(dict(record))
    if os.environ['PART']=='levels':sys.exit(0)
    with (work/'fresh.functions').open() as src:fresh=records(src)
    old={}
    if os.environ['PART']=='profiles':
        with (work/'old.functions').open() as src:old=records(src)
        if not old:raise ValueError('empty old profile')
    if not fresh or any(sig is None for _,sig in [*fresh,*old]):
        raise ValueError('no live profile records with hashes')
    if old:(out/'drift.json').write_text(json.dumps(drift(fresh,old),indent=1))
    for arm in os.environ['ENGINE_ORDER'].replace('E',''):
        sym=subprocess.check_output(['nm','-S','-n','--defined-only',work/arm/'image'],text=True)
        count=layout(sym.splitlines(),fresh)
        print(arm,count)
        (out/(arm+'.layout')).write_text(json.dumps(count))
        if not count['matched']:
            raise ValueError('no symbol intersected a live profile counter')
