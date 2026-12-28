#!/usr/bin/env python3
"""Compiles the 100 libraries with one compiler by its own Bazel rules, and compares two compilers' results.

    compare.py build SIDE CHECKOUT WORK    SIDE is upstream or ours, and CHECKOUT has its compiler in rattle/build/rattle
    compare.py table FOLDER                one table from both results below FOLDER

Each library has its default features and lies in a package of its own, after its dependencies. Every variant has what Cargo would tell
the compiler: features, variables, the conditions of build scripts, and other names of dependencies. "as it is" has nothing else.
"two steps" names edition 2021 for older libraries and has `#![allow(unproved_code)]` at each root.
"without count" also takes the own `count` of each iterator out of utf8_iter.
For each library that builds, a copy with a wrong constant at the end of each source file shows which files the compiler reads.
"""
import collections, json, re, shutil, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools/ci")]
import helped as H
import projects as P
from tests import all_events, lines_of

VARIANTS = {"upstream": ["as it is"], "ours": ["as it is", "two steps", "without count"]}
PLANTED = "\nconst _: u8 = \"planted\";\n"
JOBS = {}


def job(R, n, F, E, memo):
    if n in memo: return memo[n]
    deps, macros = {}, set()
    for p in E.get(n, {}).values():
        if H.library(p)[2]: macros.add(p)
        else: deps[job(R, p, F, E, memo)] = None
    key = (n, tuple(sorted(F[n])), tuple(sorted(deps)))
    JOBS.setdefault(key, dict(id=len(JOBS), name=n, features=sorted(F[n]), deps=sorted(deps), macros=sorted(macros)))
    memo[n] = key
    return key


def closure(key):
    out, todo = [], list(JOBS[key]["deps"])
    while todo:
        k = todo.pop()
        if k not in out: out.append(k); todo += JOBS[k]["deps"]
    return sorted(out, key=lambda k: JOBS[k]["id"])


def label(key, folder="j"): return f"//{folder}{JOBS[key]['id']}:{H.library(JOBS[key]['name'])[0]}"


def write(folder, rule, name, deps, **more):
    words = dict(name=name, proved=False, srcs="GLOB", deps=["@rattle//library/alloc", "@rattle//library/std", *deps], **more)
    text = "".join(f"    {k} = {'glob([\"**\"])' if v == 'GLOB' else v if isinstance(v, bool) else json.dumps(v)},\n" for k, v in words.items())
    (folder / "BUILD.bazel").write_text(f'load("@rattle//bazel:rules.bzl", "{rule}")\n\n{rule}(\n{text})\n', "utf8")


def package(key, module, crates, steps, folder="j"):
    j = JOBS[key]; n = j["name"]
    to = module / f"{folder}{j['id']}"
    H.prepare(n, crates, to, allow=steps)
    for f in list(to.rglob("*")):
        if f.name in ("BUILD", "BUILD.bazel", "WORKSPACE", "WORKSPACE.bazel", "MODULE.bazel", "REPO.bazel"): f.unlink()
    edition = H.edition(n)
    if steps and edition != "2024": edition = "2021"
    write(to, "rattle_library", H.library(n)[0], [label(k) for k in j["deps"]], root=H.library(n)[1], crate_edition=edition, crate_features=j["features"], crate_env=H.env(n), const_eval=True)
    return to


def bazel(module, checkout, work, targets, name):
    """What each target gave: whether it was built, and all that the compiler said of it."""
    events, names, log = work / "events.json", work / "targets", work / f"results/{name}.log"
    events.write_text(""); names.write_text("\n".join(targets), "utf8")
    with log.open("w", encoding="utf8") as file:
        ended = P.bazel(module, file, checkout / "rattle", 100, "build", f"--target_pattern_file={names}", f"--build_event_json_file={events}", f"--disk_cache={work / 'cache'}", stdout=file).returncode
    built, said = set(), collections.defaultdict(list)
    for e in all_events(events):
        if e.get("completed", {}).get("success"): built.add(e["id"]["targetCompleted"]["label"])
        elif (a := e.get("action")) and not a.get("success"): said[e["id"]["actionCompleted"].get("label", "")] += [f"[{a.get('type')}]", *lines_of(a.get("stderr"))]
    # Bazel's own errors, as for an edition that a rule doesn't take.
    lines = log.read_text("utf8", errors="replace").splitlines()
    for t in targets:
        if t not in built and not said[t]: said[t] = [l for l in lines if l.startswith("ERROR") and re.search(re.escape(t[2:].split(":")[0]) + r"[:/]", l)][:5]
    print(name, "Bazel's exit code", ended, len(built & set(targets)), "of", len(targets), flush=True)
    return {t: dict(ok=t in built, said=said[t][:400]) for t in targets}


def programs(roots, module):
    out = {}
    for i, f in enumerate(sorted((HERE / "programs").glob("*.rs"))):
        key, to = roots[f.stem.split("@")[0]], module / f"r{i}"
        (to / "src").mkdir(parents=True)
        shutil.copy(f, to / "src/main.rs")
        write(to, "rattle_binary", "main", [label(key)], crate_edition="2021")
        out[f"//r{i}:main"] = f
    return out


def build(side, checkout, work):
    (work / "results").mkdir(); (work / "data/crates").mkdir(parents=True)
    crates = work / "data/crates"
    subprocess.run([sys.executable, "-I", str(HERE / "get.py"), str(crates)], check=True)
    R, roots, missing = H.resolver(crates), {}, {}
    for n in H.top():
        if H.library(n)[2]: continue
        F, E, miss = R.resolve(n)
        roots[n], missing[n] = job(R, n, F, E, {}), sorted({p for _, p, _ in miss})
    for variant in VARIANTS[side]:
        module = work / variant.replace(" ", "-")
        module.mkdir()
        shutil.copy(checkout / "rattle/tests/outside/MODULE.bazel", module)
        for key in JOBS: package(key, module, crates, variant != "as it is")
        if variant == "without count":
            for f in module.glob("j*/src/*.rs"):
                if f"//{f.parent.parent.name}:utf8_iter" in map(label, JOBS):
                    text, n = re.subn(r"#\[inline\(always\)\]\s*fn count\(self\) -> usize \{[^{}]*\}", "", f.read_text("utf8"))
                    f.write_text(text, "utf8"); print("took out", n, "in", f.name)
        runs = programs(roots, module)
        found = bazel(module, checkout, work, [*map(label, JOBS), *runs], f"{side}-{variant}")
        ran = {}
        for t, f in runs.items():
            if not found[t]["ok"]: ran[f.stem] = dict(built=False, said=found[t]["said"]); continue
            p = subprocess.run([str(module / "bazel-bin" / t[2:].replace(":", "/"))], capture_output=True, text=True, errors="replace", timeout=300)
            want = [l[3:].removeprefix(" ") for l in f.read_text("utf8").splitlines() if l.startswith("//=")]
            ran[f.stem] = dict(built=True, status=p.returncode, out=p.stdout[:20000], as_said=p.stdout.splitlines() == want if want else None)
        good, files = [k for k in JOBS if found[label(k)]["ok"]], {}
        for key in good:
            to, n = package(key, module, crates, variant != "as it is", "p"), 0
            for f in to.rglob("*.rs"):
                if f.is_relative_to((to / H.library(JOBS[key]["name"])[1]).parent): f.write_text(f.read_text("utf8") + PLANTED, "utf8"); n += 1
            files[key] = n
        planted = bazel(module, checkout, work, [label(k, "p") for k in good], f"{side}-{variant}-planted") if good else {}
        out = {}
        for key, j in JOBS.items():
            it = found[label(key)]
            stops = sorted({JOBS[k]["name"] for k in closure(key) if not found[label(k)]["ok"]})
            out[str(j["id"])] = dict(name=j["name"], features=j["features"], edition=H.edition(j["name"]), macros=j["macros"], ok=it["ok"], said=it["said"], stopped_by=stops)
            if it["ok"]:
                said = "\n".join(planted[label(key, "p")]["said"])
                out[str(j["id"])]["read"] = dict(refused=not planted[label(key, "p")]["ok"], files=files[key], named=sorted(set(re.findall(rf"--> \S*?p{j['id']}/(\S+?\.rs):", said))), said=said[:3000])
        top = {n: dict(id=str(JOBS[k]["id"]), missing=missing[n], windows=n in H.WINDOWS) for n, k in roots.items()}
        (work / f"results/{side}-{variant}.json").write_text(json.dumps(dict(top=top, jobs=out, ran=ran), indent=1), "utf8")


def first_error(it):
    if it["stopped_by"]: return "a dependency: " + ", ".join(it["stopped_by"])
    lines = it["said"]
    i = next((i for i, l in enumerate(lines) if l.startswith(("error", "ERROR"))), None)
    return "?" if i is None else " ".join(l.strip() for l in lines[i:i + 2])[:400]


def table(folder):
    columns = [("upstream", "as it is"), ("ours", "as it is"), ("ours", "two steps")]
    d = [json.loads(next(Path(folder).rglob(f"{s}-{v}.json")).read_text("utf8")) for s, v in columns]
    print("LIBRARY | UPSTREAM | OURS | OURS, TWO STEPS | FIRST ERROR WHERE THEY DIFFER"); totals = collections.Counter()
    for c in json.load(open(HERE / "crates.json")):
        n = c["name"]
        if n not in d[0]["top"]: print(n, "| procedural macro, not tried"); totals["procedural macro"] += 1; continue
        its = [x["jobs"][x["top"][n]["id"]] for x in d]
        ok = tuple(i["ok"] for i in its); totals[ok] += 1
        words = "" if len(set(ok)) == 1 else " ## ".join(f"{s}, {v}: {first_error(i)}" for (s, v), i in zip(columns, its) if not i["ok"])
        print(P.printable(f"{n} {c['version']}"), *("yes" if o else "no" for o in ok), P.printable(words).replace("|", "/"), sep=" | ")
    print("(upstream, ours, ours with two steps):", dict(totals))
    print("\nOTHER LIBRARIES BELOW THEM THAT DIFFER")
    for k, a in d[0]["jobs"].items():
        its = [x["jobs"][k] for x in d]
        if len({i["ok"] for i in its}) > 1 and a["name"] not in d[0]["top"]: print(a["name"], [i["ok"] for i in its], P.printable(" ## ".join(first_error(i) for i in its if not i["ok"])))
    print("\nSOURCE FILES THAT THE COMPILER READ, OF ALL")
    for (s, v), x in zip(columns, d):
        for i in x["jobs"].values():
            if i["ok"]: print(f"{s}, {v}: {i['name']} {len(i['read']['named'])} of {i['read']['files']}", "" if i["read"]["refused"] else "NOT REFUSED")
    print("\nPROGRAMS")
    for f in d[0]["ran"]:
        r = [x["ran"][f] for x in d]
        print(f, ["not built" if not i["built"] else f"status {i['status']}, as Rust {i['as_said']}" for i in r], "the same as upstream:", [i.get("out") == r[0].get("out") for i in r[1:]])


if __name__ == "__main__":
    if sys.argv[1] == "build": build(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]))
    else: table(sys.argv[2])
