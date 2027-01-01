"""This experiment takes a subset of a real build. No selected start has a timer or another test beside it."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, "tools/par-tests")
import histories as h
import par_tests as t
import starts

out, group, sha = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
programs = json.loads(group.read_text())
required = json.loads((out / "required.json").read_text())
assert required["sha256"] == sha
for p in programs:
    p["id"] = h.program_id(p)
longest = starts.table(t.HERE / "long-tests.txt", 3)
ignored = t.ignored_tests(programs, t.HERE / "landing-skip-tests.txt")
named = {p["name"].removesuffix(" --ignored"): p["tests"] for p in ignored}
wanted = t.tests_of_the_cut(programs, longest, named)
assert named.keys() <= wanted.keys()
for p in programs:
    if p['name'] in wanted:
        assert sorted(wanted[p['name']]) == required['cases'][p['id']]
# Raw archive payload only. Keep every helper on every receiver for this estimate.
sizes = {p["program"]: Path(p["program"]).stat().st_size for p in programs}
other = sum(f.stat().st_size for top in ("target", "build") for f in (group.parent / top).rglob("*")
            if f.is_file() and str(f) not in sizes)
for count in (3, 25):
    all_starts = starts.of_all(programs, dict(t.slow_first()), longest, wanted, count, 4)
    shares = starts.divided(all_starts, count)
    assignments = [starts.account(all_starts, mine, wanted, k+1, count) for k, mine in enumerate(shares)]
    assert not starts.missing(assignments)
    (out / f"division-{count}.json").write_text(json.dumps(assignments))
    payloads = [other + sum(sizes[path] for path in {p["program"] for p in share}) for share in shares]
    print("receivers", count, "all raw bytes each", sum(sizes.values())+other, "selective with helpers", payloads, flush=True)
    if count == 3:
        first = shares
# Fetch whole starts as the gate would run them. Check every changed Rust test, the single longest
# uncut oracle, the other library histories, and all custom programs which do not use a logfile.
extra = {'whole_trees', 'incremental_oracle_lib',
         'tests::tickets::the_accepted_texts_check_alike_with_written_bodies_under_tickets'}
selected = h.PIECES | extra | set(h.BARE)
focused = {key: here for key,tests in required["cases"].items() if (here:=sorted(set(tests) & selected))}
assert sorted(test for tests in focused.values() for test in tests)==sorted(selected)
(out / "focus.json").write_text(json.dumps(dict(required, cases=focused)))
take = []
for share, assigned in enumerate(first):
    for p in assigned:
        names = p.get("tests", [p['name']])
        if selected.intersection(names):
            assert len(names) == 1
            take.append((names[0],share,p))
assert sorted(n for n,_,_ in take) == sorted(selected)
complete = [[], [], []]
failed = []
for index, (test,share,p) in enumerate(sorted(take,key=lambda r: (r[0]!="whole_trees",r[0]))):
    # No cache from a different start. Timings include all the work of the test.
    os.environ["ANTT_CACHE_DIR"] = str(group.parent / f"cache-{index}")
    p,status,said,elapsed=t.run_one(p,str(out / 'starts.tsv'))
    print(f"{test} status {status} elapsed {elapsed:.2f} s histories {len(p.get('records', []))}",flush=True)
    if status:
        (out / f"failure-{index}.log").write_text(said)
        print(said[-1800:],flush=True)
        failed.append(test)
    else:
        complete[share].append(p)
        if "records" in p:
            (out / f"{test}.json").write_text(json.dumps(p["records"]))
            if h.ordered(p["records"])!=h.ordered(required["histories"][test]):
                print("wrong history list", test,flush=True)
                failed.append(test)
for i,done in enumerate(complete,1):
    (out / f"account-{i}.json").write_text(json.dumps(dict(share=[i,3], **h.evidence(done,sha))))
if failed:
    sys.exit(f"failed: {failed}")
