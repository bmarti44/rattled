#!/usr/bin/env python3
"""Index the questions of a full run, before any compiler or test output exists.

Only the word PASSED or BUILT can cross this boundary. Query includes implicit tools and all select branches.
An input missing from Git needs an explicit producer. A guessed digest for "probably missing" is unsafe.
"""

import ast
import functools
import hashlib
import json
import os
import platform
import re
import resource
import subprocess
import sys
from pathlib import Path

import earlier
import tests

CI = Path(__file__).resolve().parent
ROOT = CI.parents[1]
VERDICT = "rattle/tests/verdict/inputs"
FORMAT = "target-inputs-1"


def digest(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def machine():
    """The hosted image identifies installed tools. Record resource ceilings and the processor class too."""
    cpu = Path("/proc/cpuinfo").read_text().split("\n\n")[0]
    fields = {k.strip(): v.strip() for k, v in (line.split(":", 1) for line in cpu.splitlines() if ":" in line)}
    limits = [resource.getrlimit(getattr(resource, "RLIMIT_" + name)) for name in ("AS", "STACK", "NOFILE", "FSIZE", "CPU")]
    image = [os.environ["ImageOS"], os.environ["ImageVersion"], platform.machine(), platform.release()]  # noqa: SIM112
    if not all(image):
        raise ValueError("unknown runner image")
    return digest(
        image,
        [
            hashlib.sha256(Path(name).read_bytes()).hexdigest()
            for name in ("/bin/bash", "/usr/bin/env", "/usr/bin/tar", "/usr/bin/zstd")
        ],
        fields["model name"],
        sorted(fields["flags"].split()),
        len(os.sched_getaffinity(0)),
        os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"),
        limits,
    )


def tracked():
    data = subprocess.check_output(["git", "ls-tree", "-rz", "HEAD"], cwd=ROOT).decode()
    return {name: meta for meta, name in (line.split("\t", 1) for line in data.split("\0") if line)}


def select(files, roots):
    """Count names as well as content, including additions, removals and mode changes."""
    prefixes = tuple(name + "/" for name in roots)
    return digest({n: v for n, v in files.items() if n in roots or n.startswith(prefixes)})


def semantics(script, functions):
    """Bind the verdict and command, independently of comments or changes to work placement."""
    module = ast.parse((CI / script).read_text(encoding="utf-8"))
    found = {n.name: ast.dump(n) for n in module.body if isinstance(n, ast.FunctionDef) and n.name in functions}
    if found.keys() != set(functions):
        raise ValueError(f"missing result check in {script}")
    return found


def invocation(job):
    """The resolved checkout, job environment and commands. Artifact names, comments and display names are immaterial."""
    text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
    section = re.split(r"^  [a-z-]+:$", text.split(f"\n  {job}:\n", 1)[1], maxsplit=1, flags=re.M)[0]
    return [line.strip() for line in section.splitlines() if line.strip() and not line.lstrip().startswith(("#", "- name:"))]


def settings():
    return digest(
        FORMAT,
        invocation("test"),
        invocation("all-tests"),
        semantics("input_map.py", ["select", "source", "graph", "machine", "tally"]),
        tests.EVERYTHING,
        tests.shared(),
        sorted(tests.AVX512),
        [tests.variants_of(p) for p in tests.VARIANTS_PARTS],
        semantics(
            "tests.py",
            [
                "main",
                "hoped",
                "is_good",
                "results",
                "own_results",
                "counted",
                "gathered",
                "rest",
                "all_variants",
                "lost_shards",
                "unique",
            ],
        ),
        semantics("variant_shards.py", ["wrong_with", "wrong_together", "programs"]),
        semantics("receipts.py", ["checked", "compare", "reports", "faults"]),
        semantics("shares.py", ["compare", "unfiled"]),
        semantics("shared_library.py", ["compare", "settled"]),
        semantics("target_proofs.py", ["compare"]),
    )


def source(files, path):
    """A directory link such as rattle/antt/lib also makes its destination part of the input."""
    trail = []
    while True:
        if path in trail or path.startswith("../") or path.startswith("/"):
            raise ValueError(f"input outside the tree or cyclic link at {path}")
        trail.append(path)
        link = next((p for p in [Path(path), *Path(path).parents] if files.get(str(p), "").startswith("120000 ")), None)
        if link is None:
            if path not in files:
                raise ValueError(f"no tracked source or producer for {path}")
            return digest(trail, files[path])
        trail.append(files[str(link)])
        path = os.path.normpath(link.parent / os.readlink(ROOT / link) / Path(path).relative_to(link))


def graph(rows, targets, files, compiler, antt, options):
    rules, builds, owners = {}, {}, {}
    for row in rows:
        if rule := row.get("rule"):
            name = rule["name"]
            attrs = [a for a in rule.get("attribute", []) if a.get("explicitlySpecified")]
            outputs = rule.get("ruleOutput", [])
            rules[name] = (rule["ruleClass"], digest(attrs, outputs), rule.get("ruleInput", []))
            owners.update({o: name for o in outputs if o != name})
        elif item := row.get("sourceFile"):
            name = item["name"]
            if name.startswith("//") and name.endswith((":BUILD.bazel", ":BUILD")):
                if item.get("packageContainsErrors"):
                    raise ValueError(name)
                builds[name.partition(":")[0]] = [name, *sorted(item.get("subinclude", []))]

    @functools.cache
    def visit(label):
        if label in owners:
            return visit(owners[label])
        if label.lstrip("@").split("//", 1)[0].split("+", 1)[0] == "antt_src":
            return antt
        if not label.startswith("//"):
            return label  # the external module and toolchain locks are in the common input
        if label in ("//:build/rattle", "//:build/rattle.dylib", "//:build/image", "//tests/programs/separate:compiler.path"):
            return compiler
        if label == "//:build/antt":
            return antt
        if label not in rules:
            return source(files, "rattle/" + label[2:].replace(":", "/").lstrip("/"))
        kind, attributes, inputs = rules[label]
        deps = [*builds[label.partition(":")[0]], *inputs]
        return digest(label, kind, attributes, [(d, visit(d)) for d in deps])

    closed = select(files, set((ROOT / VERDICT).read_text(encoding="utf-8").splitlines()))
    result = {}
    for label in sorted(targets):
        kind = rules[label][0]
        extra = closed if VERDICT in (("rattle/" + d[2:].replace(":", "/")) for d in rules[label][2]) else ""
        expected = "PASSED" if kind.endswith("_test") else "BUILT"
        result[label] = [expected, digest(options, label, expected, visit(label), extra)]
    return result


def compute():
    if (tests.RATTLE / "user.bazelrc").exists():
        raise ValueError("unexpected user configuration")
    files = tracked()
    labels = tests.all_targets([])
    rows = tests.query("//...:* + buildfiles(//...)", "--output=streamed_jsonproto", "--order_output=no")
    compiler = digest(
        subprocess.check_output([CI / "compiler-inputs"], cwd=ROOT, text=True).strip(),
        invocation("compiler"),
        invocation("same-compiler"),
    )
    antt = digest(
        subprocess.check_output([CI / "compiler-inputs", "antt"], cwd=ROOT, text=True).strip(), invocation("compile-antt")
    )
    locks = select(
        files,
        {
            "rattle/" + n
            for n in (
                ".bazelrc",
                ".bazelversion",
                "MODULE.bazel",
                "MODULE.bazel.lock",
                "REPO.bazel",
                "WORKSPACE",
                "WORKSPACE.bazel",
                ".bazelignore",
            )
        },
    )
    options = digest(locks, settings())
    targets = graph(map(json.loads, rows), labels, files, compiler, antt, options)
    # A pair that exchanges proofs is one unit for reuse. Keep native fixture trees with their builders.
    jobs = {
        "compiler": compiler,
        "compile-antt": antt,
        "model": select(
            files,
            {
                "x86-model",
                "antt",
                "rattle/reference",
                "rattle/bootstrap",
                "rattle/logic",
                "rattle/bazel",
                "rattle/targets",
                "rattle/compiler",
                "rattle/library",
                "Cargo.toml",
                "tools/ci/measure.py",
                ".cargo",
            },
        ),
        "antt": select(
            files,
            {
                "antt",
                ".cargo",
                "Cargo.toml",
                "tools/ci/antt-gate",
                "tools/ci/make-room",
                "tools/ci/measure.py",
                "tools/ci/ledger.py",
                ".github/workflows/antt.yml",
            },
        ),
        "arm64": digest(
            compiler,
            antt,
            select(
                files,
                {"rattle/targets", "rattle/compiler", "rattle/library", "rattle/logic", "rattle/bazel", "tools/ci/arm64_shares.py"},
            ),
        ),
        "macos-std": digest(
            compiler,
            antt,
            select(
                files,
                {
                    "rattle/bazel",
                    "rattle/library",
                    "rattle/compiler",
                    "rattle/logic",
                    "rattle/targets",
                    "rattle/tests/programs/replace",
                    "rattle/tests/programs/save",
                    "rattle/tests/runner/headers",
                },
            ),
        ),
    }
    if not targets:
        raise ValueError("empty inventory")
    return {"targets": targets, "jobs": {k: digest(k, v, options, invocation(k)) for k, v in jobs.items()}}


def tally(index, results, rest, taken):
    """Every independent target has one outcome. A deferred test must actually have passed in rest."""
    fresh = {label: v["status"] for label, v in results.items() if label.startswith("//")}
    deferred = {k for k, v in fresh.items() if v == tests.NOT_RUN}
    if set(rest) != deferred or any(v["status"] != "PASSED" for v in rest.values()):
        raise ValueError("incomplete AVX-512 results")
    fresh.update(dict.fromkeys(deferred, "PASSED"))
    if fresh.keys() & taken.keys() or fresh.keys() | taken.keys() != index.keys():
        raise ValueError("missing, extra or double-counted labels")
    for k, (expected, key) in index.items():
        if k in fresh:
            if fresh[k] != expected:
                raise ValueError(f"{k} needed {expected}, got {fresh[k]}")
        elif taken[k][1:] != [expected, key]:
            raise ValueError(f"wrong retained result for {k}")
    return len(fresh)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=tests.unique)


def save(path, content):
    Path(path).write_text(json.dumps(content, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def produced(index, folder, rest, parts):
    """Use the class that actually made each result, including all four shares and any AVX-512 retry."""
    classes = {}
    for part in range(1, parts + 1):
        host = read(folder / f"host-{part}.json")
        for label in read(folder / f"results-{part}-of-{parts}.json"):
            if label in index:
                classes.setdefault(label, []).append(host)
    return {
        label: [index[label][0], digest(index[label][1], [machine()] if label in rest else group)]
        for label, group in classes.items()
    }


def verify(folder, listed):
    index = compute()
    if read(listed) != index:
        raise ValueError("independent input maps disagree")
    results, complete = tests.gathered(Path(folder))
    if not complete:
        raise ValueError("missing part or shard")
    rest = Path("results-rest-of-1.json")
    rest = read(rest) if rest.exists() else {}
    n = tally(index["targets"], results, rest, {})
    made = produced(index["targets"], Path(folder), rest, 17)
    if made.keys() != index["targets"].keys():
        raise ValueError("missing classified result")
    hosts = {p.name: read(p) for p in Path(folder).glob("host-*.json")}
    if set(hosts) != {f"host-{i}.json" for i in range(1, 18)}:
        raise ValueError("missing runner classification")
    earlier.tell(
        f"Counted {n} fresh, 0 retained. Map {digest(index)}, made {digest(made)}, {len(set(hosts.values()))} runner classes"
    )


if __name__ == "__main__":
    if sys.argv[1] == "host":
        save(sys.argv[2], machine())
    elif sys.argv[1] == "list":
        save(sys.argv[2], compute())
    else:
        verify(*sys.argv[2:])
