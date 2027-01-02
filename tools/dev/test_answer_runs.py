# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Planted faults in selection, delivery, expiry and the last job of Tests."""

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from contexts import enter, inside

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import answer_runs as runs  # noqa: E402

Q, A, OTHER = "a" * 64, "b" * 64, "c" * 64
ENV = {
    "GITHUB_RUN_ID": "77",
    "GITHUB_RUN_ATTEMPT": "1",
    "GITHUB_REPOSITORY": "example/project",
    "GITHUB_EVENT_NAME": "workflow_dispatch",
    "GITHUB_REF_TYPE": "branch",
    "GITHUB_REF_NAME": "next",
    "GITHUB_REF": "refs/heads/next",
    "GITHUB_SHA": "d" * 40,
    "USE_ANSWERS": "on",
    "LARGE": "",
    "GITHUB_EVENT_PATH": "event.json",
}
SOURCE = dict(id=42, head_sha="a" * 40, head_branch="previous", repository_id=1, head_repository_id=1)
INFO = dict(
    SOURCE, status="completed", path=".github/workflows/tests.yml", run_attempt=1, event="workflow_dispatch", conclusion="success"
)
JOBS = [
    dict(name=name, conclusion="skipped" if name == "trial" else "success", run_id=42, run_attempt=1, head_sha=SOURCE["head_sha"])
    for name in ["all tests", "trial", *sorted(runs.REQUIRED - {"all tests"})]
]


def artifact(number, name, digest=OTHER, source=SOURCE):
    return dict(id=number, name=name, digest="sha256:" + digest, expired=False, workflow_run=source, created_at="yesterday")


class Policies(unittest.TestCase):
    def setUp(self):
        enter(self, mock.patch.dict(os.environ, ENV))
        enter(self, inside(enter(self, tempfile.TemporaryDirectory())))
        Path("event.json").write_text('{"inputs":{}}', encoding="utf-8")
        self.prover = enter(self, mock.patch.object(runs, "prover", return_value="same"))
        self.tell = enter(self, mock.patch.object(runs.earlier, "tell"))
        self.info = enter(self, mock.patch.object(runs.earlier, "get", return_value=json.dumps(INFO)))
        self.listing = enter(self, mock.patch.object(runs.earlier, "listing", return_value=JOBS))
        self.git = enter(self, mock.patch.object(subprocess, "run", return_value=mock.Mock(returncode=0)))

    def test_only_an_ordinary_dispatch_can_take(self):
        self.assertEqual(runs.policy(), "take")
        for field, value in [
            ("GITHUB_REF_NAME", "trial/one"),
            ("GITHUB_REF_NAME", "release/one"),
            ("GITHUB_REF_TYPE", "tag"),
            ("GITHUB_EVENT_NAME", "schedule"),
            ("GITHUB_RUN_ATTEMPT", "2"),
            ("USE_ANSWERS", ""),
            ("LARGE", "yes"),
        ]:
            with self.subTest(field=field), mock.patch.dict(os.environ, {field: value}):
                self.assertEqual(runs.policy(), "observe")
                with self.assertRaisesRegex(ValueError, "policy"):
                    runs.finish({"mode": "take"})
        with mock.patch.dict(os.environ, GITHUB_REF_NAME="main"):
            self.assertEqual(runs.policy(), "fill")
            with self.assertRaisesRegex(ValueError, "policy"):
                runs.finish({"mode": "take"})
            with mock.patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"):
                self.assertEqual(runs.policy(), "weekly")
                for bypass in ["take", "fill", "observe"]:
                    with self.assertRaisesRegex(ValueError, "policy"):
                        runs.finish({"mode": bypass})

    def test_changed_prover_neither_takes_nor_fills(self):
        self.prover.side_effect = lambda rev: rev
        with mock.patch.object(runs.shared_library, "output") as output:
            runs.plan()
            self.assertEqual(json.loads(output.call_args[0][1]), {"mode": "observe"})
        self.listing.assert_not_called()

    def test_the_commit_can_have_reached_either_main_or_this_branch(self):
        for yes in ["HEAD", "origin/main", "neither"]:
            self.git.side_effect = lambda args, yes=yes: mock.Mock(returncode=int(args[-1] != yes))
            self.assertEqual(runs.eligible(SOURCE), yes != "neither")

    def test_red_or_rerun_or_other_supplier(self):
        self.assertTrue(runs.eligible(SOURCE))
        for diff in [dict(id=77), dict(head_branch="trial/one"), dict(head_branch="release-one"), dict(head_repository_id=5)]:
            self.assertFalse(runs.eligible(dict(SOURCE, **diff)))
        for field, value in [
            ("path", ".github/workflows/release.yml"),
            ("run_attempt", 2),
            ("conclusion", "failure"),
            ("head_sha", "c" * 40),
            ("event", "pull_request"),
        ]:
            self.info.return_value = json.dumps(dict(INFO, **{field: value}))
            self.assertFalse(runs.eligible(SOURCE))
        self.info.return_value = json.dumps(INFO)
        for wrong in [[], [dict(JOBS[0], conclusion="skipped")], [JOBS[0], dict(JOBS[1], conclusion="success")]]:
            self.listing.return_value = wrong
            self.assertFalse(runs.eligible(SOURCE))

    def test_failed_or_cancelled_weeklies_suspend_even_after_several_weeks(self):
        first = dict(run_attempt=1, id=41, created_at="w1", status="completed", conclusion="success")
        weeks = [
            first,
            dict(first, id=50, created_at="w2", conclusion="failure"),
            dict(first, id=55, created_at="w3", conclusion="cancelled"),
        ]
        self.listing.return_value = weeks
        with (
            mock.patch.object(runs.shared_library, "last_disagreement", return_value=""),
            mock.patch.object(runs, "compared", side_effect=lambda it: it["conclusion"] == "success"),
            mock.patch.object(runs, "since", return_value="w0"),
        ):
            with self.assertRaisesRegex(ValueError, "weekly"):
                runs.generation(False)
            for status in ["failure", "cancelled", None]:
                self.listing.return_value = [*weeks, dict(first, id=77, created_at="w4", conclusion=status)]
                with self.assertRaisesRegex(ValueError, "weekly"):
                    runs.generation(False)
                self.assertEqual(runs.generation(True), ("w4#77.1", "w1#41.1"))
            self.listing.return_value = [dict(first, id=77, created_at="w4")]
            self.assertEqual(runs.generation(False), ("w4#77.1", "w4#77.1"))
            with (
                mock.patch.object(runs.shared_library, "last_disagreement", return_value="w5"),
                self.assertRaisesRegex(ValueError, "disputed"),
            ):
                runs.generation(False)

    def test_a_weekly_retry_during_the_last_comparison_closes_the_store(self):
        week = dict(id=41, created_at="w1", status="completed", conclusion="success", run_attempt=1)
        self.listing.side_effect = [[week], [dict(week, run_attempt=2)]]
        with (
            mock.patch.object(runs.shared_library, "last_disagreement", return_value=""),
            mock.patch.object(runs, "compared", return_value=True),
            mock.patch.object(runs, "since", return_value="w0"),
            self.assertRaisesRegex(ValueError, "weekly changed"),
        ):
            runs.generation(False)

    def test_a_week_needs_the_current_attempts_book_and_green_jobs(self):
        self.store()
        self.info.return_value = json.dumps(dict(INFO, head_branch="main", event="schedule"))
        self.item["workflow_run"] = dict(SOURCE, head_branch="main")
        self.book.update(mode="weekly", ref="refs/heads/main", start="w1#42.1")
        week = dict(INFO, head_branch="main", created_at="w1")
        self.assertTrue(runs.compared(week))
        for what in [dict(mode="take"), dict(attempt=2), dict(start="w0")]:
            with mock.patch.dict(self.book, what):
                self.assertFalse(runs.compared(week))
        with mock.patch.dict(JOBS[-1], conclusion="cancelled"):
            self.assertFalse(runs.compared(week))

    def test_event_input_and_retry(self):
        Path("event.json").write_text('{"inputs":{"proof_times":"on"}}', encoding="utf-8")
        self.assertEqual(runs.policy(), "observe")
        with mock.patch.dict(os.environ, GITHUB_EVENT_NAME="schedule", GITHUB_REF_NAME="main", GITHUB_RUN_ATTEMPT="2"):
            self.assertEqual(runs.policy(), "weekly")

    def test_last_guard_does_not_trust_the_planner(self):
        with mock.patch.object(runs, "policy", return_value="take"):
            for ref in ["refs/heads/main", "refs/tags/tag", "refs/heads/release/one", "refs/heads/trial/a"]:
                with mock.patch.dict(os.environ, GITHUB_REF=ref), self.assertRaisesRegex(ValueError, "protected"):
                    runs.finish({"mode": "take"})

    def test_bad_required_jobs(self):
        for extra in [
            dict(conclusion="cancelled"),
            dict(conclusion="failure"),
            dict(conclusion="skipped"),
            dict(run_id=71),
            dict(head_sha="f" * 40),
            dict(run_attempt=2),
        ]:
            self.listing.return_value = [*JOBS[:-1], dict(JOBS[-1], **extra)]
            with self.subTest(extra=extra):
                self.assertFalse(runs.eligible(SOURCE))
        self.listing.return_value = JOBS
        self.info.side_effect = [json.dumps(INFO), json.dumps(dict(INFO, conclusion="cancelled"))]
        self.assertFalse(runs.eligible(SOURCE))

    def store(self):
        self.book = dict(
            run=42, mode="fill", attempt=1, start="w1", image="same", fresh={"1": {Q: A}}, packs={"1": [54, "sha256:" + OTHER]}
        )
        self.book.update(sha=SOURCE["head_sha"], ref="refs/heads/previous")
        self.item = artifact(56, runs.BOOK, A)
        self.pack = artifact(54, "answers-1")
        self.kept = [self.item, self.pack]
        self.listing.side_effect = lambda path, field: (
            JOBS if field == "jobs" else (self.kept if "runs/42/" in path else [artifact(81, "answers-1", A, dict(SOURCE, id=77))])
        )
        enter(self, mock.patch.object(runs.earlier, "artifacts", return_value=[self.item]))
        self.planned = {"1": [[42, 56, "sha256:" + A, 54, "sha256:" + OTHER, runs.index({Q: A})]]}

        def fetch(item, folder, name):
            Path(folder, name).write_text(json.dumps(self.book), encoding="utf-8")

        enter(self, mock.patch.object(runs.earlier, "fetch", side_effect=fetch))

    def test_no_answer_before_this_week_or_from_another_image(self):
        self.store()
        self.assertIn((42, "1", Q), runs.history("w1", "same", False)[0])
        for field, value in [("start", "w0"), ("image", "old"), ("ref", "refs/tags/previous")]:
            with mock.patch.dict(self.book, {field: value}):
                self.assertEqual(runs.history("w1", "same", False), ({}, {}, {}))
        with mock.patch.object(runs, "since", return_value="z"):
            self.assertEqual(runs.history("w1", "same", False), ({}, {}, {}))

    def audit(self, mode, answer, source, generations=None):
        identity = ["abcdefgh", "bazel-out/k8-opt/bin", "a.theorem"]
        outputs = [identity[1] + "/" + identity[2]]
        step = [*identity, "1", [] if source else ["0"], [[Q, answer, source]]]
        report = dict(
            role="1", mode=mode, run=77, actions=[step], receipts=[[*identity, "made", outputs]], outputs=outputs, errors=[]
        )
        Path("accounts").mkdir(exist_ok=True)
        Path("accounts/questions-1.json").write_text(json.dumps(report), encoding="utf-8")
        with (
            mock.patch.object(runs.answers, "roles", return_value={"1"}),
            mock.patch.object(runs, "still_current"),
            mock.patch.object(runs, "generation", side_effect=generations, return_value=("w2" if mode == "weekly" else "w1", "w1")),
        ):
            runs.finish(dict(mode=mode, offers=self.planned, start="w2" if mode == "weekly" else "w1", image="same"))

    def test_supplier_reruns_during_artifact_lookup(self):
        self.store()
        listing = self.listing.side_effect

        def revoke(path, field):
            result = listing(path, field)
            if field == "artifacts":
                self.info.return_value = json.dumps(dict(INFO, status="queued", run_attempt=2))
            return result

        self.listing.side_effect = revoke
        with self.assertRaises(ValueError):
            self.audit("take", A, 42)
        self.assertFalse(Path("book.json").exists())
        self.tell.assert_not_called()

    def test_new_week_after_history(self):
        self.store()
        with self.assertRaises(ValueError):
            self.audit("take", A, 42, [("w1", "w1"), ("w2", "w2")])
        self.assertFalse(Path("book.json").exists())
        self.tell.assert_not_called()

    def test_confirm_only_suppliers_we_used(self):
        self.store()
        self.audit("take", A, 42)
        self.assertEqual(json.loads(Path("book.json").read_bytes())["used"], [["1", *self.planned["1"][0][:-1]]])
        self.audit("take", A, 0)
        self.assertEqual(json.loads(Path("book.json").read_bytes())["used"], [])

    def test_at_merge_the_consumer_supplier_packs_and_week_must_still_stand(self):
        self.store()
        self.audit("take", A, 42)
        commit = ENV["GITHUB_SHA"]
        consumer = dict(SOURCE, id=77, head_sha=commit, head_branch="next")
        item = artifact(87, runs.BOOK, Q, consumer)
        kept = [item]
        listing = self.listing.side_effect
        jobs = [dict(job, run_id=77, head_sha=commit) for job in JOBS]

        def find(path, field):
            if path.startswith("runs/77/"):
                return jobs if field == "jobs" else kept
            return listing(path, field)

        self.listing.side_effect = find
        supplier = dict(INFO)
        self.info.side_effect = lambda path: json.dumps(dict(INFO, **consumer) if path == "runs/77" else supplier)
        book = json.loads(Path("book.json").read_bytes())
        books = [self.item, item]
        enter(self, mock.patch.object(runs.earlier, "artifacts", return_value=books))
        enter(self, mock.patch.object(runs, "read_book", return_value=book))
        week = enter(self, mock.patch.object(runs, "generation", return_value=("w1", "w1")))
        final = enter(self, mock.patch.object(runs, "still_current"))

        def judge():
            runs.at_merge(commit, 77, "example/project")

        judge()
        self.assertTrue(all(call.args[0][-1] == commit for call in self.git.call_args_list[-2:]))
        final.assert_called_once_with("w1")
        for target, change in [
            (supplier, dict(status="queued", run_attempt=2)),
            (supplier, dict(conclusion="cancelled")),
            (JOBS[-1], dict(conclusion="failure")),
            (jobs[-1], dict(conclusion="skipped")),
            (self.pack, dict(expired=True)),
            (self.item, dict(digest=OTHER)),
            (book, dict(attempt=2)),
            (book, dict(sha="b" * 40)),
            (book, dict(used=[])),
            (book, dict(ref="refs/tags/next")),
        ]:
            with self.subTest(change=change), mock.patch.dict(target, change), self.assertRaises(ValueError):
                judge()
        books.remove(item)
        with self.assertRaisesRegex(ValueError, "missing"):
            judge()
        books.append(item)
        week.return_value = ("w2", "w2")
        with self.assertRaisesRegex(ValueError, "obsolete"):
            judge()
        week.return_value = ("w1", "w1")
        final.side_effect = ValueError("new weekly during merge")
        with self.assertRaisesRegex(ValueError, "new weekly"):
            judge()

    def test_no_forwarding_and_no_supplier_revoked_after_the_lookup(self):
        self.store()
        self.audit("take", A, 42)
        self.assertEqual(json.loads(Path("book.json").read_bytes())["fresh"], {"1": {}})
        self.info.return_value = json.dumps(dict(INFO, conclusion="failure"))
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            self.audit("take", A, 42)

    def test_book_pack_and_image_checked_again(self):
        self.store()
        self.assertEqual(runs.history("w1", "same", False)[2], self.planned)
        for item in (self.item, self.pack):
            for change in [dict(id=98), dict(digest="sha256:" + Q), dict(expired=True), dict(workflow_run=dict(SOURCE, id=70))]:
                with self.subTest(change=change), mock.patch.dict(item, change), self.assertRaises(ValueError):
                    self.audit("take", A, 42)
        self.kept.pop()
        with self.assertRaisesRegex(ValueError, "pack"):
            self.audit("take", A, 42)
        self.kept.append(self.pack)
        self.prover.side_effect = lambda rev: "different" if rev == SOURCE["head_sha"] else "same"
        with self.assertRaisesRegex(ValueError, "unconfirmed"):
            self.audit("take", A, 42)

    def test_weekly_retry_also_compares_refusals(self):
        self.store()
        with (
            mock.patch.dict(os.environ, GITHUB_REF_NAME="main", GITHUB_EVENT_NAME="schedule", GITHUB_RUN_ATTEMPT="2"),
            self.assertRaisesRegex(ValueError, "refusal"),
        ):
            self.audit("weekly", "-", 0)
        self.assertIn(Q, Path("library-disagreement.txt").read_text(encoding="utf-8"))

    def test_weekly_fresh_disagreement_is_red_and_invalidates(self):
        self.store()
        with mock.patch.dict(os.environ, GITHUB_REF_NAME="main", GITHUB_EVENT_NAME="schedule"):
            with self.assertRaisesRegex(ValueError, "two answers"):
                self.audit("weekly", OTHER, 0)
            self.assertFalse(Path("book.json").exists())
            self.assertIn(Q, Path("library-disagreement.txt").read_text(encoding="utf-8"))
            self.audit("weekly", A, 0)
            self.assertEqual(json.loads(Path("book.json").read_bytes())["start"], "w2")

    def test_archive_identity_structure_and_digest(self):
        file = zipfile.ZipInfo(f"{Q}.{A}")
        packet = Path("kept.zip")
        with zipfile.ZipFile(packet, "w") as archive:
            archive.writestr(file, b"example")
        data = packet.read_bytes()
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.git.side_effect = lambda args, stdout, **kwargs: stdout.write(data)
        for kind in ["complete", "altered", "other", "absent"]:
            supplier = [
                42,
                56,
                "sha256:" + A,
                83,
                digest if kind != "altered" else OTHER,
                runs.index({Q: A if kind != "other" else OTHER}),
            ]
            offers = {"1": [supplier]} if kind != "absent" else {}
            folder = Path(kind)
            runs.start(folder, "1", dict(mode="take", offers=offers))
            if kind == "complete":
                self.assertEqual((folder / "old" / Q).read_bytes(), b"example")
                self.assertEqual((folder / "old" / f"{Q}.from").read_bytes(), f"42 {A}".encode())
            else:
                self.assertEqual(list((folder / "old").iterdir()), [])
        file.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(packet, "w") as archive:
            archive.writestr(file, b"/file")
        with self.assertRaisesRegex(ValueError, "bad answer file"):
            runs.unpack(packet, Path("absent/old"), 42, runs.index({Q: A}))


class Wiring(unittest.TestCase):
    def test_real_wrapper_with_a_pair_of_calls_and_an_empty_last_job(self):
        root = Path(enter(self, tempfile.TemporaryDirectory())).resolve()
        enter(self, inside(root))
        env = dict(ENV, RUNNER_TEMP=str(root), ANSWER_ROLE="1", ANSWER_PLAN='{"mode":"take","offers":{}}')
        enter(self, mock.patch.dict(os.environ, env))
        enter(self, mock.patch.object(runs.kept_proofs, "RATTLE", root))
        runs.main("start")
        folder = root / "answers"
        self.assertIn(f"--define=answers={folder}", runs.kept_proofs.marking(root))
        binary = "bazel-out/k8-opt/bin"
        Path(binary).mkdir(parents=True)
        command = """
        printf 11 >> "$RATTLED_ANSWER_STEP/calls"
        printf '0\\n1\\n' >> "$RATTLED_ANSWER_STEP/asked"
        printf '%s\\n' '- - 0' '- - 0' >> "$RATTLED_ANSWER_STEP/answers"
        echo output > "$1"
        """
        for step in ["a.theorem", "a.verdict"]:
            output = f"{binary}/{step}"
            Path("results").write_text(output + "\n", encoding="utf-8")
            receipt = folder / "verdicts" if step.endswith("verdict") else root / runs.answers.receipts.BEGUN
            words = ["bash", ROOT / "rattle/bazel/checked.sh", "--begun", receipt, "--no-key", binary]
            words += ["", "", "", "results", "", command, "", "", output]
            subprocess.run(words, env=dict(os.environ, RATTLED_ANSWERS=str(folder)), check=True)
        runs.main("report")
        actions = json.loads(Path("questions-1.json").read_bytes())["actions"]
        self.assertEqual(sorted(row[2:5] for row in actions), [[step, "11", ["0", "1"]] for step in ["a.theorem", "a.verdict"]])
        self.assertEqual(runs.answers.validate([], "rest", "take", {}, {}, {}), {})
        with self.assertRaisesRegex(ValueError, "unexpected hit"):
            runs.answers.validate(
                [["12345678", "bazel-out/k8-opt/bin", "a", "1", [], [[Q, A, 42]]]], "rest", "take", {(42, "rest", Q): A}, {}, {}
            )

    def test_switch_and_all_roles(self):
        text = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertIn('USE_ANSWERS: ""', text)
        prepare = (ROOT / ".github/actions/prepare-answers/action.yml").read_text(encoding="utf-8")
        self.assertEqual(prepare.count("answer_runs.py start"), 1)
        self.assertEqual(text.count("uses: ./.github/actions/prepare-answers"), 3)
        self.assertEqual(text.count("id: prepared_answers"), 3)
        self.assertEqual(text.count("steps.prepared_answers.outcome == 'success'"), 3)
        self.assertNotIn("  schedule:", text)
        action = (ROOT / ".github/actions/answers/action.yml").read_text(encoding="utf-8")
        self.assertEqual(text.count("uses: ./.github/actions/answers"), 3)
        self.assertEqual(action.count("answer_runs.py report"), 1)
        self.assertEqual(text.count("if: ${{ !cancelled() && env.USE_ANSWERS == 'on'"), 3)
        self.assertEqual(prepare.count("CAN_TAKE:"), 1)
        self.assertEqual(text.count("answer_runs.py finish"), 1)
        self.assertIn("steps.counted_answers.outcome == 'failure'", text)
        self.assertNotIn("answer_runs.py", text.split("\n  compiler:\n")[0])

    def test_image_includes_the_facade(self):
        with inside(ROOT):
            # A checkout without git metadata cannot supply anyway.
            if (ROOT / ".git").exists():
                self.assertEqual(len(runs.prover("HEAD")), 64)
