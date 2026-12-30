# By the Rattled project. A trial that checks all the bytes of each step taken.
# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
import gzip, hashlib, json, re, sys

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024*1024), b''):
            h.update(data)
    return h.hexdigest()

def verify(made, used):
    assert not made["taken"] and len(used["taken"])>=20
    assert set(used["taken"])<=set(used["entries"])
    for step in used["taken"]:
        assert made["entries"].get(step)==used["entries"][step],step
    for group in ("entries","files","results"):
        left,right=made[group],used[group]
        errors=[k for k in left.keys() | right.keys() if left.get(k)!=right.get(k)]
        assert not errors,(group,errors[:5])

mode=sys.argv[1]
if mode=='compare':
    made,used=(json.loads(Path(name+'.json').read_text()) for name in ['record','keep'])
    verify(made,used)
    print("MATCHED",len(used['taken']),"of",len(used['entries']),"steps and",len(used['files']),"compared outputs and",len(used['results']),"tested target(s)")
    for broken in ['change','omit']:
        copy=json.loads(json.dumps(made))
        k=used['taken'][0]
        if broken=='change':
            copy['entries'][k][1]='0'*64
        else:
            del copy['entries'][k]
        try:
            verify(copy,used)
        except AssertionError:
            print("Refused",broken,k)
        else:
            raise AssertionError(broken)
    sys.exit(0)
assert mode in ['record','keep']
root=Path('rattle/bazel-bin')
records={}
taken=[]
for pattern in ['bazel/*.record','library/*/*.record']:
    for directory in sorted(root.glob(pattern)):
        step=str(directory.relative_to(root))
        [entry]=list(directory.iterdir())
        assert re.fullmatch(r'[0-9a-f]{64}\.(tar|taken)',entry.name)
        if entry.suffix=='.taken':
            assert mode=='keep'
            taken.append(step)
            entry=Path('rattle/build/checked')/entry.with_suffix('.tar').name
        records[step]=[entry.stem,digest(entry)]
        print(step,*records[step])
results={k:v["status"] for k,v in json.loads(Path(f'results-{sys.argv[2]}-of-4.json').read_text()).items()}
paths={}
for path in root.rglob('*'):
    if path.suffix not in ('.theorem','.records','.contracts','.below','.axioms','.bodies','.rti','.rtc','.o','.linked-theorem','.verdict','.rests_on','.left_out','.interface','.layouts'):
        continue
    if path.is_file() and not any(x.endswith(('.runfiles','.cache')) for x in path.parts):
        paths[str(path.relative_to(root))]=digest(path)
assert len(paths)>25 and len(records)>=20 and len(results)==1 and set(results.values())=={'PASSED'}
print("RESULT",mode,len(taken),len(records),len(paths),results)
events=json.load(gzip.open(f'profile-{sys.argv[2]}.gz'))['traceEvents']
print("CPU usage",round(sum(sum(e["args"].values()) for e in events if e.get("ph") == "C" and e["name"]=="CPU usage (total)")))
Path(mode+'.json').write_text(json.dumps(dict(entries=records,taken=taken,files=paths,results=results),indent=2,sort_keys=True))
