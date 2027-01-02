#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Reads the modules that antt has checked, as antt-bytes/src/items.rs writes them: each item with the names that it mentions and a form to compare."""
import re
EXTERNAL_SORT,EXTERNAL_CON,LOCAL_DEF,LOCAL_SORT,LOCAL_CON,LOCAL_RECORD=1,2,4,5,6,7
# Terms that name an item, and the name is their first field
REFERENCES=(1,11,12,13,14,15,49)
TERM_LISTS=(34,38,41,42,44,45,46,47,50)
class Module:
    """The items of one checked module"""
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
            elif k in REFERENCES:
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
                said={x[0] for t,x in nodes[:statement] if t in REFERENCES};every=(name,);form=(k,pars,nodes,ty,body,rests);uses|=set(rests)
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
def statement(i):
    nodes=i[4][2];ty=i[4][3];return i[4][1],nodes[:ty+1]
