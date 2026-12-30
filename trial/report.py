#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read the thread-local traces from this trial. No elapsed figures are added."""
from collections import Counter
from pathlib import Path
import re
import sys

TARGETS={
    "//compiler:backend_logic": [
        "Proceeds-dispatch",
        "Proceeds-vdsoBody",
        "Proceeds-doSyscall"
    ],
    "//compiler/backend/codegen/optimizing/passes/simplify:simplify": [
        "ssa-note_writer-with_block-writers-requires",
        "values-known-product-overflow_mul-result",
        "ssa-rename-impl-Renamer-fresh_name-set_name-requires",
        "ssa-rename-impl-Renamer-rename_move-set_name-requires",
        "steps-tidying-sweep_last-returns",
        "walk-arith-shifted_held-plain-else-eq-requires",
        "walk-arith-on_registers-bounded-requires",
        "walk-deciding-matches-chained-plain-requires",
        "walk-deciding-matches-of_tests-returns",
        "walk-divide-signed_by_constant-bin-requires",
        "walk-divide-signed_by_constant-bin-whole-requires",
        "walk-lanes-widths-products-of_extended-step_both-requires",
        "walk-memory-address-fold_once-regroup_base-next-requires",
        "walk-rewrite_move-bind_moved-requires"
    ],
    "//compiler/resolve:resolve": [
        "inferred-marker-impl-Walk-a-require_field-loop-required-preserved",
        "scope-returned-mentions-loop-walk-preserved",
        "scope-generics-impl-Scope-a-assume_in_order-assume_in_rounds-else-assume_in_rounds-requires-clause-pending",
        "scope-reduce-impl-Scope-check_within-loop-walk-preserved",
        "scope-generics-impl-Scope-a-assume_outlives-loop-index-preserved",
        "scope-returned-impl-Scope-a-push_trait_bound-returns-clause-all",
        "inferred-push_in_order-loop-stack-preserved",
        "headers-type_definition-other_bounds-loop-subject-preserved",
        "scope-search-assumed-impl-Scope-a-push_supertraits-loop-about-preserved",
        "scope-capture-bindings_of-loop-walk-preserved",
        "scope-implicit-impl-Scope-push_types_at-loop-index-preserved",
        "resolver-waiting-impl-Waiting-take_woken-loop-self-preserved",
        "scope-returned-impl-Scope-a-add_parts_of-loop-index-preserved"
    ]
}

def need(ok,context):
    if not ok: raise ValueError(str(context))

def num(s):
    need(s.isascii() and s.isdecimal(),s)
    return int(s)

def trace(lines):
    records={}
    serial=None
    for line in lines:
        if not line.startswith("attempt-v2"): continue
        tag,pid,ident,time,*fields=line.split()
        key=(num(pid),num(ident))
        need(tag=="attempt-v2",line)
        if time=="group":
            name,n,lost,total=fields
            need(serial is None and key not in records,line)
            serial=key
            need(num(lost)==0,("omitted group events",name,lost))
            expected=num(n)
            size=num(total)
            start=0
            events=[]
            pending={}
            finished=[]
            seen=set()
        elif time=="end":
            need(serial==key and not fields,line)
            need(not pending and len(events)==expected,(line,len(pending),expected,len(events)))
            records[key]=(name,size,events,finished)
            serial=None
        else:
            need(serial==key,line)
            t=num(time)
            need(start<=t<=size,line)
            start=t
            kind,i,*info=fields
            index=num(i)
            events.append((t,kind,index,*info))
            if kind=="begin":
                what,row,slot,length,a,b,label,flags=info
                need(index>0 and index not in seen and what in ("alternative","query","run","replay","initial","second","advice","waiting"),line)
                seen.add(index)
                need(num(a)<=num(b) and num(slot)<=num(length),line)
                need((what=="alternative")==bool(num(slot)),line)
                pending[index]=(t,what,num(row),num(slot),num(length),num(a),num(b),label,num(flags))
            elif kind=="end":
                outcome,steps=info
                need(index in pending,line)
                first=pending.pop(index)
                finished.append((first[0],t-first[0],index,*first[1:],outcome,num(steps)))
            elif kind=="phase":
                need(index in pending and len(info)==1,line)
            else:
                need(kind=="event" and len(info)==3 and num(info[0])<=num(info[1]),line)
    need(serial is None,("truncated group",serial))
    return records

def coverage(log, targets):
    got={}
    parts=re.split(r"(?m)^INFO: From ",log)
    need("attempt-v2" not in parts[0],"events outside any action")
    for part in parts[1:]:
        lines=part.splitlines()
        entries=trace(lines)
        for target,names in targets.items():
            logic=target=="//compiler:backend_logic"
            kind="logic" if logic else "theorem"
            if lines[0]!="Checking the "+kind+" of "+target+":": continue
            need(target not in got,("duplicate target",target))
            check=re.findall(r"(?m)^antt-time-v1 (\d+) check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$",part)
            need(len(check)==1,(target,check))
            pid,n,wall,decls,reuse,elab,kernel=map(int,check[0])
            need(n and decls and not reuse and wall>0,(target,check))
            if not logic:
                prove=re.findall(r"(?m)^rattle-time-v1 (\S+) theorem\.prove (\d+)$",part)
                need(len(prove)==1 and prove[0][0]==target.split(":")[1] and wall<=num(prove[0][1]),target)
            need(all(p==pid for p,_ in entries),("wrong process",target))
            got[target]=entries
            for name in names:
                matched=[v for v in entries.values() if v[0]==name]
                spans=[s for v in matched for s in v[3]]
                need(matched and any(s[3]=="query" for s in spans) and any(s[3]=="initial" for s in spans),
                     (target,name,"no observed tactic execution"))
                if not logic:
                    need(any(s[3]=="alternative" and s[11]=="served" for s in spans),
                         (target,name,"no served alternative"))
                print(target,name,"groups",len(matched),"spans",len(spans))
    need(set(got)==set(targets),("missing",set(targets)-set(got)))
    return got

def choices(entries,sites):
    wanted=Counter()
    for line in sites.read_text().splitlines():
        name,a,b=line.split()
        wanted[name,num(a),num(b)]+=1
    need(len(wanted)==sum(wanted.values())==685,"bad five-way inventory")
    seen=Counter()
    won=Counter()
    for name,_,_,spans in entries.values():
        rows={}
        for span in sorted(spans):
            if span[3]=="alternative" and span[6]==5:
                rows.setdefault(span[4],[]).append(span)
        for row in rows.values():
            key=name,row[0][7],row[0][8]
            need([x[5] for x in row]==list(range(1,len(row)+1)),("out of sequence",key))
            need(row[-1][11]=="served" and all(x[11]=="refused" for x in row[:-1]),("no single winner",key))
            seen[key]+=1
            won[row[-1][5]]+=1
    need(seen==wanted,("list coverage",len(wanted-seen),len(seen-wanted)))
    print("All 685 lists matched. Final local slots",sorted(won.items()))

if __name__=="__main__":
    got=coverage("\n".join(Path(f).read_text(errors="replace") for f in sys.argv[1:]),TARGETS)
    choices(got["//compiler/resolve:resolve"],Path(__file__).with_name("sites.tsv"))
