# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One generation of fresh answers from green full Tests runs. No forwarded answers."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import answers
import earlier
import kept_proofs
import shared_library
from answers import require

ENV = os.environ
BOOK = "answer-book-v3"
LIMIT = 16_000_000_000
ERRORS = (OSError, ValueError, LookupError, TypeError, subprocess.SubprocessError, zipfile.BadZipFile)


def prover(rev):
    """The actual ABI and AnTT build ID also go into each question. This test saves filling on a changed image."""

    def git(*args, data=None):
        return subprocess.check_output(["git", *args], input=data)

    listed = git("show", f"{rev}:rattle/bootstrap/image/sources").decode()
    paths = [s.split()[0] for s in listed.splitlines() if s.strip() and not s.startswith("#")]
    tree = git("ls-tree", "-r", rev, "--", *paths)
    links = [rev.encode() + b":" + line.split(b"\t")[1] for line in tree.splitlines() if line.startswith(b"120000 ")]
    return hashlib.sha256(tree + git("cat-file", "--batch-check", "--follow-symlinks", data=b"\n".join(links))).hexdigest()


def ordinary(branch):
    return bool(branch) and not branch.lower().startswith(("trial", "release"))


def policy():
    """Recomputed from the last job's own event, checkout and switch."""
    branch = ENV["GITHUB_REF_NAME"]
    if ENV["USE_ANSWERS"] != "on" or ENV["GITHUB_REF_TYPE"] != "branch" or not ordinary(branch):
        return "observe"
    if ENV["GITHUB_EVENT_NAME"] == "schedule":
        return "weekly" if branch == "main" else "observe"
    event = json.loads(Path(ENV["GITHUB_EVENT_PATH"]).read_bytes())
    if (
        ENV["GITHUB_EVENT_NAME"] != "workflow_dispatch"
        or ENV["GITHUB_RUN_ATTEMPT"] != "1"
        or ENV["LARGE"]
        or any(event["inputs"].get(name) for name in ("proof_times", "targets", "checked_by"))
    ):
        return "observe"
    if branch == "main":
        return "fill"
    return "take" if prover("HEAD") == prover("origin/main") else "observe"


REQUIRED = {
    "compiler",
    "compile-antt",
    "same-compiler",
    "macos-std",
    "model",
    "antt / needed",
    "all tests",
    *(f"test ({i})" for i in range(1, 18)),
    *(f"arm64 (aarch64-{system}, {kind} loads)" for system in ("linux", "macos") for kind in ("plain", "ordered")),
}


def eligible(run, comparing=False, *, attempt=None, ancestor=None, consumer=False):
    number, sha = run["id"], run["head_sha"]
    current = int(ENV["GITHUB_RUN_ID"])
    if (
        run["repository_id"] != run["head_repository_id"]
        or (number != current if consumer else number >= current)
        or not ordinary(run["head_branch"])
        or not re.fullmatch("[a-f0-9]{40}", sha)
    ):
        return False
    refs = (ancestor,) if ancestor else ("origin/main", "HEAD")
    if not comparing and not any(subprocess.run(["git", "merge-base", "--is-ancestor", sha, ref]).returncode == 0 for ref in refs):
        return False
    info = json.loads(earlier.get(f"runs/{number}"))
    if not (
        info["id"] == number
        and info["head_sha"] == sha
        and info["head_branch"] == run["head_branch"]
        and info["path"] == ".github/workflows/tests.yml"
        and info["status"] == "completed"
        and (info["run_attempt"] == 1 or (info["event"] == "schedule" and run["head_branch"] == "main"))
        and (attempt is None or (info["run_attempt"] == attempt and info["event"] == "schedule"))
        and info["event"] in ("workflow_dispatch", "schedule")
        and (not consumer or info["event"] == "workflow_dispatch")
        and info["conclusion"] == "success"
    ):
        return False
    jobs = earlier.listing(f"runs/{number}/jobs?per_page=100", "jobs")
    successful = [it["name"] for it in jobs if it["conclusion"] == "success"]
    if not (
        set(successful) >= REQUIRED
        and successful.count("all tests") == 1
        and all(
            it["conclusion"] in ("success", "skipped")
            and (it["name"] != "trial" or it["conclusion"] == "skipped")
            and (it["run_id"], it["run_attempt"], it["head_sha"]) == (number, info["run_attempt"], sha)
            for it in jobs
        )
    ):
        return False
    now = json.loads(earlier.get(f"runs/{number}"))
    return all(now[k] == info[k] for k in ("id", "head_sha", "status", "conclusion", "run_attempt"))


def since(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def artifacts(number):
    found = {}
    for item in earlier.listing(f"runs/{number}/artifacts?per_page=100", "artifacts"):
        name = item["name"]
        if (name != BOOK and not name.startswith("answers-")) or item["expired"]:
            continue
        require(
            name not in found and item["workflow_run"]["id"] == number and re.fullmatch("sha256:[0-9a-f]{64}", item["digest"]),
            "ambiguous or unbound answer artifact",
        )
        found[name] = [item["id"], item["digest"]]
    return found


def read_book(item):
    with tempfile.TemporaryDirectory() as tmp:
        earlier.fetch(item, tmp, "book.json")
        return json.loads(Path(tmp, "book.json").read_bytes())


def stamp(week):
    # A successful retry keeps the same creation time. Never reopen the old attempt's store.
    return f"{week['created_at']}#{week['id']}.{week['run_attempt']}"


def compared(it):
    """The last schedule actually finished its comparison, in this attempt."""
    if it["status"] != "completed" or it["conclusion"] != "success" or it["head_branch"] != "main":
        return False
    number = it["id"]
    items = [entry for entry in earlier.artifacts(BOOK, complete=True) if entry["workflow_run"]["id"] == number]
    if len(items) != 1 or not eligible(items[0]["workflow_run"], attempt=it["run_attempt"]):
        return False
    item = items[0]
    book = read_book(item)
    return (
        book["mode"] == "weekly"
        and book["run"] == number
        and book["sha"] == it["head_sha"]
        and book["ref"] == "refs/heads/main"
        and book["start"] == stamp(it)
        and book["attempt"] == it["run_attempt"]
        and artifacts(number).get(BOOK) == [item["id"], item["digest"]]
    )


def schedules():
    runs = earlier.listing("workflows/tests.yml/runs?event=schedule&per_page=100", "workflow_runs")
    return sorted(runs, key=lambda it: (it["created_at"], it["id"]), reverse=True)


def still_current(start):
    latest = schedules()[0]
    require(
        stamp(latest) == start and latest["status"] == "completed" and latest["conclusion"] == "success",
        "weekly changed during comparison",
    )


def generation(weekly):
    # The last schedule is a barrier, even in flight or after cancellation. Retries still
    # compare against the preceding green store. A missing comparison never opens a store.
    runs = schedules()
    if weekly:
        require(runs and runs[0]["id"] == int(ENV["GITHUB_RUN_ID"]), "missing or superseded weekly run")
        start = stamp(runs.pop(0))
        previous = next((it for it in runs if it["conclusion"] == "success"), None)
        return start, stamp(previous) if previous else ""
    require(
        runs and compared(runs[0]),
        "waiting for a green weekly comparison",
    )
    start = runs[0]["created_at"]
    require(start >= since(7) and shared_library.last_disagreement() < start, "expired or disputed store")
    still_current(stamp(runs[0]))
    return stamp(runs[0]), stamp(runs[0])


def history(since_reset, image, weekly, planning=False):
    """The last job looks again. Rerunning a supplier revokes even its earlier green attempt."""
    allowed, known, offers, seen = {}, {}, {}, set()
    for item in sorted(earlier.artifacts(BOOK, complete=True), key=lambda it: it["id"], reverse=True):
        if item["created_at"] < since_reset.partition("#")[0] or (not weekly and item["created_at"] < since(7)):
            continue
        run = item["workflow_run"]
        if not eligible(run, comparing=weekly):
            continue
        book = read_book(item)
        number = run["id"]
        require(book["run"] == number and book["sha"] == run["head_sha"], "wrong book")
        if book["ref"] != f"refs/heads/{run['head_branch']}":
            continue
        if book["image"] != image or book["start"] != since_reset:
            continue
        if book["mode"] not in ("weekly", "fill", "take") or (
            book["mode"] == "weekly" and not eligible(run, comparing=weekly, attempt=book["attempt"])
        ):
            continue
        if prover(run["head_sha"]) != image:
            continue
        kept = artifacts(number)
        identity = [item["id"], item["digest"]]
        require(kept.get(BOOK) == identity, "replaced answer book")
        for role, fresh in book["fresh"].items():
            pack = book["packs"].get(role)
            if fresh and not weekly and role != "rest":
                require(pack and kept.get("answers-" + role) == pack, "unbound answer pack")
            for key, digest in fresh.items():
                if planning:
                    # A conflict must reach the last job, where the stop notice is uploaded.
                    if known.setdefault(key, digest) != digest:
                        return {}, {}, {}
                else:
                    answers.binding(known, key, digest)
                allowed[number, role, key] = digest
            if not weekly and pack and any((role, key) not in seen for key in fresh):
                seen.update((role, key) for key in fresh)
                offers.setdefault(role, []).append([number, *identity, *pack, index(fresh)])
    return allowed, known, offers


def index(pairs):
    return hashlib.sha256(json.dumps(pairs, sort_keys=True).encode()).hexdigest()


def plan():
    mode = policy()
    result = {"mode": "observe"}
    if mode != "observe":
        try:
            start, _ = generation(mode == "weekly")
            image = prover("HEAD")
            offers = history(start, image, False, planning=True)[2] if mode == "take" else {}
            require(len(json.dumps(offers)) < 90000, "too many suppliers for one plan")
            result = dict(mode=mode, image=image, start=start, offers=offers)
        except ERRORS:
            if mode == "weekly":
                raise
            earlier.tell("No reliable list of answers. Checking everything without a store.")
    shared_library.output("answers", json.dumps(result, separators=(",", ":")))


def unpack(blob, old, source, expected):
    """Read only regular files of the certified names. Rust checks each packet again before using it."""
    pairs, size = {}, 0
    with zipfile.ZipFile(blob) as files:
        for part in files.infolist():
            size += part.file_size
            require(size <= LIMIT and stat.S_IFMT(part.external_attr >> 16) in (0, stat.S_IFREG), "bad answer file")
            key, digest = part.filename.split(".")
            require(re.fullmatch("[a-f0-9]{64}", key) and re.fullmatch("[a-f0-9]{64}", digest) and key not in pairs, key)
            pairs[key] = digest
        require(index(pairs) == expected, "answers differ from their account")
        for key, digest in pairs.items():
            if (old / key).exists():
                continue
            with files.open(f"{key}.{digest}") as src, (old / key).open("xb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            (old / f"{key}.from").write_text(f"{source} {digest}", encoding="ascii")


def start(root, role, choice):
    root.mkdir()
    for directory in ("trace", "verdicts", "new", "old"):
        (root / directory).mkdir()
    mode = choice["mode"]
    (root / "mode").write_text(mode, encoding="ascii")
    if mode != "take":
        return
    # Never use a partially unpacked store. The sandbox can write trace/new, never old.
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        folder = Path(tmp, "staged")
        folder.mkdir()
        for source, _, _, number, digest, expected in choice["offers"].get(role, []):
            try:
                blob = Path(tmp, "answers.zip")
                with blob.open("wb") as dst:
                    path = f"repos/{ENV['GITHUB_REPOSITORY']}/actions/artifacts/{int(number)}/zip"
                    subprocess.run(["gh", "api", path], stdout=dst, check=True, timeout=180)
                require("sha256:" + shared_library.digest(blob) == digest, "wrong artifact digest")
                unpack(blob, folder, source, expected)
            except ERRORS:
                earlier.tell(f"No complete answer pack for {role} from run {source}. Checking afresh.")
                return
        folder.replace(root / "old")


def confirm(used, image, start, ancestor=None):
    """After all downloads, check the immutable identities, then the live jobs of just the actual suppliers."""
    if not used:
        return
    books = {it["id"]: it for it in earlier.artifacts(BOOK, complete=True)}
    sources = {}
    for role, number, book, digest, pack, checksum in used:
        item = books.get(book)
        require(item and item["digest"] == digest and item["workflow_run"]["id"] == number, "withdrawn book")
        if number not in sources:
            sources[number] = item["workflow_run"], artifacts(number)
        run, kept = sources[number]
        require(kept.get(BOOK) == [book, digest] and kept.get(f"answers-{role}") == [pack, checksum], "withdrawn pack")
    for run, _ in sources.values():
        require(prover(run["head_sha"]) == image and eligible(run, ancestor=ancestor), "withdrawn supplier")
    still_current(start)


def at_merge(commit, number, repo):
    """Run only main's code. The consumer's last job bound the hits to these exact books and packs."""
    ENV.update(GITHUB_REPOSITORY=repo, GITHUB_RUN_ID=str(number))
    items = [it for it in earlier.artifacts(BOOK, complete=True) if it["workflow_run"]["id"] == number]
    require(len(items) == 1, "missing or ambiguous consumer book")
    item = items[0]
    run, book = item["workflow_run"], read_book(item)
    require(
        run["head_sha"] == commit == book["sha"]
        and book["run"] == number
        and book["attempt"] == 1
        and book["mode"] == "take"
        and book["ref"] == f"refs/heads/{run['head_branch']}"
        and ordinary(run["head_branch"])
        and run["head_branch"] != "main"
        and book["used"]
        and book["image"] == prover(commit)
        and artifacts(number).get(BOOK) == [item["id"], item["digest"]],
        "wrong consumer book",
    )
    require(generation(False)[0] == book["start"], "obsolete answer store at merge")
    require(eligible(run, ancestor=commit, consumer=True), "withdrawn consumer")
    confirm(book["used"], book["image"], book["start"], commit)


def finish(choice):
    mode = choice["mode"]
    if mode == "take":
        ref = ENV["GITHUB_REF"]
        require(
            ENV["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and ref.startswith("refs/heads/")
            and not re.match(r"refs/heads/(main$|trial|release)", ref, re.I),
            "protected ref policy",
        )
    decided = policy()
    require(mode == decided or (mode == "observe" and decided != "weekly"), "answer policy changed")
    allowed, known = {}, {}
    if mode != "observe":
        start_at, compare_from = generation(mode == "weekly")
        require(choice["start"] == start_at and choice["image"] == prover("HEAD"), "obsolete answer store")
        allowed, known, offers = history(compare_from, choice["image"], mode == "weekly")
        if mode == "take":
            planned = choice["offers"]
            for role, entries in planned.items():
                require(all(row in offers.get(role, []) for row in entries), "unconfirmed or replaced supplier")
            allowed = {k: v for k, v in allowed.items() if any(it[0] == k[0] for it in planned.get(k[1], []))}
    number = int(ENV["GITHUB_RUN_ID"])
    taken = []

    def seal(fresh, used):
        if mode == "observe":
            return
        kept = artifacts(number)
        packs = {role: kept[f"answers-{role}"] for role, entries in fresh.items() if entries and role != "rest"}
        for role, source in sorted(used):
            [offer] = [entry for entry in planned[role] if entry[0] == source]
            taken.append([role, *offer[:-1]])
        require(generation(mode == "weekly") == (start_at, compare_from), "obsolete answer store after audit")
        confirm(taken, choice["image"], start_at)
        book = dict(
            used=taken,
            run=number,
            mode=mode,
            attempt=int(ENV["GITHUB_RUN_ATTEMPT"]),
            ref=ENV["GITHUB_REF"],
            sha=ENV["GITHUB_SHA"],
            start=start_at,
            image=choice["image"],
            fresh=fresh,
            packs=packs,
        )
        Path("book.json").write_text(json.dumps(book), encoding="utf-8")

    answers.audit(Path("accounts"), number, answers.roles(ENV["LARGE"]), mode, allowed, known, seal)
    return bool(taken)


def main(action):
    if action == "plan":
        return plan()
    choice = json.loads(ENV["ANSWER_PLAN"])
    if ENV["GITHUB_RUN_ATTEMPT"] != "1" and ENV["GITHUB_EVENT_NAME"] != "schedule":
        choice = {"mode": "observe"}
    root = Path(ENV["RUNNER_TEMP"]) / "answers"
    if action == "rest":
        # Nothing may have been left for lack of AVX-512. Even then the last job gives its account.
        kept_proofs.marking(kept_proofs.RATTLE)
        return start(root, "rest", dict(mode=choice["mode"], offers={}))
    if action == "finish":
        if root.exists():
            answers.report(root, "rest", choice["mode"])
            Path("questions-rest.json").rename("accounts/questions-rest.json")
        shared_library.output("hits", int(finish(choice)))
        return
    role = ENV["ANSWER_ROLE"]
    if action == "start":
        return start(root, role, choice)
    require(action == "report", action)
    answers.report(root, role, choice["mode"])


if __name__ == "__main__":
    if sys.argv[1] == "merge":
        at_merge(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    else:
        main(*sys.argv[1:])
