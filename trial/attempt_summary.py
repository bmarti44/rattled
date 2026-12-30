#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Show completed tactic calls and row alternatives separately, by action."""
import collections
from pathlib import Path
import sys

def report(log):
    totals=collections.defaultdict(lambda: [0]*6)
    current=None
    slow=[]
    focus=[]
    def check():
        if current:
            assert tuple(counts[k] for k in ("sum","slow","focus"))==current,(counts,current,owner)
    owner=""
    counts=collections.Counter()
    actions=0
    missing=0
    for line in Path(log).read_text(errors='replace').splitlines():
        if line.startswith("INFO: From "):
            owner=line[11:].rstrip(":")
        if not line.startswith("attempt-v1 "):
            continue
        _prefix,pid,what,*w=line.split()
        if what=="count":
            check()
            n,lost,ns,nf=map(int,w)
            current=(n,ns,nf)
            group=pid
            actions+=1
            missing+=lost
            counts.clear()
            continue
        assert current and pid==group
        counts[what]+=1
        if what=="sum":
            kind,name,i,size,result,*cost=w
            assert kind in {"call","row"} and len(cost)==6
            vals=totals[kind,name,int(i),int(size),result]
            for k,v in enumerate(map(int,cost)):
                vals[k]=max(vals[k],v) if k==4 else vals[k]+v
        elif what in {"slow","focus"}:
            assert len(w)==13,w
            (slow if what=="slow" else focus).append((int(w[8]),owner," ".join(w)))
        else:raise ValueError(what)
    check()
    assert actions and totals and missing==0,(actions,len(totals),missing)
    print("CHECKS",actions,"unique buckets",len(totals),"unrecorded calls",missing)
    print("Inclusive wall times in seconds. Rows can include calls and each kind can nest.")
    for choice in ["call","row"]:
        rows=[(key,val) for key,val in totals.items() if key[0]==choice]
        assert rows
        print(choice, "n",sum(v[0] for _,v in rows),
          "read %.3f suspended %.3f active %.3f"%(tuple(sum(v[k] for _,v in rows)/1e6 for k in [1,2,3])),
          "resume count",sum(v[5] for _,v in rows))
        print("active_s  high_s   read_s   suspended_s   count  outcome  tactic  index/length")
        for (_,name,i,size,result),(count,r,w,t,peak,_) in sorted(rows,key=lambda kv:-kv[1][3])[:35]:
            which=f"{i}/{size}" if size else ("in row" if i else "other")
            print(f"{t/1e6:8.3f} {peak/1e6:7.3f} {r/1e6:8.3f} {w/1e6:11.3f} {count:7} {result:8} {name:12} {which}")
    print("Slowest recorded events then named examples. Microseconds. Each line ends with the enclosing action.")
    print("kind name row index length outcome read wait active steps start end group")
    for name,rows in [("SLOW",sorted(slow,reverse=True)[:28]),("FOCUS",focus)]:
        for _,owner,line in rows:
            print(name,line,owner)
if __name__=="__main__":
    report(sys.argv[1])
