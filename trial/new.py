"""new.py SEED: builds what `bootstrap.sh --seed` builds, with the same compilers, in another order. Throwaway.

Run it in rattle/. What differs from bootstrap.sh, and each can be left out by a word in $WITHOUT:
  overlap    stage 1 begins beside antt's build, with the crates that don't need the table that antt prints
  both       one process writes a crate's two interfaces
  empty      stages 1 to 3 leave out the crates that have only proofs
  threads    the interfaces of core, alloc and std, and the links, use all processors
  share      stage 3 reads the interfaces that stage 2 wrote, whose sources and version are the same
  stub       the compilers of stages 2 to 4 get an image whose foreign functions only abort
  largest    objects start with the largest, not in the order of the crates
In all of them a step starts as soon as what it reads is there, $JOBS at once, the longest way to the end first.
"""
import heapq, os, re, shlex, signal, sys, time
from pathlib import Path

JOBS = int(os.environ.get("JOBS") or len(os.sched_getaffinity(0)))
TRACER = os.environ.get("TRACER", "trace")
WITHOUT = set(os.environ.get("WITHOUT", "").split())
LIBRARY = "core,os,access,heap,global,alloc,std"
O3 = ["-O3", "--profile", "compiler/cli/rattle/profile.txt"]
TOP, SMALL, PROVER = "compiler/cli/rattle", "compiler/cli/bootstrap", "compiler/antt"
LOGS = Path("build/new-logs")
does = lambda what: what not in WITHOUT


def name(label):
    return re.split("[/:]", label)[-1]


known = {}


def dependencies(label):
    if label not in known:
        found = [] if label == "library/core" else ["library/core"]
        for line in Path(label.split(":")[0], "BUILD.bazel").read_text().split("\n"):
            if it := re.match(r'^ *(deps = \[)?"//([^"]*)', line):
                found.append(it[2])
        known[label] = found
    return known[label]


def crates(top):
    seen, order = set(), []

    def visit(label):
        seen.add(label)
        for it in dependencies(label):
            if it not in seen:
                visit(it)
        order.append(label)

    visit(top)
    return order


def root(label):
    folder = label.split(":")[0]
    for path in (f"{folder}/src/lib.rt", f"{folder}/src/main.rt"):
        if Path(path).exists():
            return path
    return f"build/{folder}/src/lib.rt"


def lines(label):
    folder = Path(root(label)).parent
    return sum(path.read_bytes().count(b"\n") for path in folder.rglob("*.rt")) if folder.exists() else 1000


def has_only_proofs(label):
    path = Path(root(label))
    if str(path).startswith("build/") or len(list(path.parent.rglob("*.rt"))) != 1:
        return False
    return all(not it.strip() or it.lstrip().startswith("//") for it in path.read_text().split("\n"))


sys.setrecursionlimit(10000)
everything = crates(TOP)
dropped = {it for it in everything if has_only_proofs(it)} if does("empty") else set()
size = {it: lines(it) for it in crates(SMALL) + everything}
TYPES, CODE = "interface", "rtc" if does("both") else "codegen-interface"


def step(compiler, folder, crate, kind, *rest):
    return [TRACER, compiler, kind, "--unchecked", "--library-crates", LIBRARY, "--crate-name", crate, "--output", f"{folder}/{crate}.{kind}", *rest]


def source_step(compiler, folder, label, kind, *more, given=None, without=()):
    options = []
    for it in dependencies(label):
        if it not in without:
            stem = f"{given or folder}/{name(it)}"
            options += ["--interface", f"{stem}.{TYPES}", "--codegen-interface", f"{stem}.{CODE}"]
    if kind == "object":
        options.append("--baseline")
    return step(compiler, folder, name(label), kind, *more, *options, root(label))


def on_all_threads(label):
    return ["--threads", str(JOBS)] if does("threads") and label in ("library/core", "library/alloc", "library/std") else []


def object_step(compiler, folder, label, level, below, kind="bodies"):
    return step(compiler, folder, name(label), "object", *level, f"{folder}/{name(label)}.bodies", *[f"{folder}/{name(it)}.{kind}" for it in below])


def link_step(compiler, folder, crate, *image):
    objects = sorted(str(it) for it in Path(folder).glob("*.object"))
    return step(compiler, folder, crate, "link", *(["--threads", str(JOBS)] if does("threads") else []), "--unproved", *image, *objects)


# ---- Tasks


class Task:
    def __init__(self, title, make, needs, seconds, slots, after):
        self.title, self.make, self.seconds, self.slots, self.after = title, make, seconds, slots, after
        self.needs, self.users, self.priority = list(dict.fromkeys(needs)), [], 0.0


tasks = {}


def add(title, make, needs=(), seconds=1.0, slots=1, after=None):
    tasks[title] = Task(title, make, needs, seconds, slots, after)
    return title


def shell(text, title):
    head = "set -euo pipefail; source bootstrap/steps.sh; "
    return lambda: [TRACER, "bash", "-c", head + text, "--crate-name", title]


def finish_link(folder, crate):
    def move():
        os.replace(f"{folder}/{crate}.link", f"{folder}/{crate}")
        os.chmod(f"{folder}/{crate}", 0o755)

    return move


def interfaces(stage, compiler, folder, labels, needs, without=()):
    for it in labels:
        mine = [*needs, *sources(it)] + [f"{stage} {TYPES} {name(d)}" for d in dependencies(it) if d not in without]
        if not does("both"):
            mine += [f"{stage} {CODE} {name(d)}" for d in dependencies(it) if d not in without]
        seconds = 30 if it in ("library/core", "library/std") else 1.5 + size[it] / 15000
        if does("both"):
            add(f"{stage} {TYPES} {name(it)}", lambda it=it: source_step(compiler, folder, it, TYPES, "--codegen-output", f"{folder}/{name(it)}.{CODE}", *on_all_threads(it), without=without), mine, seconds)
        else:
            for kind in (TYPES, CODE):
                add(f"{stage} {kind} {name(it)}", lambda it=it, kind=kind: source_step(compiler, folder, it, kind, *on_all_threads(it), without=without), mine, seconds)


def after_interfaces(stage, label, without=()):
    kinds = (TYPES,) if does("both") else (TYPES, CODE)
    return [f"{stage} {kind} {name(it)}" for it in dependencies(label) if it not in without for kind in kinds] + sources(label)


def sources(label):
    return {"table_listings": ["listing"], "logic_hashes": ["logic hashes"], "compiler_source": ["source hash"]}.get(name(label), [])


def baseline_stage(stage, compiler, top, needs):
    folder, labels = f"build/stage{stage}", [it for it in crates(top) if it not in dropped]
    interfaces(stage, compiler, folder, labels, needs, dropped)
    for it in labels:
        add(f"{stage} object {name(it)}", lambda it=it: source_step(compiler, folder, it, "object", without=dropped), [*needs, *after_interfaces(stage, it, dropped)], 1.5 + size[it] / 3000)
    return [f"{stage} object {name(it)}" for it in labels]


def optimizing_stage(stage, compiler, level, needs, without, given=None, top=TOP, exports=False):
    folder, labels = f"build/stage{stage}", [it for it in crates(top) if it not in without]
    if not given:
        interfaces(stage, compiler, folder, labels, needs, without)
    below = {}
    for it in labels:
        # The same order as in steps.sh, which decides nothing, but so the arguments are the same.
        below[it] = list(dict.fromkeys(d for each in dependencies(it) if each not in without for d in [*below[each], each]))
        ready = needs if given else [*needs, *after_interfaces(stage, it, without)]
        add(f"{stage} bodies {name(it)}", lambda it=it: source_step(compiler, folder, it, "bodies", *(["--export-output", f"{folder}/{name(it)}.rtg"] if exports else []), given=given, without=without), ready, 1.5 + size[it] / 3000)
    for position, it in enumerate(labels):
        seconds = 2 + size[it] / 1500 if does("largest") else 1000 - position
        inputs = [f"{stage} bodies {name(d)}" for d in [*below[it], it]]
        add(f"{stage} object {name(it)}", lambda it=it: object_step(compiler, folder, it, level, below[it], "rtg" if exports else "bodies"), inputs, seconds)
    return [f"{stage} object {name(it)}" for it in labels]


def write_stub(stage=2):
    out = Path("build/stub")
    out.mkdir(parents=True, exist_ok=True)
    (out / "rattle.imports").write_bytes(Path(f"build/stage{stage}/rattle.imports").read_bytes())
    names = re.findall(r"fn (rattle_shim_\w+)\(", Path(f"build/stage{stage}/antt.shims").read_text())
    text = '#![no_main]\n#[link(name = "rattle.imports", kind = "static", modifiers = "+verbatim")]\nunsafe extern "C" {}\n'
    text += "".join(f'#[unsafe(no_mangle)]\npub extern "C" fn {it}() {{ std::process::abort() }}\n' for it in names)
    (out / "main.rs").write_text(text)
    print(f"the stub has {len(names)} functions", flush=True)
    return shell(
        'out=$PWD/build/stub; cd ../antt; rustc $RUSTFLAGS --edition 2024 --crate-name image --crate-type bin --target $musl -Clinker=rust-lld -Lnative="$out" -Clink-arg=--build-id=sha1 -o "$out/image" "$out/main.rs"',
        "stub",
    )()


def plan(seed):
    antt = "build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0"
    add("antt", shell(antt, "antt"), seconds=120, slots=0)
    listing = "build/compiler/backend/abi/tables/listings/src"
    add("listing", shell(f"mkdir -p {listing}; {{ cat compiler/backend/abi/tables/listings/line.rt; antt nf --whole --no-cache compiler/backend/abi/tables/assembly/src/Print.antt text | tr -d '\"'; }} > {listing}/lib.rt", "listing"), ["antt"], 35)
    hashes = "build/compiler/proving/logic-hashes/src"
    add("logic hashes", shell(f"mkdir -p {hashes}; hash_logic | compiler/proving/logic-hashes/quote.sh > {hashes}/lib.rt", "logic-hashes"), [], 5)
    own = "build/compiler/cli/source-hash/src"
    add("source hash", shell(f"mkdir -p {own}; hash_compiler | compiler/cli/source-hash/quote.sh > {own}/lib.rt", "source-hash"), ["listing", "logic hashes"], 5)

    first = [] if does("overlap") else ["source hash"]
    objects = baseline_stage(1, seed, SMALL, first)
    add("1 link", lambda: link_step(seed, "build/stage1", "bootstrap"), objects, 3, after=finish_link("build/stage1", "bootstrap"))

    one, two, three, four = "build/stage1/bootstrap", "build/stage2/rattle", "build/stage3/rattle", "build/stage4/rattle"
    objects = baseline_stage(2, one, TOP, ["1 link"])
    add("2 shims", lambda: source_step(one, "build/stage2", PROVER, "shims", without=dropped), after_interfaces(2, PROVER, dropped), 3)
    add("2 imports", lambda: step(one, "build/stage2", "rattle", "imports", *sorted(str(it) for it in Path("build/stage2").glob("*.object"))), objects, 5)
    add("image", shell("build_image", "optimized-image"), ["2 shims", "2 imports"], 900, slots=0)
    if does("stub"):
        add("stub", write_stub, ["2 shims", "2 imports"], 3)
        image = "build/stub/image"
    else:
        tasks["image"].needs.append("quick image")
        add("quick image", shell("build_image quick", "quick-image"), ["2 shims", "2 imports"], 120, slots=0)
        image = "build/cargo/x86_64-unknown-linux-musl/quick/image"
    small = ["stub" if does("stub") else "quick image"]
    add("2 link", lambda: link_step(one, "build/stage2", "rattle", "--image", image), [*objects, *small], 10, after=finish_link("build/stage2", "rattle"))

    # Stage 3's own bytes count for nothing, only that it compiles as stage 2 does.
    objects = optimizing_stage(3, two, [], ["2 link"], dropped, given="build/stage2" if does("share") else None)
    add("3 link", lambda: link_step(two, "build/stage3", "rattle", "--image", image), objects, 10, after=finish_link("build/stage3", "rattle"))
    # The last two are whole: each reads every source again, and nothing of an earlier stage.
    objects = optimizing_stage(4, three, O3, ["3 link"], set())
    add("4 link", lambda: link_step(three, "build/stage4", "rattle", "--image", image), objects, 2, after=finish_link("build/stage4", "rattle"))
    objects = optimizing_stage(5, four, O3, ["4 link"], set())
    best = "build/cargo/x86_64-unknown-linux-musl/release/image"
    add("4 last link", lambda: link_step(three, "build/stage4", "rattle", "--image", best), [*objects, "image"], 2, after=finish_link("build/stage4", "rattle"))
    add("5 last link", lambda: link_step(four, "build/stage5", "rattle", "--image", best), ["4 last link"], 2, after=finish_link("build/stage5", "rattle"))
    add("compare", lambda: ["bash", "-c", "diff --recursive --brief build/stage4 build/stage5 && install build/stage5/rattle build/rattle"], ["5 last link"], 1)


# ---- Running them

# With build/pin the image's last step has a core of its own, both its threads, and build/alone is there meanwhile.
PIN, ALONE = Path("build/pin"), Path("build/alone")
EVERY = os.sched_getaffinity(0)


def processors():
    """Where the steps may run now."""
    if not (PIN.exists() and ALONE.exists()):
        return EVERY
    first = set()
    for part in Path("/sys/devices/system/cpu/cpu0/topology/thread_siblings_list").read_text().strip().split(","):
        low, _, high = part.partition("-")
        first |= set(range(int(low), int(high or low) + 1))
    return EVERY - first or EVERY


def move(pid, processors):
    """This process and all below it, with all their threads."""
    try:
        for thread in os.listdir(f"/proc/{pid}/task"):
            os.sched_setaffinity(int(thread), processors)
            for child in Path(f"/proc/{pid}/task/{thread}/children").read_text().split():
                move(int(child), processors)
    except OSError:
        pass


def next_end(here):
    """Waits until a step ends, or until the steps may run elsewhere."""
    if not PIN.exists():
        return os.wait4(-1, 0)[:2]
    while True:
        pid, status = os.wait4(-1, os.WNOHANG)[:2]
        if pid:
            return pid, status
        if processors() != here:
            return 0, 0
        time.sleep(0.01)


def start(task):
    LOGS.mkdir(parents=True, exist_ok=True)
    argv, log = task.make(), str(LOGS / task.title.replace(" ", "-"))
    # The image's last step is one thread that all else waits for, so the many small steps make room for it.
    if task.slots or task.title == "antt" and PIN.exists():
        argv = ["nice", "-n", "10", *argv]
    actions = [(os.POSIX_SPAWN_OPEN, 1, log, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644), (os.POSIX_SPAWN_DUP2, 1, 2)]
    return os.posix_spawnp(argv[0], argv, os.environ, file_actions=actions, setpgroup=0)


def run():
    order = {title: position for position, title in enumerate(tasks)}
    for task in tasks.values():
        for it in task.needs:
            tasks[it].users.append(task)
    left = {title: len(task.needs) for title, task in tasks.items()}
    # Each task was added after what it needs, but for the quick image.
    pending, sorted_tasks = dict(left), [t for t in tasks.values() if not t.needs]
    for task in sorted_tasks:
        for it in task.users:
            pending[it.title] -= 1
            if not pending[it.title]:
                sorted_tasks.append(it)
    assert len(sorted_tasks) == len(tasks), "a cycle"
    for task in reversed(sorted_tasks):
        task.priority = task.seconds + max((it.priority for it in task.users), default=0)

    ready, running, used, said = [], {}, 0, set()
    push = lambda task: heapq.heappush(ready, (task.slots > 0, -task.priority, order[task.title], task))
    for task in tasks.values():
        if not task.needs:
            push(task)
    done, began, here = 0, time.time(), EVERY
    while done < len(tasks):
        if here != (here := processors()):
            print(f"  {(time.time() - began) / 60:.2f} min: the steps run on {sorted(here)}", flush=True)
            for pid, task in running.items():
                if task.title != "image":
                    move(pid, here)
        while ready and (ready[0][3].slots == 0 or used < min(JOBS, len(here))):
            task = heapq.heappop(ready)[3]
            stage = task.title.split()[0]
            if (stage.isdigit() or stage in "AF") and stage not in said and "last" not in task.title:
                said.add(stage)
                print(f"Stage {stage}", flush=True)
            pid = start(task)
            running[pid] = task
            if task.slots and here != EVERY:
                move(pid, here)
            used += task.slots
        pid, status = next_end(here)
        if not pid:
            continue
        task = running.pop(pid)
        used -= task.slots
        if status:
            print(f"FAILED: {task.title}\n" + (LOGS / task.title.replace(" ", "-")).read_text(errors="replace")[-3000:], flush=True)
            for other in running:
                os.killpg(other, signal.SIGKILL)
            sys.exit(1)
        if task.after:
            task.after()
        if task.slots == 0 or re.fullmatch(r"\S+( last)? link", task.title) or task.title in ("listing", "source hash", "2 imports", "stub", "two files"):
            print(f"  {(time.time() - began) / 60:.2f} min: {task.title}", flush=True)
        done += 1
        for it in task.users:
            left[it.title] -= 1
            if not left[it.title]:
                push(it)
    print(f"{(time.time() - began) / 60:.2f} minutes, {JOBS} jobs, without: {' '.join(WITHOUT) or 'nothing'}", flush=True)


if __name__ == "__main__" and sys.argv[1] == "--argv":
    plan("build/seed")
    print(shlex.join(tasks[sys.argv[2]].make()[1:]))
elif __name__ == "__main__":
    print(f"{len(dropped)} crates have only proofs", flush=True)
    for stage in range(1, 6):
        Path(f"build/stage{stage}").mkdir(parents=True, exist_ok=True)
    print("Stage 0", flush=True)
    plan(sys.argv[1])
    run()
