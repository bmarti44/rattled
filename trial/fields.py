# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Takes AnTT's checked modules and packs of records apart."""
import collections,re
KINDS={0:'scope',1:'interface',2:'body',5:'con-shared',6:'name-taken',7:'module-named',8:'standing',9:'brought',10:'named',
       11:'header-brings',12:'rests-on',13:'instances',14:'begins-a-path',15:'entails'}
def need(x,what):
    if not x:raise ValueError(what)
def uint(b,i):
    n=s=0
    while True:
        c=b[i];i+=1;n|=(c&127)<<s
        if c<128:return n,i
        s+=7
def reads(b):
    """(kind, name, owner) -> hashes. More than one hash only where a name was asked of more than one table."""
    need(b[:4]==b'ARD2','reads')
    n,i=uint(b,4);names=[]
    for _ in range(n):
        k,i=uint(b,i);names.append(b[i:i+k].decode());i+=k
    n,i=uint(b,i);out=collections.defaultdict(list)
    for _ in range(n):
        kind=b[i];at,i=uint(b,i+1);h=b[i:i+32];o,i=uint(b,i+32)
        out[KINDS[kind],names[at],names[o-1] if o else None].append(h)
    need(i==len(b),'rest after the reads')
    return dict(out)
def module(data):
    """head lines by key, rows, items, shown, reads"""
    head,rest=data.split(b'\n--@ interface ',1);rows,rest=rest.split(b'\n',1)
    m=re.match(rb'--@ digest ([^\n]*)\n--@ body (\d+)\n',rest);need(m,'end of the head')
    body=rest[m.end():];need(len(body)==int(m[2]),'body size')
    lines=collections.defaultdict(list)
    for l in head.split(b'\n'):
        need(l.startswith(b'--@ '),'head line');k,_,v=l[4:].partition(b' ');lines[k.decode()].append(v.decode())
    shows=int(lines['shows'][0]);r=lines['reads'][0].split();need(r[0]=='complete','incomplete reads')
    end=len(body)-int(r[2]);need(0<=end-shows<=end,'sizes')
    return lines,rows,body[:end-shows],body[end-shows:end],body[end:]
