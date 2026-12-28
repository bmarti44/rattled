"""ideas.py EARLIER: times other ways to make the stages, one after the other on one machine. Throwaway.

EARLIER is a published compiler: the whole one, at O3, of an earlier commit. Run it in rattle/ of a tree whose compiler lets
`build` take an `--image`, after `listing` is there. Nothing proves here, so each compiler gets an image whose foreign
functions only abort.
"""
import hashlib, os, sys, time
from pathlib import Path

import new
from new import *

times, STUB = [], "build/stub/image"
new.sources = lambda label: []  # the generated sources are there already


def experiment(title, prepare):
    """Runs the tasks that `prepare` adds, and notes the time."""
    new.tasks.clear()
    prepare()
    began = time.time()
    print(f"== {title}", flush=True)
    try:
        new.run()
    except SystemExit:
        times.append((title, None))
        return False
    times.append((title, time.time() - began))
    print(f"TIME {times[-1][1]:.0f} s: {title}", flush=True)
    return True


def fresh(stage):
    folder = Path(f"build/stage{stage}")
    folder.mkdir(parents=True, exist_ok=True)
    return str(folder)


def link(stage, compiler, crate, objects, image=True):
    folder = f"build/stage{stage}"
    add(f"{stage} link", lambda: link_step(compiler, folder, crate, *(["--image", STUB] if image else [])), objects, 5, after=finish_link(folder, crate))


def baseline(stage, compiler, top=TOP):
    fresh(stage)
    link(stage, compiler, name(top), baseline_stage(stage, compiler, top, []), top == TOP)


def optimized(stage, compiler, level=(), without=None, **more):
    fresh(stage)
    top = more.get("top", TOP)
    link(stage, compiler, name(top), optimizing_stage(stage, compiler, list(level), [], dropped if without is None else without, **more), top == TOP)


def in_one(title, compiler, out, *more):
    words = []
    for it in everything:
        if it not in dropped:
            words.append(f"{name(it)}={root(it)}" + "".join("," + name(d) for d in dict.fromkeys(dependencies(it)) if d not in dropped))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    argv = [TRACER, compiler, "build", "--unproved", "--unchecked", "--library-crates", LIBRARY, "--crate-name", "rattle", "--output", out, "--image", STUB, *more, *words]
    add(title, lambda: argv, [], 100)


def with_stub(earlier):
    """The first compiler has an image already, so it can write what the stub needs."""
    fresh("2")
    baseline_stage("2", earlier, TOP, [])
    add("2 shims", lambda: source_step(earlier, "build/stage2", PROVER, "shims", without=dropped), after_interfaces("2", PROVER, dropped), 3)
    objects = [title for title in tasks if title.startswith("2 object")]
    add("2 imports", lambda: step(earlier, "build/stage2", "rattle", "imports", *sorted(str(it) for it in Path("build/stage2").glob("*.object"))), objects, 5)
    # Only this crate has foreign functions, so its object alone may give the same file.
    Path("build/alone").mkdir(exist_ok=True)
    add("2 imports of antt alone", lambda: step(earlier, "build/alone", "rattle", "imports", "build/stage2/antt.object"), ["2 object antt"], 5)
    add("stub", new.write_stub, ["2 shims", "2 imports", "2 imports of antt alone"], 3)
    add("2 link", lambda: link_step(earlier, "build/stage2", "rattle", "--image", STUB), [*objects, "stub"], 5, after=finish_link("build/stage2", "rattle"))


def say(path):
    if not Path(path).exists():
        print(f"  MISSING: {path}", flush=True)
        return
    data = Path(path).read_bytes()
    print(f"  {hashlib.sha256(data).hexdigest()} {len(data)} {path}", flush=True)


earlier = sys.argv[1]
print(f"{len(dropped)} crates have only proofs", flush=True)
say(earlier)

experiment("stage 2, by the earlier whole compiler", lambda: with_stub(earlier))
print("  the imports of all crates are those of the crate antt alone:", Path("build/alone/rattle.imports").read_bytes() == Path("build/stage2/rattle.imports").read_bytes(), flush=True)
SLOW, FAST = "build/stage2/rattle", "build/stageR/rattle"
say(SLOW)

# The control: what stage 5 does today, with every crate.
experiment("O3, by the earlier whole compiler", lambda: optimized("R", earlier, O3, set()))
say(FAST)

# From a whole compiler as the seed, there is one build for speed, and then two that have to be equal.
experiment("a dev build in one process, by an O3 compiler", lambda: in_one("one dev", FAST, "build/one/dev"))
say("build/one/dev")
experiment("a dev build in steps, by an O3 compiler", lambda: optimized("D", FAST))
say("build/stageD/rattle")
experiment("O3, by the dev build of one process", lambda: optimized("B", "build/one/dev", O3, set()))
say("build/stageB/rattle")

# Stage 3, by a compiler that is baseline code, as it is after a small seed.
experiment("stage 3 in one process, by baseline code", lambda: in_one("slow dev", SLOW, "build/one/slow-dev"))
say("build/one/slow-dev")
experiment("stage 3 in steps with the interfaces of stage 2, by baseline code", lambda: optimized("T", SLOW, given="build/stage2"))
say("build/stageT/rattle")
experiment("the same, and objects read what bodies export", lambda: optimized("X", SLOW, given="build/stage2", exports=True))
say("build/stageX/rattle")

# Stage 2, by a small compiler that is baseline code, and by one at O3.
experiment("the small compiler as baseline code, by an O3 compiler", lambda: baseline("small", FAST, SMALL))
say("build/stagesmall/bootstrap")
experiment("stage 2 in steps, by the small compiler as baseline code", lambda: baseline("S", "build/stagesmall/bootstrap"))
experiment("stage 2 in one process, by baseline code", lambda: in_one("slow baseline", SLOW, "build/one/slow-baseline", "--baseline"))
say("build/one/slow-baseline")
experiment("the small compiler at O3", lambda: optimized("O", FAST, O3, set(), top=SMALL))
say("build/stageO/bootstrap")
experiment("stage 2 in steps, by the small compiler at O3", lambda: baseline("Q", "build/stageO/bootstrap"))
say("build/stageQ/rattle")
experiment("O3 again, by the earlier whole compiler, as a second control", lambda: optimized("R2", earlier, O3, set()))
say("build/stageR2/rattle")

print("\n| what | seconds |\n|---|---|")
for title, seconds in times:
    print(f"| {title} | {'FAILED' if seconds is None else f'{seconds:.0f}'} |")
