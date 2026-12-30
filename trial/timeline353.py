#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Read the thread-local traces from this trial. No elapsed figures are added."""
from collections import Counter
from pathlib import Path
import re
import sys

TARGETS={
    "//compiler/resolve:resolve":(
        "scope-bound-sharing-fixed-impl-Scope-a-bound_on_fixed-new-bound-requires",
        "headers-type_definition-impl-Variants-a-mark_default-returns-clause-variants",
        "scope-capture-written_method-loop-index-preserved"),
    "//compiler/backend/codegen/optimizing/passes/simplify:simplify":(
        "values-known-product-overflow_sub-zeros","values-known-product-overflow_mul-result"),
    "//library/core:core":("wide_ln","small_ln","long_ln"),
    "//library/std:std":(
        "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_lowercase-in_case?loop-smaller",
        "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_uppercase-in_case?loop-smaller",
        "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_lowercase-in_case?split_at_mut-in-Some-requires",
        "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_uppercase-in_case?split_at_mut-in-Some-requires",
        "io-adapters-impl-Read-for-Take-R-read_to_end-append_rest-allowed"),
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

def read(log,targets=TARGETS):
    start=re.compile(r"(?:^|\s)(INFO: From |(?:attempt-v2|antt-time-v1|rattle-time-v1)(?=\s|$))")
    log="\n".join(line[m.start(1):] for line in log.splitlines() if (m:=start.search(line)))
    parts=re.split(r"(?m)^INFO: From ",log)
    need("attempt-v2" not in parts[0],"event outside action")
    got={}
    for part in parts[1:]:
        lines=part.splitlines()
        title=lines[0]
        entries=trace(lines)
        for target,names in targets.items():
            if title!="Checking the theorem of "+target+":": continue
            need(target not in got,("duplicate target",target))
            crate=target.split(":")[1]
            check=re.findall(r"(?m)^antt-time-v1 ([0-9]+) check ([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+)$",part)
            prove=re.findall(r"(?m)^rattle-time-v1 (\S+) theorem\.prove ([0-9]+)$",part)
            need(len(check)==len(prove)==1 and prove[0][0]==crate,(target,check,prove))
            pid,n,wall,decls,reuse,elab,kernel=map(int,check[0])
            need(n and decls and not reuse and 0<wall<=num(prove[0][1]),(target,check,prove))
            need(all(p==pid for p,_ in entries),("wrong process",target))
            for wanted in names:
                keep=[v for v in entries.values() if v[0]==wanted]
                need(keep,("no group recorded for",target,wanted))
                for kind in ("query","initial"):
                    need(any(any(s[3]==kind for s in v[3]) for v in keep),
                         ("no tactic cycle",target,wanted,kind))
                if wanted.startswith("values-known-product-"):
                    need(any(any(s[3]=="alternative" and s[11]=="served" for s in v[3]) for v in keep),("no served row",wanted))
            got[target]=(num(prove[0][1]),wall,elab,kernel,entries)
    need(set(got)==set(targets),("missing",set(targets)-set(got)))
    return got

def show(got):
    print("The group runs, calls and cycles overlap. All intervals below are in us, inclusive. A served alternative is a local result.")
    print("Query flags 1 wording, 2 guessing, 4 sketch, 8 for words, 16 not at first, 32 typed, 64 hidden holes, 128 shown holes.")
    print("Alternative flags 1 wording, 2 guessing, 4 sketch. Cycle flags 1 advice, 2 raised. Zero means none of these flags.")
    print("start duration id kind row slot count place-start place-end label flags outcome answer_steps")
    print("Query steps may come from an earlier answer. Use run and cycle spans to identify actual execution.")
    print("Request and continuation events do not count internal reposts. A deferred wait spans setup to reentry.")
    print("A served alternative includes checking its remaining lists. Use the remaining-lists phase to isolate that work.")
    for key,(prove,wall,elab,kernel,entries) in got.items():
        print(key,"prove",prove,"AnTT",wall,"worker elaboration",elab,"worker kernel",kernel)
        for (pid,seq),(name,elapsed,events,spans) in entries.items():
            print(pid,seq,name,elapsed,len(events),"events",dict(Counter(e[-1] for e in events if e[1]=="event")))
            for record in sorted(spans): print(*record)
            for event in events:
                if event[1] in ("phase","event"): print(*event)

if __name__=="__main__":
    show(read(Path(sys.argv[1]).read_text(errors="replace")))
