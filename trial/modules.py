"""TRIAL. modules.py CRATE...: proves each crate's theorem once more on one thread, and says how long each module took.

With one thread AnTT checks one module after another, and writes each one's file when it is done. So the time between two
files is about what the later module took. perf says which functions the time goes to.
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
OUT = Path("out").resolve()
OUT.mkdir(exist_ok=True)
MALLOC = "glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000"


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


for crate in sys.argv[1:]:
    target = f"//library/{crate}:{crate}"
    bazel("build", "--noshow_progress", target)
    root = Path(bazel("info", "execution_root").strip())
    asked = json.loads(bazel("aquery", "--output=jsonproto", "--include_param_files", f'mnemonic("RattleTheorem$", {target})'))
    [action] = [it for it in asked["actions"] if f"{crate}.theorem" in " ".join(it["arguments"])]
    for it in action.get("paramFiles", []):
        file = root / it["execPath"]
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            file.write_text("\n".join(it.get("arguments", [])) + "\n")
    own = list(action["arguments"])
    place, at = own.index("--output") + 1, own.index("--threads") + 1
    made, folder = root / own[place], Path(f"/tmp/step-{crate}")
    shutil.rmtree(folder, ignore_errors=True)
    (folder / f"{crate}.theorem.cache").mkdir(parents=True)
    own[place], own[at] = str(folder / f"{crate}.theorem"), "1"
    began = folder / "began"
    began.touch()
    perf = ["sudo", "--preserve-env", "perf", "record", "-q", "-F", "49", "-g", "-o", f"/tmp/{crate}.perf", "--"]
    timed = ["/usr/bin/time", "-f", "TIMED %e %U %S %M", *own]
    done = subprocess.run([*perf, *timed], cwd=root, capture_output=True, text=True, errors="replace", env={**os.environ, "GLIBC_TUNABLES": MALLOC})
    print(f"== {crate}: status {done.returncode}, same output {(folder / f'{crate}.theorem').read_bytes() == made.read_bytes()}")
    print(done.stderr[-600:], flush=True)
    start = began.stat().st_mtime
    files = sorted((it.stat().st_mtime - start, it.stat().st_size, str(it.relative_to(folder))) for it in folder.rglob("*.oantt"))
    (OUT / f"{crate}.files.json").write_text(json.dumps(files))
    last, took = 0, []
    for when, size, name in files:
        took.append((when - last, size, name))
        last = when
    total = sum(it[0] for it in took)
    print(f"{len(files)} files; the first after {files[0][0]:.0f} s, the last after {last:.0f} s")
    took.sort(reverse=True)
    for part in (10, 30, 100):
        print(f"the {part} slowest: {sum(it[0] for it in took[:part]):.0f} of {total:.0f} s")
    for seconds, size, name in took[:45]:
        print(f"{seconds:7.1f} s {size >> 10:7} KiB {name}")
    for name, more in (("flat", ["--no-children", "-g", "none"]), ("below", ["--children", "-g", "none"])):
        text = subprocess.run(["sudo", "perf", "report", "-i", f"/tmp/{crate}.perf", "--stdio", "--percent-limit", "0.4", *more], capture_output=True, text=True, errors="replace").stdout
        (OUT / f"{crate}.{name}.txt").write_text(text)
        print(f"-- {name}", *[line[:170] for line in text.splitlines() if re.match(r"\s+\d+\.\d+%", line)][:45], sep="\n", flush=True)
