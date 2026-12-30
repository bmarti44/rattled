#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Record only a single fresh process per requested normal and test theorem."""
import gzip,json,re,sys
from pathlib import Path
def need(ok,what):
    if not ok:
        raise ValueError(str(what))
def one(items,label):
    items=list(items)
    need(len(items)==1,(label,len(items)))
    return items[0]

def fresh(events, label):
    name = "Checking the theorem of " + label
    a = one((x for x in events if x.get("cat") == "action processing" and x.get("name") == name
             and x.get("args", {}).get("mnemonic") == "RattleTheorem"), label)
    proc = one((x for x in events if x.get("cat") == "general information"
                and x.get("name") == "subprocess.run" and x.get("ph") == "X"
                and x["pid"] == a["pid"] and x["tid"] == a["tid"]
                and a["ts"] <= x["ts"] < x["ts"] + x["dur"] <= a["ts"] + a["dur"]), label)
    return proc["dur"]

def main(folder):
    targets=(folder/'targets').read_text().splitlines()
    need(len(set(targets))==len(targets)==10,'named crates')
    log=(folder/'job.log').read_text(errors='replace')
    need(not re.search(r'(?m)(?:^|\s)(?:(?:rattle|antt)-time|proof-(?:family|setup)|grind-work)-v\d+\b',log),'unexpected timing')
    with gzip.open(folder/'profile.gz') as f:
        events=json.load(f)['traceEvents']
    observed={}
    for target in targets:
        for suffix in ('','.tests'):
            name=target+suffix
            observed[name]=fresh(events,name)
    need(len(observed)==20 and all(x>0 for x in observed.values()),'incomplete subprocesses')
    stat=json.loads((folder/'build.json').read_text())
    need(stat['exit_status']==0 and bool(stat['processors']),'build')
    for name,x in observed.items():
        print(name,round(x/1e6,3),'seconds')
    (folder/'summary.json').write_text(json.dumps(observed,indent=2)+'\n')
if __name__=='__main__':
    main(Path(sys.argv[1]))
