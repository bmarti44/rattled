import hashlib,json,os,resource,shutil,statistics,subprocess,tempfile,time
from pathlib import Path
top=Path.cwd()
root=top/"rattle"
logic=root/"logic/checker/src"
original={name:(logic/name).read_bytes() for name in ("Function.antt","Contracts.antt")}
named={name:(top/"trial"/name).read_bytes() for name in original}
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
compiler=digest(root/"build/rattle")
print("Compiler",compiler)
def cpu():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime+r.ru_stime
def action():
    flags=["--noshow_progress","--jobs=3"]
    if (root/"build/antt").is_file(): flags+=["--//bazel:antt=//:build/antt"]
    subprocess.run(["bazelisk","build",*flags,"--remote_download_outputs=all","--output_groups=+hashes","//bazel:logic","//bazel:linux_logic","//bazel:checked_logic","//bazel:checked_linux_logic","//library/core:core"],cwd=root,check=True)
    query='mnemonic("RattleTheorem", //library/core:core)'
    output=subprocess.check_output(["bazelisk","aquery",*flags,"--output=jsonproto","--noinclude_artifacts",query],cwd=root)
    acts=json.loads(output)["actions"]
    candidates=[a for a in acts if "--output" in a["arguments"] and a["arguments"][a["arguments"].index("--output")+1].endswith("/core.theorem")]
    assert len(candidates)==1,[(a["mnemonic"],a["arguments"][:10]) for a in acts[:4]]
    act=candidates[0]
    cwd=Path(subprocess.check_output(["bazelisk","info","execution_root"],cwd=root,text=True).strip())
    args=act["arguments"]
    assert args[1]=="theorem" and "--untracked" in args and "--threads" in args,args[:10]
    assert digest(cwd/args[0])==compiler
    env={**os.environ,**{kv["key"]:kv["value"] for kv in act.get("environmentVariables",[])}}
    return cwd,args,env
times={"expanded":[],"named":[]}
known={}
try:
    with tempfile.TemporaryDirectory() as scratch:
        for label in ("expanded","named","named","expanded"):
            print("Checking",label,flush=True)
            for name,body in (original if label=="expanded" else named).items():
                if (logic/name).read_bytes()!=body: (logic/name).write_bytes(body)
            cwd,words,env=action()
            output=Path(scratch)/"step/core.theorem"
            words[words.index("--output")+1]=str(output)
            print("Command",words[:10],flush=True)
            for n in range(2):
                output.parent.mkdir()
                started,usage=time.monotonic(),cpu()
                subprocess.run(words,cwd=cwd,env=env,check=True)
                wall,used=time.monotonic()-started,cpu()-usage
                result=digest(output)
                assert known.setdefault(label,result)==result
                files=[p for p in output.parent.rglob("*") if p.is_file()]
                sizes=sum(p.stat().st_size for p in files)
                times[label].append((wall,used))
                print(label,"seconds, CPU, theorem bytes, files, total bytes, digest",round(wall,3),round(used,3),output.stat().st_size,len(files),sizes,result,flush=True)
                shutil.rmtree(output.parent)
finally:
    for name,body in original.items(): (logic/name).write_bytes(body)
for label,entries in times.items():
    print(label,"wall and CPU medians",list(map(statistics.median,zip(*entries))),flush=True)
