#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Do the goals and contracts reach a definition that a change touches, over any number of steps?

reaches.py --before LOGIC[:LOGIC..] --after LOGIC[:LOGIC..] [--also NAME]... ROOTS...

LOGIC is a folder of checked modules; the first that has a module counts. ROOTS are folders with what the compiler had checked for its crates (goals,
contracts, types and so on). `changed` is every definition, data type and record whose statement or body isn't the same in both logics, and each that
only one of them has. The walk starts at all that stands in a goal or contract module, and goes from each name to all names in its statement AND its
body, so it finds too much rather than too little: proofs count as well. A data type goes with its constructors. For each changed name it says
`not reached`, or the way from a goal. A name that no module given here has counts as reached and is listed. Only names of antt itself (`Prim.`) are
taken as known without a module, since antt builds them in and they can't name a library."""
import argparse,collections,re,sys
from pathlib import Path
EXTERNAL_SORT,EXTERNAL_CON,LOCAL_DEF,LOCAL_SORT,LOCAL_CON,LOCAL_RECORD=1,2,4,5,6,7
TERM_LISTS=(34,38,41,42,44,45,46,47,50)
class Module:
    """The items of one checked module (antt-bytes/src/items.rs), each with the names that it mentions and a form to compare"""
    def __init__(self,data):
        head,mark,rest=data.partition(b'\n--@ body ')
        if not mark:raise ValueError('no body')
        size,_,self.d=rest.partition(b'\n')
        if int(size)!=len(self.d) or self.d[:4]!=b'ATB2':raise ValueError('body')
        # After the items come their directory, the hashes that the module shows and what it read. The head gives the sizes of the last two.
        line=lambda k:re.search(rb'^--@ '+k+rb' ([^\n]*)$',head,re.M)[1].split()
        self.end=len(self.d)-int(line(b'shows')[0])-int(line(b'reads')[2]);self.p=4;u=self.uint
        self.names=[self.blob().decode() for _ in range(u())]
        self.levels=[(u(),tuple((u(),u()) for _ in range(u()))) for _ in range(u())]
        self.refs=[]
        for _ in range(u()):
            k=u();a=u()
            if k>LOCAL_RECORD:raise ValueError('kind of a reference')
            self.refs.append((k,a,u() if k in(EXTERNAL_CON,LOCAL_SORT,LOCAL_CON) else None))
        self.count=u();self.items_at=self.p
    def uint(self):
        n=s=0
        while True:
            c=self.d[self.p];self.p+=1;n|=(c&127)<<s;s+=7
            if c<128:return n
    def blob(self):
        n=self.uint();x=self.d[self.p:self.p+n];self.p+=n
        if len(x)!=n:raise ValueError('a string longer than the body')
        return x
    def outside(self):
        """Every name of another module that stands in this one"""
        return {self.names[a] for k,a,_ in self.refs if k<LOCAL_DEF}
    def reference(self,i):
        k,a,b=self.refs[i]
        if k<LOCAL_DEF:return self.names[a],(self.names[b] if k==EXTERNAL_CON else None)
        name=self.own[a];return name,((k,b) if b is not None else None)
    def nodes(self):
        u,ns,d=self.uint,self.names,self.d;out=[];uses=set()
        for i in range(u()):
            k=d[self.p]&127;self.p+=1;c=lambda n=1:tuple(i-u() for _ in range(n))
            if k==0:x=(u(),)
            elif k in(3,7,20,21,22,30,32):x=c(2)
            elif k in(1,11,12,13,14,15,49):
                name,part=self.reference(u());uses.add(name);x=(name,part)
                if k!=12 and k!=49:x+=(tuple(self.levels[u()] for _ in range(u())),)
                if k==12:x+=c(u())
            elif k==2:x=(ns[u()],)+c(3)
            elif k==4:x=(self.levels[u()],)
            elif k==5:x=(ns[u()],)+c(2)
            elif k in(6,27,28,29,31,33):x=(ns[u()],)+c()
            elif k==10:x=c()+(ns[u()],)
            elif k in(8,9):x=tuple((ns[u()],i-u()) for _ in range(u()))
            elif k==48:x=(ns[u()],self.blob())
            elif k in(16,17,18,19,23,24,26):x=()
            elif k in(25,36,37):x=c()
            elif k==35:x=c(3)
            elif k in(39,40,43):x=c(4)
            elif k in TERM_LISTS:x=c(u())
            else:raise ValueError(f'term {k}')
            out.append((k,x))
        return out,uses
    def pairs(self):u=self.uint;return tuple((self.names[u()],u()) for _ in range(u()))
    def data_type(self):
        u=self.uint;n=self.names
        sig=[tuple(n[u()] for _ in range(u())),self.levels[u()],self.pairs()];sorts=[(n[u()],self.pairs()) for _ in range(u())];cons=[]
        for _ in range(u()):
            name=n[u()];fields=[]
            for _ in range(u()):
                t=self.d[self.p];self.p+=1
                if t==0:fields.append((n[u()],u()))
                elif t==1:fields.append((n[u()],self.pairs(),u(),tuple(u() for _ in range(u()))))
                else:raise ValueError(f'field {t}')
            cons.append((name,tuple(fields),u(),tuple(u() for _ in range(u())),tuple(n[u()] for _ in range(u())),tuple((u(),u()) for _ in range(u()))))
        return sig+[tuple(sorts),tuple(cons)]
    def items(self):
        """name -> (kind, all its names, names in its statement, names in statement and body, form)"""
        u=self.uint;self.own=[];self.p=self.items_at;out={}
        for _ in range(self.count):
            k=u()
            if k in(0,3,4,5,6):
                name=self.names[u()];pars=tuple(self.names[u()] for _ in range(u()));statement=u()
                self.own.append(name);nodes,uses=self.nodes();ty=u();body=u() if k in(0,5) else None
                rests=tuple(self.reference(u())[0] for _ in range(u())) if k==6 else ()
                if statement>len(nodes):raise ValueError('statement')
                said={x[0] for t,x in nodes[:statement] if t in(1,11,12,13,14,15,49)};every=(name,);form=(k,pars,nodes,ty,body,rests);uses|=set(rests)
                # A sealed definition has its body in one of its own beside it. Without that, the walk can't see it, and the name isn't found.
                if k in(3,4,6):uses.add(name+'.@unfolding')
            elif k==1:
                self.own.append(None);at=self.p;nodes,_=self.nodes();sig=self.data_type();name=sig[3][0][0];self.own[-1]=name
                end=self.p;self.p=at;nodes,uses=self.nodes();self.p=end
                every=tuple(s[0] for s in sig[3])+tuple(c[0] for c in sig[4]);form=(k,nodes,sig);said=uses
            elif k==2:
                self.own.append(None);at=self.p;nodes,_=self.nodes();name=self.names[u()];self.own[-1]=name
                sig=(tuple(self.names[u()] for _ in range(u())),self.levels[u()],self.pairs(),self.pairs());end=self.p;self.p=at;nodes,uses=self.nodes();self.p=end
                every=(name,);form=(k,nodes,sig);said=uses
            else:raise ValueError(f'item {k}')
            if name in out:raise ValueError('a name twice')
            out[name]=(k,every,said,uses,form)
        if self.p!=self.end and self.d[self.p:self.p+4]!=b'ADR2' or self.p>self.end:raise ValueError('rest after the items')
        return out
def modules(folders):
    out={}
    for f in folders:
        for p in sorted(Path(f).glob('*.oantt')):
            if not p.name.endswith('.decls.oantt'):out.setdefault(p.name[:-6],p)
    return out
class World:
    """The modules given. Without `forms` it keeps only the names, since the terms of a whole crate take gigabytes."""
    def __init__(self,files,forms=True):self.files=files;self.forms=forms;self.read={};self.own={};self.parsed={};self.owner={}
    def outside(self,m):
        if m not in self.read:
            it=Module(self.files[m].read_bytes());self.read[m]=it.outside();self.own[m]=frozenset(map(hash,set(it.names)-self.read[m]))
        return self.read[m]
    def has(self,m,name):
        """Whether the module itself has this name. A library's top module has a name that all its others begin with, so the place alone says too little."""
        self.outside(m);return hash(name) in self.own[m]
    def module_of(self,name):
        q=name
        while '.' in q:
            q=q.rpartition('.')[0]
            if q in self.files:return q
        return None
    def items(self,m):
        if m not in self.parsed:
            its=Module(self.files[m].read_bytes()).items();self.parsed[m]=its if self.forms else {n:(i[0],i[1],None,frozenset(i[3]),None) for n,i in its.items()};self.owner[m]={e:n for n,i in its.items() for e in i[1]}
        return self.parsed[m]
    def find(self,name):
        """(module, item) that has this name, or None"""
        m=self.module_of(name)
        if m is None:return None
        self.items(m);i=self.owner[m].get(name);return None if i is None else (m,i)
def changed(before,after):
    out={}
    for m in sorted(before.files.keys()|after.files.keys()):
        if m not in before.files or m not in after.files:
            w=before if m in before.files else after;out.update({n:('only before' if w is before else 'new') for n in w.items(m)});continue
        if before.files[m]==after.files[m] or before.files[m].read_bytes()==after.files[m].read_bytes():continue
        a,b=before.items(m),after.items(m)
        for n in a.keys()|b.keys():
            if n not in a:out[n]='new'
            elif n not in b:out[n]='only before'
            elif a[n][4]!=b[n][4]:
                x,y=a[n],b[n];same=x[0] not in(1,2) and y[0] not in(1,2) and statement(x)==statement(y);out[n]='another body' if same else 'another statement' if x[0] not in(1,2) else 'another type'
    return out
def statement(i):
    nodes=i[4][2];ty=i[4][3];return i[4][1],nodes[:ty+1]
ROOT=re.compile(r"-crate-goals|-contracts(-|$|\.)|-crate-contracts")
def walk(world,roots,wanted):
    """name -> the name it was reached from. Modules from which no wanted module can be reached are left out: nothing in them leads there. In a module of
    goals or contracts everything counts, so its table of other modules' names is enough: its own items needn't be read one by one."""
    targets={world.module_of(n) for n in wanted if world.module_of(n)};behind=collections.defaultdict(set);seen=set(roots);todo=list(roots);unknown={}
    while todo:
        m=todo.pop()
        for x in world.outside(m):
            if x.startswith('Prim.'):continue
            o=world.module_of(x)
            if o is None or not world.has(o,x):unknown.setdefault(x,m)
            else:
                behind[o].add(m)
                if o not in seen:seen.add(o);todo.append(o)
    cone=set();todo=[t for t in targets if t in seen]
    while todo:
        m=todo.pop()
        if m not in cone:cone.add(m);todo+=behind[m]
    came={};first=set(roots)&cone;todo=collections.deque((r,None) for r in sorted(first))
    while todo:
        m,n=todo.popleft();by=n
        if n is None:by=f'[{m}]';came[by]=(None,m)
        for x in sorted(world.outside(m) if n is None else world.items(m)[n][3]):
            if x.startswith('Prim.') or (o:=world.module_of(x)) is not None and o not in cone or o in first:continue
            f=world.find(x)
            if f is None:unknown.setdefault(x,by)
            elif f[1] not in came:came[f[1]]=(by,f[0]);todo.append(f)
    return came,unknown,len(seen),cone
def way(came,n):
    out=[]
    while n is not None:out.append(n);n=came[n][0]
    return out[::-1]
def main(args):
    a=argparse.ArgumentParser();a.add_argument('--before',required=True);a.add_argument('--after',required=True);a.add_argument('--also',action='append',default=[]);a.add_argument('roots',nargs='+');a=a.parse_args(args)
    logic=[modules(x.split(':')) for x in(a.before,a.after)];crates=modules(a.roots)
    if not all(logic) or not crates:raise SystemExit('nothing to read')
    both=logic[0].keys()&crates.keys()
    if both:raise SystemExit(f'both a crate and the logic have {sorted(both)[:5]}')
    diff=changed(*map(World,logic));roots=[m for m in crates if ROOT.search(m)]
    if not diff or not roots:raise SystemExit('no change, or no goal or contract')
    kinds=collections.Counter('goals' if '-crate-goals' in r else 'contracts' for r in roots);print(f"{len(diff)} changed names; {kinds['goals']} modules of goals and {kinds['contracts']} of contracts")
    wanted=sorted(diff)+a.also;bad=0
    for side,files in(('before',logic[0]),('after',logic[1])):
        w=World({**crates,**files},False);came,unknown,seen,cone=walk(w,roots,wanted);print(f'== logic {side}: {seen} modules reached, {len(cone)} of them lead to a changed module and were read name by name, {len(came)} names reached')
        for n in wanted:
            f=w.find(n)
            if f is None:print('  ',n,diff.get(n,'asked for'),'| not in this logic');continue
            hit=f[1] in came
            if hit and n in diff:bad+=1
            print('  ',n,diff.get(n,'asked for'),'|','REACHED: '+' > '.join(way(came,f[1])) if hit else 'not reached')
        if unknown:bad+=1;print('  ',len(unknown),'names that no module has, counted as reached, from',dict(collections.Counter(x.rpartition('.')[0] for x in unknown).most_common(20)),*[f'{x} (in {y})' for x,y in sorted(unknown.items())[:20]],sep='\n      ')
    print('no goal and no contract reaches a changed definition' if not bad else 'REACHED, see above');return bool(bad)
if __name__=='__main__':sys.stdout.reconfigure(line_buffering=True);sys.exit(main(sys.argv[1:]))
