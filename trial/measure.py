#!/usr/bin/env python3
"""TRIAL. What checking generated proofs costs, and with another AnTT.

    measure.py RELEASE OUT pairs VARIANT...   the release's compiler and each variant in turns, on the medium and the large program
    measure.py RELEASE OUT profile frames     call stacks, waiting, and several processes at once
    measure.py RELEASE OUT train counting     runs one build that counts
    measure.py RELEASE OUT core VARIANT...    core's theorem, with the time of each file
"""
import collections, hashlib, json, os, re, shutil, statistics, subprocess, sys, threading, time
from pathlib import Path

RELEASE, OUT, MODE, *VARIANTS = sys.argv[1:]
RELEASE, OUT = Path(RELEASE).resolve(), Path(OUT).resolve()
HERE = Path(__file__).resolve().parent.parent
BUILD = HERE / "rattle/build"
SPEED = HERE / "tools/ci/speed"
WORK = Path("/tmp/cheap")
OUT.mkdir(parents=True, exist_ok=True)
MALLOC = {"GLIBC_TUNABLES": "glibc.malloc.top_pad=67108864:glibc.malloc.hugetlb=1:glibc.malloc.tcache_count=1000"}


def binary(name):
    return RELEASE / "build/rattle" if name == "release" else BUILD / name


def said(*words, **more):
    done = subprocess.run([str(it) for it in words], capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"{' '.join(map(str, words))[:600]}\nstatus {done.returncode}\n{done.stdout[-3000:]}\n{done.stderr[-5000:]}")
    return done.stdout


def fresh(name):
    folder = WORK / name
    subprocess.run(["sudo", "rm", "-rf", str(folder)], check=True)
    folder.mkdir(parents=True)
    return folder


def program(copies):
    names = sorted(it.stem for it in SPEED.glob("*.rs"))
    modules = [f"{name}_{copy}" for copy in range(copies) for name in names]
    text = "#![dialect(Rust)]\n" + "".join(
        f"mod {it} {{\n{(SPEED / it.rpartition('_')[0]).with_suffix('.rs').read_text()}}}\n" for it in modules)
    calls = "".join(f"    if chosen == {number} {{\n        {it}::main();\n    }}\n" for number, it in enumerate(modules, 1))
    return text + "fn main() {\n    let chosen = std::env::args().count();\n" + calls + "}\n"


def steps(size):
    """The words of the theorem step and of the verdict, as `rattle-run` gives them."""
    root = WORK / "release"
    (root / "build").mkdir(parents=True, exist_ok=True)
    shutil.copy(RELEASE / "rattle-run", root / "rattle-run")
    if not (root / "build/release").exists():
        (root / "build/release").symlink_to(RELEASE / "build/release")
    wrapper = root / "build/rattle"
    wrapper.write_text(f"#!/bin/bash\nprintf '%s\\0' \"$@\" > \"$ARGUMENTS/$1\"\nexec {binary('release')} \"$@\"\n")
    wrapper.chmod(0o755)
    folder = fresh(f"program-{size}")
    source = folder / f"{size}.rt"
    source.write_text(program({"medium": 1, "large": 10}[size]))
    arguments = fresh(f"arguments-{size}")
    said(root / "rattle-run", "--output", arguments / "made", source, env={**os.environ, "ARGUMENTS": str(arguments)})
    print(f"{size}: {len(source.read_text().splitlines())} lines", flush=True)
    return {step: (arguments / step).read_text().split("\0")[:-1] for step in ("theorem", "verdict")}


def placed(words, folder, threads):
    old = str(Path(words[words.index("--output") + 1]).parent) + "/"
    words = [f"{folder}/{it[len(old):]}" if it.startswith(old) else it for it in words]
    words[words.index("--threads") + 1] = str(threads)
    return words


def timed(before, words, **more):
    numbers = WORK / f"numbers-{threading.get_ident()}"
    done = subprocess.run([*map(str, before), "/usr/bin/time", "--quiet", "-f", "%e %U %S %M", "-o", str(numbers), *map(str, words)],
                          capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"status {done.returncode} of {words[0]}\n{done.stdout[-3000:]}\n{done.stderr[-6000:]}")
    seconds, user, system, kib = map(float, numbers.read_text().split()[-4:])
    return {"seconds": seconds, "processor": user + system, "mib": kib / 1024}


def files(folder):
    return {str(it.relative_to(folder)): hashlib.sha256(it.read_bytes()).hexdigest() for it in sorted(folder.rglob("*")) if it.is_file()}


def compared(name, one, other):
    same = sum(one.get(it) == other[it] for it in other)
    differ = [it for it in {**one, **other} if one.get(it) != other.get(it)]
    print(f"   {name}: {same} of {len(one)} files are the release's, byte for byte; others: {len(differ)}", differ[:4], flush=True)


def tell(name, all_):
    middle = {it: statistics.median(one[it] for one in all_) for it in all_[0]}
    values = [it["seconds"] for it in all_]
    print(f"{name}: {middle['seconds']:.2f} s ({min(values):.2f} to {max(values):.2f}), processor {middle['processor']:.2f} s, "
          f"{middle['mib']:.0f} MiB", flush=True)
    return middle


def pairs():
    results = {}
    for size, rounds in (("medium", 5), ("large", 3)):
        words = steps(size)
        got, made = collections.defaultdict(list), {}
        for round_ in range(rounds):
            for threads in (1, 4):
                for name in ("release", *VARIANTS)[:: 1 if round_ % 2 == 0 else -1]:
                    folder = fresh("steps")
                    got[name, threads].append(timed([], [binary(name), *placed(words["theorem"], folder, threads)]))
                    if round_ == 0 and threads == 1:
                        made[name] = files(folder)
                        said(binary(name), *placed(words["verdict"], folder, 4))
                        print(f"   {size}, {name}: the verdict is yes", flush=True)
        for name in VARIANTS:
            compared(f"{size}, {name}", made["release"], made[name])
        for threads in (1, 4):
            base = tell(f"{size}, {threads} threads, release", got["release", threads])
            for name in VARIANTS:
                its = tell(f"{size}, {threads} threads, {name}", got[name, threads])
                print(f"      {100 * (its['seconds'] / base['seconds'] - 1):+.1f}% on the clock, {100 * (its['processor'] / base['processor'] - 1):+.1f}% of processors", flush=True)
        results[size] = {f"{name}, {threads}": it for (name, threads), it in got.items()}
        (OUT / "pairs.json").write_text(json.dumps(results))


def folded(data, target, fields="tid,time,event,ip,sym"):
    """Each sample's stack on one line, the outermost function first."""
    text = subprocess.Popen(["sudo", "perf", "script", "--no-inline", "-i", str(data), "-F", fields], stdout=subprocess.PIPE, text=True, errors="replace")
    pack = subprocess.Popen(["zstd", "-q", "-9", "-f", "-o", str(target)], stdin=subprocess.PIPE, text=True)
    head, stack, count = None, [], 0
    for line in text.stdout:
        if not line.strip():
            if head:
                pack.stdin.write(head + "\t" + ";".join(reversed(stack)) + "\n")
                count += 1
            head, stack = None, []
        elif head is None:
            head = " ".join(line.split()[:3])
        else:
            stack.append(re.sub(r"\s", " ", line.strip().split(" ", 1)[-1]))
    if head:
        pack.stdin.write(head + "\t" + ";".join(reversed(stack)) + "\n")
    pack.stdin.close()
    pack.wait()
    print(f"   {target.name}: {count} samples", flush=True)


def recorded(name, words, options, **more):
    data = WORK / "perf.data"
    subprocess.run(["sudo", "rm", "-f", str(data)], check=True)
    done = subprocess.run(["sudo", "--preserve-env", "perf", "record", "-q", *options, "-o", str(data), "--", *map(str, words)],
                          capture_output=True, text=True, errors="replace", check=False, **more)
    if done.returncode:
        sys.exit(f"perf: {done.stderr[-3000:]}")
    folded(data, OUT / f"{name}.stacks.zst")


def running(words):
    """How many threads want a processor, looked at every 20 ms."""
    process = subprocess.Popen(list(map(str, words)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seen = []
    began = time.monotonic()
    while process.poll() is None:
        count = 0
        for it in Path(f"/proc/{process.pid}/task").glob("*/stat"):
            try:
                count += it.read_text().rpartition(")")[2].split()[0] == "R"
            except OSError:
                pass
        seen.append((round(time.monotonic() - began, 3), count))
        time.sleep(0.02)
    return seen


def profile():
    print(said("lscpu", "-e"), flush=True)
    [name] = VARIANTS
    words = {size: steps(size)["theorem"] for size in ("medium", "large")}
    for size in ("medium", "large"):
        for threads in (1, 4):
            for which in ("release", name):
                tell(f"{size}, {threads} threads, {which}", [timed([], [binary(which), *placed(words[size], fresh("steps"), threads)])])
    for size in ("medium", "large"):
        for threads in (1, 4):
            recorded(f"{size}-{threads}", [binary(name), *placed(words[size], fresh("steps"), threads)], ["-F", "997", "--call-graph", "fp"])
    recorded("large-4-switches", [binary(name), *placed(words["large"], fresh("steps"), 4)], ["-e", "sched:sched_switch", "--call-graph", "fp"])
    seen = running([binary("release"), *placed(words["large"], fresh("steps"), 4)])
    (OUT / "running.json").write_text(json.dumps(seen))
    print("threads that want a processor, by share of the time:", sorted(collections.Counter(it[1] for it in seen).items()), flush=True)
    # What the machine itself does: processes that share nothing, each with one thread.
    for places in ([0], [0, 1], [0, 2], [0, 1, 2, 3]):
        got = [None] * len(places)

        def one(at, place):
            got[at] = timed(["taskset", "-c", str(place)], [binary("release"), *placed(words["large"], folders[at], 1)])

        folders = [fresh(f"steps-{place}") for place in places]
        workers = [threading.Thread(target=one, args=it) for it in enumerate(places)]
        [it.start() for it in workers]
        [it.join() for it in workers]
        print(f"{len(places)} processes at once, on processors {places}:", ", ".join(f"{it['seconds']:.1f} s" if it else "failed" for it in got), flush=True)


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=HERE / "rattle", check=True, stdout=subprocess.PIPE, text=True).stdout


def theorem_of(crate):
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
    return root, list(action["arguments"])


def here(own, crate, folder, threads, name):
    own = list(own)
    (folder / f"{crate}.theorem.cache").mkdir(parents=True)
    own[own.index("--output") + 1], own[own.index("--threads") + 1] = str(folder / f"{crate}.theorem"), str(threads)
    [at] = [it for it, word in enumerate(own[:4]) if word.endswith("build/rattle") or word == "theorem"][:1]
    if own[at] == "theorem":
        at -= 1
    print("   the compiler in the command:", own[at], flush=True)
    own[at] = str(binary(name))
    return own


def core():
    root, own = theorem_of("core")
    made = {}
    for threads in (4, 1):
        for name in ("release", *VARIANTS):
            folder = fresh("step-core")
            began = time.time()
            its = tell(f"core, {threads} threads, {name}", [timed([], here(own, "core", folder, threads, name), cwd=root, env={**os.environ, **MALLOC})])
            all_ = sorted((it.stat().st_mtime - began, it.stat().st_size, str(it.relative_to(folder))) for it in folder.rglob("*.oantt"))
            (OUT / f"core.{name}.{threads}.json").write_text(json.dumps([its, all_]))
            if threads == 1:
                last, kinds, size = 0, collections.Counter(), collections.Counter()
                for when, bytes_, file in all_:
                    kind = next((it for it in ("needs", "answers", "gathered", "goals", "checks", "proofs") if f"-{it}" in file.split("/", 1)[-1]), "other")
                    kinds[kind] += when - last
                    size[kind] += bytes_
                    last = when
                print("     ", ", ".join(f"{it} {n:.1f} s {size[it] >> 20} MiB" for it, n in kinds.most_common()), flush=True)
                made[name] = files(folder)
    for name in VARIANTS:
        compared(f"core, {name}", made["release"], made[name])
    if "frames" in VARIANTS:
        recorded("core-1", here(own, "core", fresh("step-core"), 1, "frames"), ["-F", "199", "--call-graph", "fp"], cwd=root, env={**os.environ, **MALLOC})


def train():
    [name] = VARIANTS
    counts = {**os.environ, "LLVM_PROFILE_FILE": "/tmp/counts/%p.%m.profraw"}
    print(timed([], [binary(name), *placed(steps("medium")["theorem"], fresh("steps"), 1)], env=counts), flush=True)
    root, own = theorem_of("heap")
    print(timed([], here(own, "heap", fresh("step-heap"), 1, name), cwd=root, env={**counts, **MALLOC}), flush=True)
    print(said("ls", "-l", "/tmp/counts"), flush=True)


{"pairs": pairs, "profile": profile, "core": core, "train": train}[MODE]()
