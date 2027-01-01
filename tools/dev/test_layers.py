# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The same base logic and seven contracts, with two fresh copies even on a warm run."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from receipts_for_tests import leave, row, say, sha

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/ci"))
import layers  # noqa: E402
import shares  # noqa: E402

LOGIC = "bazel/checked_logic.logic"
CRATES = ("core", "os", "access", "heap", "global", "alloc", "std")
STEPS = [LOGIC, *(f"library/{name}/{name}.contracts" for name in CRATES)]
KEY = sha(b"input")


class Layers(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(contextlib.chdir(tmp))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.enterContext(mock.patch.dict(os.environ, GITHUB_OUTPUT="out", GITHUB_RUN_NUMBER="54", GITHUB_RUN_ID="123"))
        self.root = Path(tmp, "rattle")
        self.taken = self.root / shares.TAKEN
        self.enterContext(mock.patch.object(shares, "RATTLE", self.root))
        for name in ("build/rattle", "bazel/checked.sh"):
            file = self.root / name
            file.parent.mkdir(parents=True)
            file.write_bytes(name.encode())
        self.run = {"id": 123, "head_branch": "new"}
        self.item = {
            "id": 11,
            "name": layers.name(),
            "workflow_run": self.run,
            "size_in_bytes": 1000,
            "digest": f"sha256:{KEY}",
            "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    def outputs(self):
        return dict(line.split("=", 1) for line in Path("out").read_text().splitlines())

    def made(self, steps=STEPS):
        for step in steps:
            leave(self.root, "made", step, KEY)

    def archive(self):
        made = self.root / layers.FOLDER
        archive = Path("early.zip")
        with zipfile.ZipFile(archive, "w") as bundle:
            for file in made.rglob("*"):
                if file.is_file():
                    bundle.write(file, file.relative_to(made))
        return archive

    def test_only_contracts_in_the_same_mode_and_no_failed_step(self):
        self.made()
        with mock.patch.object(subprocess, "run") as build, mock.patch.dict(os.environ, PROOF_TIMES="on"):
            layers.make()
            command = build.call_args.args[0]
            self.assertTrue(build.call_args.kwargs["check"])
            self.assertEqual([word for word in command if word.startswith("//")], ["//library/std:std"])
            for word in ("--output_groups=crate_contracts", "--define=proof_times=on", shares.MODE, shares.tests.shared()):
                self.assertIn(word, command)
            self.assertEqual(set(json.loads(self.outputs()["fresh"])), set(STEPS))
            self.assertTrue(self.outputs()["name"].endswith("-timed"))
            leave(self.root, "began", "other/test.contracts", KEY)
            with self.assertRaises(ValueError):
                layers.make()

    def test_neither_missing_nor_borrowed(self):
        self.made(STEPS[1:])
        with mock.patch.object(subprocess, "run"):
            with self.assertRaises(ValueError):
                layers.make()
            leave(self.root, "taken", LOGIC, KEY)
            with self.assertRaises(ValueError):
                layers.make()
            with self.assertRaises(ValueError):
                layers.pack()

    def test_part_four_can_also_send_the_low_contracts_except_to_their_own_pairs(self):
        low = layers.common()
        self.assertEqual(len(low), len(layers.COMMON))
        self.assertFalse(low & shares.LAYERS)
        self.made([*STEPS, *low, *shares.EARLY_LOGIC, "compiler/types/types.typing"])
        low |= shares.EARLY_LOGIC
        layers.from_part()
        self.assertEqual(set(json.loads(self.outputs()["fresh"])), low | shares.LAYERS)
        archive = self.archive()
        with mock.patch.object(layers.target_proofs, "download", side_effect=lambda _, path, **kw: shutil.copyfile(archive, path)):
            parts = shares.plan(shares.table(), 17)
            for part, labels in parts.items():
                layers.take(str(part), json.dumps(self.item))
                got = {p.parent.relative_to(self.taken).as_posix() for p in self.taken.rglob("*.tar")}
                own = {shares.steps_of(label) + ".contracts" for label in labels}
                skip = part in shares.ALONE or part in shares.EARLY
                self.assertEqual(got, set() if skip else (shares.LAYERS | low) - own)
                if not skip:
                    shutil.rmtree(self.taken)
        # Part 4 can send only what fits in the original budget.
        shutil.rmtree(self.root / layers.FOLDER)
        with mock.patch.object(layers.kept_proofs, "MOST_PACKED", 1):
            layers.from_part()
        self.assertEqual(set(json.loads(self.outputs()["fresh"])), shares.LAYERS)

    def test_a_later_share_can_add_another_key_for_an_unused_contract(self):
        step = "compiler/types/types.contracts"
        self.made([*STEPS, step])
        layers.from_part()
        archive = self.archive()
        path = Path(step, KEY + ".tar")
        folder = Path("later")
        self.assertEqual(shares.unpack(archive, {step}, set(), folder, {path}), 0)
        self.assertEqual(shares.unpack(archive, {step}, set(), folder, {Path(step, sha(b"other") + ".tar")}), 1)
        self.assertEqual((folder / path).read_bytes(), b"proof")

    def test_only_a_recent_complete_supplier_under_this_compiler_key(self):
        old = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        with (
            mock.patch.object(layers.earlier, "artifacts") as lookup,
            mock.patch.object(layers.library, "complete", return_value=False) as complete,
        ):
            lookup.return_value = [self.item | {"created_at": old}, self.item | {"name": "other"}]
            layers.find()
            complete.assert_not_called()
            lookup.return_value += [self.item]
            layers.find()
            complete.assert_called_once_with(self.run, range(22, 54))
            self.assertFalse(Path("out").exists())
            complete.return_value = True
            layers.find()
            lookup.assert_called_with(layers.name())
            self.assertEqual(json.loads(self.outputs()["layers"]), {k: self.item[k] for k in ("id", "digest", "size_in_bytes")})

    def test_never_offer_steps_to_the_four_makers_or_delay_the_large_build(self):
        with mock.patch.object(layers.earlier, "get") as get:
            for part in (4, 7, 9, 10, 11):
                layers.take(str(part), "11")
            get.assert_not_called()
            self.assertFalse(self.taken.exists())

    def test_wrong_run_or_digest_does_not_reach_bazel(self):
        with (
            mock.patch.object(layers.earlier, "get", return_value=json.dumps(self.item)) as get,
            mock.patch.object(layers.target_proofs, "download", side_effect=ValueError("wrong digest")) as download,
        ):
            with mock.patch.dict(os.environ, GITHUB_RUN_ID="456"):
                layers.take("1", "11")
            download.assert_not_called()
            layers.take("1", "11")
            get.assert_called_with("artifacts/11")
            download.assert_called_once()
            self.assertFalse(self.taken.exists())

    def test_archive_checks_and_later_shares_keep_the_original_inputs(self):
        self.made()
        layers.pack()
        made = self.root / layers.FOLDER
        (made / LOGIC / f"{KEY}.tar").write_bytes(b"wrong")
        archive = self.archive()
        with (
            mock.patch.object(layers.earlier, "get", return_value=json.dumps(self.item)),
            mock.patch.object(layers.target_proofs, "download", side_effect=lambda _, path, **kw: shutil.copyfile(archive, path)),
        ):
            layers.take("1", "11")
        self.assertFalse(list((self.taken / LOGIC).glob("*.tar")))
        for step in STEPS[1:]:
            self.assertEqual((self.taken / step / f"{KEY}.tar").read_bytes(), b"proof")
        other = Path("later/compiler/base/base.theorem") / f"{KEY}.tar"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"new")
        shares.install(Path("later"))
        self.assertEqual(len(list(self.taken.rglob("*.tar"))), len(STEPS))
        with self.assertRaises(FileExistsError):
            shares.install(Path("later"))

    def test_even_a_missed_upload_is_compared_and_cannot_be_a_second_maker(self):
        self.made()
        layers.pack()
        offered = json.loads(self.outputs()["fresh"])
        Path("results-1-of-2.json").touch()
        plain = row("made", "compiler/front_logic.logic")
        early = [row("made", step, KEY, early=True) for step in STEPS]
        say("steps-1.json", 1, plain, *early)
        say("steps-2.json", 2, plain, *early)
        with mock.patch.dict(os.environ, FRESH_LAYERS=json.dumps(offered)):
            shares.compare(".")
            say("steps-2.json", 2, plain, *early[1:])
            with self.assertRaisesRegex(ValueError, "two parts must also make"):
                shares.compare(".")
        offered[LOGIC][1] = sha(b"different")
        with mock.patch.dict(os.environ, FRESH_LAYERS=json.dumps(offered)), self.assertRaisesRegex(ValueError, "same key"):
            shares.compare(".")
        self.assertTrue(Path(f"{shares.receipts.STOP}.txt").exists())

    def test_logic_and_unlisted_contracts_still_need_two_early_makers_with_the_same_key(self):
        Path("results-1-of-3.json").touch()
        plain = row("made", "library/os/os.typing")
        for step in (*shares.LOGICS, "library/access/access.contracts", "compiler/backend/refinement/linux/linux.typing"):
            made = row("made", step, KEY, early=True)
            say("steps-1.json", 1, plain, made)
            say("steps-2.json", 2, plain, made)
            say("steps-3.json", 3, plain, row("taken", step, KEY))
            shares.compare(".")
            say("steps-2.json", 2, plain, made._replace(early=False))
            with self.assertRaisesRegex(ValueError, "two parts have to make"):
                shares.compare(".")
            say("steps-2.json", 2, plain, made._replace(key=sha(b"other inputs")))
            with self.assertRaisesRegex(ValueError, "two parts have to make"):
                shares.compare(".")

    def test_only_the_designated_pair_offers_a_keyed_logic(self):
        self.made(shares.WITH_LOGIC.values())
        plan = shares.plan(shares.table(), 17)
        for label, logic in shares.WITH_LOGIC.items():
            makers = [part for part, labels in plan.items() if label in labels]
            self.assertEqual(len(makers), 2)
            for part in makers:
                shares.give(str(part), "17")
                folder = self.root / shares.GIVEN
                self.assertEqual(shares.listed((folder / "given.json").read_text()).keys(), {logic})
                shutil.rmtree(folder)
        for name in ("compiler/other.logic", "../compiler/logic.logic"):
            with self.assertRaisesRegex(ValueError, "invalid entry"):
                shares.listed(json.dumps({name: [KEY, KEY, 5]}))

    def test_without_a_logic_key_the_pair_only_sends_its_crates(self):
        for logic in shares.WITH_LOGIC.values():
            leave(self.root, "made", logic)
        self.made(["compiler/backend/refinement/linux/linux.contracts"])
        shares.give("5", "17")
        given = shares.listed((self.root / shares.GIVEN / "given.json").read_text())
        self.assertEqual(given.keys(), {"compiler/backend/refinement/linux/linux.contracts"})

    def test_only_first_attempt_sharing_builds_or_takes_anything(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text()
        compiler = workflow.split("\n  compiler:\n")[1].split("\n  compile-antt:\n")[0]
        test = workflow.split("\n  test:\n")[1].split("\n  antt:\n")[0]
        start = compiler.split("id: start\n")[1].split("\n\n")[0]
        self.assertIn("steps.sharing.outputs.sharing && steps.build.outputs.built_with && !steps.build.outputs.taken", start)
        self.assertNotIn("GH_TOKEN", start)
        self.assertLess(compiler.index("layers.py make"), compiler.index("Hand the compiler to the other jobs"))
        self.assertIn("env.HANDING && needs.compiler.outputs.layers", test)
        self.assertLess(test.index("layers.py take"), test.index("shares.py prove"))
        self.assertIn("FRESH_LAYERS: ${{ needs.compiler.outputs.fresh }}", workflow)
