"""TRIAL. compare.py TARGET: this job's targets against those of the jobs before, and which proof steps those had in common."""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "tools/ci"))
import tests

system = sys.argv[1]
old = (HERE / "old.yml").read_text(encoding="utf-8")
new = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
labels = lambda text: re.findall(r"//targets/[\w/.:-]+", re.sub(r"(^|\s)#.*", "", text))
linux, rest = old[old.index("targets=(//targets/cpu/arm64") :].split("tools/ci/measure.py arm64 ", 1)
macos = rest[rest.index("macos=(") : rest.index("measure.py arm64-macos")]
crates = labels(linux if system == "aarch64-linux" else macos)
small = [f"//targets/{system}/verified/..."]
block = new[new.index(f"          - target: {system}\n") :]
joined = labels(block[: re.search(r"\n          - target: |\n    runs-on", block[5:]).start() + 5])
print("before:", len(crates), "patterns and", small, "| now:", len(joined), "patterns", flush=True)

lists = {name: set(tests.all_targets(them)) for name, them in (("crates", crates), ("small", small), ("joined", joined))}
print({name: len(them) for name, them in lists.items()}, "in both before:", len(lists["crates"] & lists["small"]))
before = lists["crates"] | lists["small"]
print("only before:", sorted(before - lists["joined"]), "only now:", sorted(lists["joined"] - before))
got = json.loads((ROOT / "results-1-of-1.json").read_text(encoding="utf-8"))
has = {label for label in got if label.startswith("//")}
bad = [label for label, it in got.items() if not tests.is_good(it)]
print("results:", len(has), "| missing:", sorted(before - has), "| more:", sorted(has - before), "| bad:", bad)
wrong = before != lists["joined"] or before != has or bool(bad)


def actions(them):
    """Each step by its key and its outputs' paths, which have the configuration."""
    wanted = " + ".join(f"deps({label})" for label in sorted(them))
    Path("/tmp/aquery").write_text(f"mnemonic('Rattle.*', {wanted})", encoding="utf-8")
    command = ["bazelisk", "aquery", "--noshow_progress", f"--define=target={system}", "--query_file=/tmp/aquery"]
    command += ["--output=jsonproto", "--include_commandline=false"]
    said = subprocess.run(command, cwd=tests.RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout
    said = json.loads(said)
    part = {it["id"]: it for it in said["pathFragments"]}
    paths = {it["id"]: it["pathFragmentId"] for it in said["artifacts"]}

    def path(number):
        words = []
        while number:
            words.append(part[number]["label"])
            number = part[number].get("parentId")
        return "/".join(reversed(words))

    return {(it["actionKey"], it["mnemonic"], path(paths[it["outputIds"][0]])) for it in said["actions"]}


one, two, both = actions(lists["crates"]), actions(lists["small"]), actions(lists["joined"])
print(f"steps: crates {len(one)}, small {len(two)}, in both by key and output {len(one & two)}, joined {len(both)}")
print("joined has exactly the steps of both:", both == one | two)
by_name = {it[1:] for it in one} & {it[1:] for it in two}
print("in both by name alone:", len(by_name))
sys.exit(wrong or both != one | two)
