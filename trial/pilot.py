#!/usr/bin/env python3
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One compiler, two independent source changes, four uncached measurements."""
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import audit  # noqa: E402

BASE = "cccbba4b3e6e88d145f5d011c28282d1bad9674b"
SIMPLE, X64 = audit.TARGETS
PROOFS, BACKEND = ["rattle/" + label[2:].split(":")[0] + "/proofs/" for label in audit.TARGETS]
ROOT = BACKEND + "Lib.antt"
TRIGGER = PROOFS + "Answers/Ssa.antt"
INVALID = "ssa-build-propose-requires known = known"
VALID = INVALID.removesuffix("known") + "grind usual"
PATCH = "2760c1d00cca8d12c23785d1249a72862551d87d1fc57e6545b9b75769a6437f"
REJECT = "66d03f0149e5615dc57abaf75b155954c61f5784b5ab05deefcc2929c86b093e"
MARKER = "0964b0cfc0a71cbffdf116c1d87049c42a072ad1e6a478213c3e21871582cbc1"
QUAL_BASE = "6bf6f1ce7cfebc87d79baa7ac499e54174dc9f5b"
MANIFEST = "bf292f58ea4776e310f78ff4a6f79d7d5a95dc46ee8497dc58070d06c9549c4b"
CHECKER = "3f8c1130d0f9914df80f275383e0061ee46925580ae858048069e03e20f050e2"
REVIEWED = {
    ROOT: "4937036bf13bd7829644d7fa3e84dd4e70f53d43",
    "rattle/compiler/proving/derivation/README.md": "66b7be2dd9e1aba37d3c90c586cd831bcc48eeae",
    "rattle/compiler/proving/prover/src/generated/answers.rt": "c113162a4a07f00117592429c9859401d574767f",
    "rattle/compiler/proving/prover/src/generated/tactics.rt": "57f004106d2be1bba5dfc30b7223bec608755207",
    "rattle/tests/prover/advice.sh": "2a347d96fdc2e597a775148bc70962b766e790ca",
    "rattle/tests/prover/authors_files.sh": "ba736a7e9207f4feccdfffc5278e71414a55c9d8",
}
ORDER_ENV = "--test_env=RATTLED_ORDER_IDENTITY=1"
COMMON = [
    "--keep_going", "--jobs=4", "--define=checked=off", "--define=proof_times=off",
    "--repo_contents_cache=", "--disk_cache=", "--remote_cache=", "--remote_executor=",
    "--lockfile_mode=error", "--incompatible_strict_action_env",
    "--sandbox_default_allow_network=false", "--@rules_rust//rust/toolchain/channel=nightly",
    "--//bazel:rattle=//:bootstrapped", "--noshow_loading_progress", "--noshow_progress",
    "--color=no", "--curses=no", "--experimental_ui_max_stdouterr_bytes=33554432",
]
TEST_FLAGS = ["--nocache_test_results", "--runs_per_test=1", "--flaky_test_attempts=1",
              "--test_timeout=600,1800,10800,14400", "--test_output=errors"]


def git(*args):
    return subprocess.check_output(["git", *args])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(a, b, prefix):
    pieces = []
    for path in sorted(a):
        if path.startswith(prefix) and a[path] != b[path]:
            pieces.append(f"diff --git a/{path} b/{path}\n")
            pieces.extend(difflib.unified_diff(a[path].decode().splitlines(True), b[path].decode().splitlines(True),
                                               "a/" + path, "b/" + path))
    return digest("".join(pieces).encode())


def variants(old, new):
    audit.need(len(old) == 39 and old.keys() == new.keys() and ROOT in old and TRIGGER in old, "wrong proof set")
    audit.need(all((p == ROOT or p.startswith(PROOFS + "Answers/")) and p.endswith(".antt") and old[p] != new[p]
                   for p in old), "wrong proof changes")
    audit.need(canonical(old, new, PROOFS) == PATCH and canonical(old, new, BACKEND) == MARKER, "unreviewed edits")
    # The pre-existing combined-negative.patch changes exactly one answer. Restore the old x64 root in the gap.
    valid = (VALID + "\n").encode()
    audit.need(new[TRIGGER].count(valid) == 1, "ambiguous refusal")
    bad = dict(new)
    bad[ROOT] = old[ROOT]
    bad[TRIGGER] = new[TRIGGER].replace(valid, (INVALID + "\n").encode())
    audit.need(canonical(old, bad, PROOFS) == REJECT, "wrong negative control")
    return {"A": old, "B": new, "N": bad}


def reviewed_inputs(parent):
    """The identity check applies only to the reviewed six-file change on its own baseline."""
    audit.need(audit.file_hash(HERE/"qualification.json") == MANIFEST and audit.file_hash(HERE/"check_identity.py") == CHECKER,
               "qualification tooling changed")
    manifest = audit.read(HERE/"qualification.json")
    git("merge-base", "--is-ancestor", QUAL_BASE, parent)
    tree = git("rev-parse", QUAL_BASE+"^{tree}").decode().strip()
    audit.need(manifest["base"] == QUAL_BASE and tree == manifest["tree"] and manifest["inputs"].keys() == REVIEWED.keys(),
               "wrong qualification source set")
    edits = git("diff", "--no-renames", "--name-only", QUAL_BASE, parent, "--", ".cargo", "antt", "rattle", "x86-model")
    audit.need(edits.decode().splitlines() == sorted(REVIEWED), "candidate differs from reviewed source set")
    entries = git("ls-tree", parent, "--", *sorted(REVIEWED)).decode().splitlines()
    expected = []
    for path, blob in sorted(REVIEWED.items()):
        mode = "100755" if path.endswith(".sh") else "100644"
        expected.append(f"{mode} blob {blob}\t{path}")
        audit.need(digest(git("show", parent+":"+path)) == manifest["inputs"][path]["candidate_sha256"],
                   ("unreviewed candidate bytes", path))
    audit.need(entries == expected, "unreviewed candidate blob or file mode")


def sources(parent):
    reviewed_inputs(parent)
    git("merge-base", "--is-ancestor", BASE, parent)
    paths = git("diff", "--no-renames", "--name-only", BASE, parent, "--", PROOFS, BACKEND).decode().splitlines()
    audit.need(len(paths) == 39, "unexpected edits, including possible drift in the three x64 answers")
    git("diff", "--exit-code", "--quiet", BASE, parent, "--", "tools/ci/get-compiler",
        "tools/ci/compiler-inputs", "tools/ci/earlier.py", "rattle/bazel/proofs.bzl", "rattle/bazel/checked.bzl")
    return variants(*[{p: git("show", rev + ":" + p) for p in paths} for rev in (BASE, parent)])


def match(state, arms):
    actual = git("diff", "--no-renames", "--name-only", "HEAD", "--").decode().splitlines()
    expected = sorted(p for p, value in arms[state].items() if value != arms["B"][p])
    audit.need(sorted(actual) == expected, "source changes outside selected state")
    audit.need(not git("ls-files", "--others", "--", PROOFS, BACKEND), "untracked proof source")
    for path, content in arms[state].items():
        file = Path(path)
        audit.need(file.absolute() == file.resolve(strict=True) and file.read_bytes() == content, "source mismatch " + path)
    return {p: digest(data) for p, data in arms[state].items()}


def select(state, arms):
    for path, data in arms[state].items():
        file = Path(path)
        audit.need(file.absolute() == file.resolve(strict=True), "linked file")
        if file.read_bytes() != data:
            file.write_bytes(data)
    return match(state, arms)


def check_rejection(log, bad):
    text = bad[TRIGGER].decode().splitlines()
    line = text.index(INVALID) + 1
    column = INVALID.rindex("known") + 1
    where = f"proofs/Answers/Ssa.antt:{line}:{column}"
    audit.need(len(re.findall(r"(?m)^error:", log)) == 1 and re.search(r"(?m)^ +--> (?:[^\n]*/)?"+re.escape(where)+r"$", log)
               and f"{line} | {INVALID}\n" in log and "expected type " in log and "but this has type " in log
               and re.search(r"(?m)^found 1 error$", log)
               and not re.search(r"compiler bug|panicked at|another build of antt", log, re.I),
               "wrong rejection diagnostic")
    return {"location": where, "rejected_patch": REJECT, "diagnostic_sha256": digest(log.encode())}


def compiler_receipt(parent):
    """Read the compiler built by acquisition before any test runs."""
    compiler = audit.file_hash(Path("rattle/build/stage3/rattle"))
    audit.need(compiler == audit.file_hash(Path("rattle/build/rattle")), "stage 3 compiler mismatch")
    return dict(base=QUAL_BASE, parent=parent, manifest_sha256=MANIFEST, reviewed_blobs=REVIEWED,
                checker_sha256=CHECKER, compiler_sha256=compiler)


def verify_identity(out, parent):
    evidence = audit.identity_evidence(out)
    audit.need(audit.read(out/"compiler.json") == compiler_receipt(parent), "compiler receipt changed")
    audit.need(audit.file_hash(out/"qualification.json") == MANIFEST and audit.file_hash(HERE/"check_identity.py") == CHECKER,
               "identity checker drift")
    folder = out/"identity"
    result = subprocess.run([sys.executable, "-ISB", HERE/"check_identity.py", out/"compiler.json",
                             *audit.log_paths(folder).values()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    (folder/"verification.txt").write_bytes(result.stdout)
    audit.need(result.returncode == 0 and evidence["compiler_sha256"].encode() in result.stdout, "return order verification failed")


def run(work, arms, parent):
    out = Path("times").resolve()
    base = work / "base"
    common = list(COMMON)
    if Path("rattle/build/antt").exists():
        common.append("--//bazel:antt=//:build/antt")
    bazel = ["bazelisk", "--ignore_all_rc_files", "--batch", f"--output_base={base}"]
    receipt = audit.read(out/"compiler.json")
    audit.need(receipt == compiler_receipt(parent), "candidate compiler receipt mismatch")
    compiler = receipt["compiler_sha256"]
    audit.need(not base.exists(), "output base must be fresh")
    audit.write(out / "sources.json", {s: {p: digest(v) for p, v in changes.items()} for s, changes in arms.items()})
    audit.write(out / "flags.json", {"bazel": bazel, "common": common, "test": TEST_FLAGS, "identity_only": ORDER_ENV})
    stages = [
        ("identity", "B", audit.IDENTITY),
        ("controls", "B", audit.CONTROLS), ("warm", "B", [t+".tests" for t in audit.TARGETS]),
        ("A1", "A", audit.TARGETS), ("B1", "B", audit.TARGETS), ("reject", "N", [SIMPLE]),
        ("B2", "B", audit.TARGETS), ("normal", "B", audit.NORMAL), ("A2", "A", audit.TARGETS),
    ]
    try:
        for tag, state, targets in stages:
            print(tag, state, " ".join(targets), flush=True)
            folder = out / tag
            folder.mkdir()
            audit.write(folder / "sources.json", select(state, arms))
            measured = tag in audit.ORDER
            testing = tag in audit.TESTS
            reject = tag == "reject"
            if measured or reject:
                audit.evict(base, work / ("retired-" + tag), targets)
            command = ["/usr/bin/time", "-o", str(folder / "build.time"), "-f", "%e,%U,%S,%M,%x",
                       *bazel, "test" if testing else "build", *common, "--profile=" + str(folder / "profile.gz")]
            events = work / (tag + ".events")
            if testing:
                command.extend([*TEST_FLAGS, "--build_event_json_file=" + str(events)])
                if tag == "identity":
                    command.append(ORDER_ENV)
            else:
                command.append("--output_groups=" + ("crate_theorem" if reject else "own_proofs"))
            log = work / (tag + ".log")
            with log.open("xb") as stream:
                code = audit.invoke([*command, *targets], stream, folder if measured else None)
            text = log.read_text(errors="replace")
            if code != int(reject):
                print("\n".join(text.splitlines()[-25:]), file=sys.stderr)
            if testing:
                with events.open() as opened:
                    results = [e for e in map(json.loads, opened) if "testSummary" in e or "testResult" in e]
                audit.write(folder / "tests.json", results)
                if tag == "identity":
                    audit.retain_logs(folder, results, audit.output(base))
                else:
                    audit.controls(results, targets)
            audit.need(code == int(reject), (tag, "unexpected exit", code))
            match(state, arms)
            bin_dir = audit.output(base)
            for path in (bin_dir / "rattle", Path("rattle/build/rattle")):
                audit.need(audit.file_hash(path) == compiler, "wrong compiler")
            audit.untraced(text)
            if testing:
                if tag == "identity":
                    verify_identity(out, parent)
                if tag == "normal":
                    outputs = audit.outputs(bin_dir)
                    audit.write(folder / "outputs.json", outputs)
                    audit.need(outputs == audit.read(out / "B2" / "outputs.json"), "normal test used other proofs")
            elif reject:
                audit.need(not (bin_dir / (audit.stem(SIMPLE)+".theorem")).exists(), "invalid proof published")
                audit.fresh(audit.events(folder), "theorem", SIMPLE)
                (folder / "diagnostic.log").write_text(text)
                audit.write(folder / "refusal.json", check_rejection(text, arms[state]))
            elif measured:
                audit.write(folder / "outputs.json", audit.outputs(bin_dir))
                print(json.dumps(audit.metrics(folder), sort_keys=True), flush=True)
            else:
                audit.warm(audit.events(folder))
            audit.usage(folder / "build.time", reject)
    finally:
        select("B", arms)


def main():
    parent = (HERE / "parent").read_text().strip()
    out = Path("times")
    if sys.argv[1:] == ["receipt"]:
        reviewed_inputs(parent)
        audit.write(out/"compiler.json", compiler_receipt(parent))
        (out/"qualification.json").write_bytes((HERE/"qualification.json").read_bytes())
        return
    if sys.argv[1:] == ["report"]:
        arms = sources(parent)
        verify_identity(out, parent)
        result = audit.report(out, PATCH, MARKER, REJECT)
        expected = {s: {p: digest(v) for p, v in changes.items()} for s, changes in arms.items()}
        audit.need(audit.read(out / "sources.json") == expected, "missing proof source hashes")
        diagnostic = (out / "reject" / "diagnostic.log").read_text()
        audit.need(check_rejection(diagnostic, arms["N"]) == audit.read(out / "reject" / "refusal.json"), "refusal changed")
        result["inputs"] = (out / "inputs").read_text().splitlines()
        result["compiler_sha256"] = audit.file_hash(Path("rattle/build/rattle"))
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
        return
    arms = sources(parent)
    match("B", arms)
    if sys.argv[1:] == ["check"]:
        return
    audit.need(len(sys.argv) == 3 and sys.argv[1] == "run" and os.environ.get("GITHUB_REPOSITORY") == "bmarti44/rattled"
               and os.environ.get("GITHUB_ACTIONS") == "true", "disposable runner of this repository only")
    run(Path(sys.argv[2]), arms, parent)


if __name__ == "__main__":
    main()
