#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Compare fresh proof commands on the same host."""
import gzip
import json
from pathlib import Path
import re
import sys

LABEL="//library/std:std"
ACTION="Checking the theorem of "+LABEL
def require(ok,what):
    if not ok:
        raise ValueError(str(what))

def single(rows,what):
    require(len(rows)==1,(what,len(rows)))
    return rows[0]

def process(events,action=ACTION):
    proof=single([x for x in events if x.get("cat")=="action processing" and x.get("name")==action
                  and x.get("args",{}).get("mnemonic")=="RattleTheorem"],action)
    begin=proof["ts"]
    finish=begin+proof["dur"]
    def inside(x):
        return x.get("pid")==proof["pid"] and x.get("tid")==proof["tid"] and x.get("ph")=="X" and (
            begin<=x["ts"]<x["ts"]+x["dur"]<=finish)
    run=single([x for x in events if x.get("name")=="subprocess.run"
                and x.get("cat")=="general information" and inside(x)],"a fresh prover command")
    return {"action_us":proof["dur"],"subprocess_us":run["dur"]}

GOALS={LABEL:[
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_lowercase-in_case?loop-smaller",
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_lowercase-in_case?split_at_mut-in-Some-requires",
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_lowercase-in_case?split_at_mut-requires",
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_uppercase-in_case?loop-smaller",
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_uppercase-in_case?split_at_mut-in-Some-requires",
    "slice-copies-impl-ToAsciiCase-for-a-u8-to_ascii_uppercase-in_case?split_at_mut-requires",
    "io-adapters-impl-Read-for-Take-R-read_to_end-append_rest-allowed"
]}

def read(log,profile,timed,direct):
    with gzip.open(profile) as stream: events=json.load(stream)["traceEvents"]
    raw=Path(log).read_text(errors="replace")
    markers=re.search(r"(?m)(?:^|\s)(?:named-v1|antt-time-v1|rattle-time-v1)\b",raw)
    require(bool(markers)==timed,"timing switch")
    blocks=re.split(r"(?m)^INFO: From ",raw)
    rows={}
    for target,goals in GOALS.items():
        action="Checking the theorem of "+target
        crate=target.split(":")[1]
        facts=process(events,action)
        rows[crate]=facts
        if timed:
            block=single([x for x in blocks if x.startswith(action+":\n")],action)
            check=single(re.findall(r"(?m)^antt-time-v1 (\d+) check (\d+) (\d+) (\d+) (\d+) (\d+) (\d+)$",block),"AnTT")
            pid,n,wall,decls,reuse,elab,kernel=map(int,check)
            prove=int(single(re.findall(r"(?m)^rattle-time-v1 "+crate+r" theorem\.prove (\d+)$",block),"prove"))
            require(0<wall<=prove<=facts["subprocess_us"] and decls and not reuse,(target,check,prove))
            facts.update(workers=n,prove_us=prove,antt_us=wall,decls=decls,elab_us=elab,kernel_us=kernel,goals={})
            named=re.findall(r"(?m)^named-v1 (\d+) (\d+) (\d+) (\d+) (\S+) (\S+)$",block)
            for goal in goals:
                proc,hit,e,k,module,_=single([row for row in named if row[-1]==goal],goal)
                require(int(proc)==pid and hit=="0" and module.startswith("Rattle-std-crate-proofs." if direct else "Rattle-std-crate-answers."),(pid,goal,module))
                facts["goals"][goal]=[int(e),int(k),module]
    return rows

if __name__=="__main__":
    root=Path(sys.argv[1])
    rows=read(root/"job.log",root/"profile.gz",sys.argv[2]=="on",root.name.startswith("direct-"))
    print(json.dumps(rows,sort_keys=True))
    (root/"summary.json").write_text(json.dumps(rows,indent=2)+"\n")
