# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Control only. Rebuild all outputs from scratch at a common stamp.

Never change a timed program or an output. One scratch copy of each candidate
differs solely in the GNU build ID and, when cfgs differ, the source stamp. Its
Bazel base starts empty, is destroyed after comparison and supplies no other run.
"""
import hashlib
import json
import re
from pathlib import Path
import struct
import sys


def need(ok, message):
    if not ok:
        raise ValueError(message)


def note(data):
    need(data[:6]==b'\x7fELF\x02\x01','expected little-endian ELF64')
    table,=struct.unpack_from('<Q',data,32)
    size,count=struct.unpack_from('<HH',data,54)
    need(56<=size<=256 and table+count*size<=len(data),'bad program headers')
    found=set()
    for i in range(count):
        kind,_,at,_,_,length,_,align=struct.unpack_from('<IIQQQQQQ',data,table+size*i)
        if kind!=4:continue
        end=at+length
        need(end<=len(data) and length<=65536,'bad note segment')
        for k in ([4,8] if align==8 else [4]):
            pos=at
            while pos+12<=end:
                n,m,tag=struct.unpack_from('<III',data,pos)
                start=pos+12+((n+k-1)//k)*k
                if tag==3 and n==4 and data[pos+12:pos+16]==b'GNU\0' and start+m<=end:
                    need(m in (8,20),'unexpected build ID length')
                    found.add((start,m))
                pos=start+((m+k-1)//k)*k
    need(len(found)==1,f'expected exactly one build ID, got {found}')
    return found.pop()


def source_control(a,b,old,new):
    x,y=[(d/'source').read_bytes().strip() for d in (a,b)]
    need(all(re.fullmatch(b'[a-f0-9]{64}',s) for s in [x,y]),'bad source stamp')
    need(old.count(x)==new.count(y)==1,'expected unique build-script source stamps')
    if x==y:return new,[]
    return new.replace(y,x),[new.index(y)]


def controlled(reference, candidate, result, real=True):
    old=reference.read_bytes()
    new=candidate.read_bytes()
    a,n=note(old)
    b,m=note(new)
    need(n==m and old[a:a+n]!=new[b:b+m],'missing change of build ID')
    original=new[b:b+m]
    offsets=[]
    if real:
        new,offsets=source_control(reference.parent,candidate.parent,old,new)
        need(new[b:b+m]==original,'stamp overlaps note')
    with result.open('xb') as f:
        f.write(new[:b])
        f.write(old[a:a+n])
        f.write(new[b+m:])
    got=result.read_bytes()
    need(got!=old and got[:b]==new[:b] and got[b+n:]==new[b+n:] and got[b:b+n]==old[a:a+n],
         'control differs outside the stamps or programs differ only in stamps')
    result.chmod(0o700)
    return dict(offset=b,length=n,real=original.hex(),control=old[a:a+n].hex(),source_offsets=offsets,
                sha256=hashlib.sha256(got).hexdigest())


def manifest(root):
    values={}
    for stem in ['bazel/checked_logic.logic','library/core/core.contracts','library/core/core.theorem',
                 'tests/programs/reports/reports.theorem','tests/programs/reports/reports.verdict']:
        target=root/stem
        need(target.exists(),f'no {target}')
        for item in sorted(target.parent.glob(target.name+'*')):
            for f in sorted(item.rglob('*')) if item.is_dir() else [item]:
                if not f.is_file():continue
                with f.open('rb') as src:
                    values[str(f.relative_to(root))]=[f.stat().st_size,hashlib.file_digest(src,'sha256').hexdigest()]
    for name in ['library/core/core.theorem','tests/programs/reports/reports.theorem']:
        need(name in values and values[name][0],f'empty {name}')
    return values


def match(found,reference):
    different=[k for k in sorted(found.keys()|reference.keys()) if found.get(k)!=reference.get(k)]
    need(not different,f'{len(different)} mismatches e.g. {different[:8]}')


if __name__=='__main__':
    mode,*args=sys.argv[1:]
    if mode=='copy':
        print(json.dumps(controlled(*map(Path,args))))
    elif mode=='check':
        tree,out,name,base=args
        files=manifest(Path(tree))
        dest=Path(out)/(name+'.manifest')
        dest.write_text(json.dumps(files,sort_keys=True))
        if name!=base:match(files,json.loads((Path(out)/(base+'.manifest')).read_bytes()))
        print(name,len(files),sum(n for n,_ in files.values()),'bytes')
    else:
        raise ValueError(mode)
