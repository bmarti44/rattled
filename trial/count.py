#!/usr/bin/env python3
# By the Rattled project. Compare actual program names with the cases in the variant scripts in this checkout.
# SPDX-License-Identifier: Apache-2.0
from collections import Counter
from pathlib import Path
import json,re,sys
variants="//tests/programs:variants_test"
other="//tests/verdict:other_module_test"

def recorded(part,group):
    results=json.loads(Path(f"results-{part}-of-21.json").read_text())
    expected=[variants]+([other] if group=="2/2" else [])
    assert sorted(results)==sorted(expected),results.keys()
    assert all(r["status"]=="PASSED" for r in results.values()),results
    assert results[variants]["variants"]==group,results
    return results

if len(sys.argv)==2:
    part=sys.argv[1]
    group={"4":"1/2","7":"2/2"}[part]
    results=recorded(part,group)
    log=Path("rattle/bazel-testlogs/tests/programs/variants_test/test.log").read_text(errors="replace")
    rows=re.findall(r"^([A-Za-z_0-9]+) took ([0-9]+) seconds$",log,re.M)
    assert rows and len({name for name,_ in rows})==len(rows),rows
    Path(f"ran-{part}.json").write_text(json.dumps(rows))
    print(group,len(rows),"distinct program groups passed",results)
else:
    found=Counter()
    for part,group in [("4","1/2"),("7","2/2")]:
        results=recorded(part,group)
        rows=json.loads(Path(f"ran-{part}.json").read_text())
        found.update(name for name,_ in rows)
        print(group,len(rows),results)
    scripts=Path("rattle/tests/programs")
    expected=Counter()
    for script in scripts.rglob("*variants.sh"):
        expected.update(re.findall(r"^check_([A-Za-z_0-9]+)\(\)",script.read_text(),re.M))
    assert expected and set(expected.values())=={1}
    assert expected==found,(expected-found,found-expected)
    print("Both halves together ran each of the",len(expected),"program groups exactly once.")

