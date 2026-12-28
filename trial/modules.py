"""TRIAL. modules.py CRATE...: proves each crate's theorem once more on one thread, and says how long each module took.

With one thread AnTT checks one module after another, and writes each one's file when it is done. So the time between two
files is about what the later module took. perf says which functions the time goes to.
"""
import bisect, collections, json, os, re, shutil, subprocess, sys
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
    perf = ["sudo", "--preserve-env", "perf", "record", "-q", "-F", "99", "-o", f"/tmp/{crate}.perf", "--"]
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
    # The first sample is taken as the process starts, so its time is that of `began`, to a tenth of a second.
    names = [name.split("/", 1)[1] for _, _, name in files]
    kinds = [next((kind for kind in ("needs", "answers", "gathered", "goals", "checks", "proofs") if f"-{kind}" in name), "other") for name in names]
    ends = [when for when, _, _ in files]
    text = subprocess.Popen(["sudo", "perf", "script", "-i", f"/tmp/{crate}.perf", "-F", "comm,time,ip,sym"], stdout=subprocess.PIPE, text=True, errors="replace").stdout
    zero, seen, slices = None, collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for line in text:
        found = re.match(r"\s*(\S+)\s+(\d+\.\d+):\s+[0-9a-f]+\s+(.*)", line)
        if not found or found[1] not in ("rattle", "time") and not found[1].startswith(("rattle", "antt")):
            continue
        when = float(found[2])
        zero = when if zero is None else zero
        at = bisect.bisect_left(ends, when - zero)
        phase = "before the first file" if at == 0 else "after the last" if at == len(ends) else kinds[at]
        word = re.search(r"(antt_\w+|image::allocator|[a-z_]\w*)(?=::|$)", found[3])
        part = word[1] if word else found[3][:20]
        seen[phase][part] += 1
        if at == 0:
            slices[int((when - zero) // 5) * 5][part] += 1
            seen["first, by function"][found[3][:90]] += 1
        if phase == "needs":
            seen["needs, by function"][found[3][:90]] += 1
    for phase, parts in seen.items():
        total = sum(parts.values())
        print(f"-- {phase}: {total / 99:.0f} s of samples")
        print("   " + "\n   ".join(f"{100 * n / total:5.1f}% {part}" for part, n in parts.most_common(26)), flush=True)
    for at, parts in sorted(slices.items()):
        total = sum(parts.values())
        print(f"-- from {at} s:", ", ".join(f"{part} {100 * n // total}%" for part, n in parts.most_common(6)), flush=True)
