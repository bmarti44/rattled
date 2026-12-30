#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Check each refusal and separate compiler CPU from elapsed test time."""
from collections import Counter
from pathlib import Path
import json
import re
import sys

CASES={"options":("core",10),"streams":("std",27)}

def require(value,label):
    if not value:
        raise ValueError(str(label))

def read(raw,case,logic,timed):
    crate,count=CASES[case]
    times=re.findall(r"^"+case+r" took (\d+) seconds$",raw,re.M)
    asked=sorted(re.findall(r"^"+crate+r" fails:  (\S+)$",raw,re.M))
    seen=sorted(re.findall(r"^variant-refused-v1 (\S+)$",raw,re.M))
    require(len(times)==1 and len(asked)==len(set(asked))==count and sorted(set(seen))==asked,(case,asked,seen))
    result={"test_body_s":int(times[0]),"expected":asked,"observed":seen}
    failed=re.findall(r"^variant-exit-v1 (\S+) (\S+) (\d+)$",raw,re.M)
    require(len(failed)==1 and failed[0][:2]==(crate,"theorem") and 0<int(failed[0][2])<126,failed)
    result["exit"]=int(failed[0][2])
    if not timed:
        require(not re.search(r"(?:variant-(?:packs|step|logic|stage)|(?:antt|rattle)-time)-v1",raw),"quiet")
        return result
    packs=re.findall(r"^variant-packs-v1 (\S+) (\d+) (\d+)$",raw,re.M)
    require([p[0] for p in packs]==["core","std"],"pack inventory")
    result["packs"]={c:[int(n),int(b)] for c,n,b in packs}
    modes=re.findall(r"^variant-logic-v1 (\S+) (\S+) (\S+)$",raw,re.M)
    require(modes==[(crate,step,logic) for step in ("contracts","theorem")],modes)
    steps={}
    for line in raw.splitlines():
        if not line.startswith("variant-step-v1 "):
            continue
        _,c,name,code,elapsed,user,system,peak=line.split()
        require(c==crate and name not in steps,line)
        require(int(code)>0 if name=="theorem" else int(code)==0,line)
        steps[name]={"status":int(code),"wall_s":float(elapsed),"cpu_s":round(float(user)+float(system),3),"peak_kib":int(peak)}
    require(list(steps)==["interface","codegen-interface","contracts","theorem"],list(steps))
    result["commands"]=steps
    require(steps["theorem"]["status"]==result["exit"],"exit status")
    checks={}
    current=None
    phases=Counter()
    for line in raw.splitlines():
        if line.startswith("variant-stage-v1 "):
            _,c,current=line.split()
            require(c==crate and current not in checks,line)
            checks[current]=[]
        if line.startswith("antt-time-v1"):
            if re.fullmatch(r"antt-time-v1 \d+ (?:module|declaration)(?: \d+){4} \S+ \S+",line):
                require(current and checks[current],line)
                continue
            require(current and re.fullmatch(r"antt-time-v1 \d+ check(?: \d+){6}",line),line)
            values=list(map(int,line.split()[3:]))
            require(values[2]>=values[3],line)
            checks[current].append(values)
        if line.startswith("rattle-time-v1 "):
            _,c,name,us=line.split()
            require(current and c==crate and name.startswith(current+".") and us.isdecimal(),line)
            phases[name]+=int(us)
    require(list(checks)==["contracts","theorem"],list(checks))
    for stage,records in checks.items():
        require(records and phases[stage+".prove"]>0,stage)
    result["checks"]=checks
    result["phases_us"]=dict(phases)
    return result

def command_time(path):
    elapsed,user,system,peak,status=path.read_text().split()
    require(status=="0",path.name)
    return {"wall_s":float(elapsed),"cpu_s":round(float(user)+float(system),3),"peak_kib":int(peak)}

def audit(root):
    out={"build":command_time(root/"build.time")}
    for case in CASES:
        runs=out[case]={}
        for switch in ("on","off"):
            key=case+"-"+switch
            result=read((root/(key+".test")).read_text(),case,root.name,switch=="on")
            result["bazel"]=command_time(root/(key+".time"))
            runs[switch]=result
        require(runs["on"]["observed"]==runs["off"]["observed"] and runs["on"]["exit"]==runs["off"]["exit"],case+" changed refusals")
        if root.name=="base":
            prior=json.loads((root.parent/"full"/"summary.json").read_text())[case]["on"]
            for key in ("expected","observed","packs"):
                require(prior[key]==runs["on"][key],key)
            require(prior["commands"]["theorem"]["status"]==runs["on"]["commands"]["theorem"]["status"],case)
        print(case,len(runs["on"]["observed"]),"refusals. Body seconds timed, quiet",
              runs["on"]["test_body_s"],runs["off"]["test_body_s"],"timed theorem",runs["on"]["commands"]["theorem"])
    return out

if __name__=="__main__":
    folder=Path(sys.argv[1])
    (folder/"summary.json").write_text(json.dumps(audit(folder),indent=2)+"\n")
