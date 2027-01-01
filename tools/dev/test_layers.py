# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""The base logic and seven contracts can come from an earlier run. Two parts of this one make them afresh, always."""

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from contexts import enter, inside
from receipts_for_tests import forget, leave, row, say, sha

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
        tmp = enter(self, tempfile.TemporaryDirectory())
        enter(self, inside(tmp))
        enter(self, contextlib.redirect_stdout(io.StringIO()))
        enter(self, mock.patch.dict(os.environ, GITHUB_OUTPUT="out", GITHUB_RUN_NUMBER="54", GITHUB_RUN_ID="123"))
        self.root = Path(tmp, "rattle")
        self.taken = self.root / shares.TAKEN
        enter(self, mock.patch.object(shares, "RATTLE", self.root))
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
        self.bundle = json.dumps({key: self.item[key] for key in ("id", "size_in_bytes", "digest")})

    def outputs(self):
        return dict(line.split("=", 1) for line in Path("out").read_text().splitlines())

    def made(self, steps=STEPS):
        for step in steps:
            leave(self.root, "made", step, KEY)

    def test_part_4_keeps_all_eight_steps_and_only_what_it_made(self):
        self.made(STEPS[1:])
        with self.assertRaisesRegex(ValueError, "missing early steps"):
            layers.pack()
        shutil.rmtree(self.root / layers.FOLDER)
        leave(self.root, "taken", LOGIC, KEY)
        with self.assertRaisesRegex(ValueError, "wasn't made once"):
            layers.pack()
        self.assertFalse(Path("out").exists() and "name" in self.outputs())
        shutil.rmtree(self.root / layers.FOLDER)
        forget(self.root)
        self.made()
        with mock.patch.dict(os.environ, PROOF_TIMES="on"):
            layers.pack()
        self.assertTrue(self.outputs()["name"].endswith("-timed"))
        self.assertEqual(json.loads((self.root / layers.FOLDER / "given.json").read_text()).keys(), set(STEPS))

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
            self.assertEqual(self.outputs()["layers"], self.bundle)

    def test_never_offer_steps_to_the_four_makers_or_delay_the_large_build(self):
        with mock.patch.object(layers.target_proofs, "download") as download:
            for part in (4, 7, 9, 10, 11):
                layers.take(str(part), self.bundle)
            download.assert_not_called()
            self.assertFalse(self.taken.exists())

    def test_a_wrong_bundle_does_not_reach_bazel(self):
        with mock.patch.object(layers.target_proofs, "download", side_effect=ValueError("wrong digest")) as download:
            layers.take("1", self.bundle)
            download.assert_called_once_with(json.loads(self.bundle), mock.ANY, seconds=60)
        with mock.patch.object(layers.target_proofs.subprocess, "run") as run:
            for source in ("", "{", "11", "[]", "{}"):  # nothing that `find` gives
                layers.take("1", source)
            run.assert_not_called()
        self.assertFalse(self.taken.exists())

    def test_archive_checks_and_later_shares_keep_the_original_inputs(self):
        self.made()
        layers.pack()
        made = self.root / layers.FOLDER
        (made / LOGIC / f"{KEY}.tar").write_bytes(b"wrong")
        archive = Path("early.zip")
        with zipfile.ZipFile(archive, "w") as bundle:
            for file in made.rglob("*"):
                if file.is_file():
                    bundle.write(file, file.relative_to(made))
        copy = mock.Mock(side_effect=lambda _, path, **kw: shutil.copyfile(archive, path))
        with mock.patch.object(layers.target_proofs, "download", copy):
            layers.take("1", self.bundle)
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

    def test_two_parts_make_all_eight_afresh_with_and_without_a_bundle(self):
        """Parts 1 and 2 have the library in their share, and part 3 hasn't. It takes the bundle, or makes the steps too."""

        def run(taken, part=0, step="", it=None):
            reports = {maker: {name: row("made", name, KEY, early=True) for name in STEPS} for maker in (1, 2)}
            reports[3] = {name: row("taken" if taken else "made", name, KEY) for name in STEPS}
            if part:
                reports[part][step] = it
            for name, steps in reports.items():
                say(f"steps-{name}.json", name, row("made", "compiler/front_logic.logic"), *filter(None, steps.values()))
            shares.compare(".")

        Path("results-1-of-3.json").touch()
        stop, other = Path(f"{shares.receipts.STOP}.txt"), sha(b"another input")
        for taken in (False, True):
            run(taken)
            for step in STEPS:
                two, differ = f"two parts must make {step} with one key before their tests", "another file with the same key"
                cases = {
                    "one maker is missing": (2, None, two),
                    "one maker was late": (2, row("made", step, KEY), two),
                    "one maker had another key": (2, row("made", step, other, early=True), two),
                    "one maker had no key": (2, row("made", step, early=True), two),
                    "the makers differ": (2, row("made", step, KEY, b"wrong", early=True), differ),
                }
                if taken:
                    cases["a wrong bundle"] = 3, row("taken", step, KEY, b"wrong"), differ
                    cases["a bundle for other inputs"] = (
                        3,
                        row("taken", step, other),
                        "two parts have to make with this key .* not 0",
                    )
                for name, (part, it, why) in cases.items():
                    with self.subTest(name, step=step, taken=taken):
                        with self.assertRaisesRegex(ValueError, why):
                            run(taken, part, step, it)
                        self.assertEqual(stop.exists(), why == differ)
                        stop.unlink(missing_ok=True)

    def test_two_makers_without_a_key_have_none_in_common(self):
        """Seventeen parts, and nobody takes the step. Each maker but 7 and 9 has a key of its own."""
        Path("results-1-of-17.json").touch()
        for odd in STEPS:
            for key, good in ((KEY, True), ("", False)):
                with self.subTest(odd, key=key):
                    for part in range(1, 18):
                        own = key if part in (7, 9) else sha(b"%d" % part)
                        steps = [row("made", step, own if step == odd else KEY, early=True) for step in STEPS]
                        say(f"steps-{part}.json", part, row("made", "compiler/front_logic.logic"), *steps)
                    refused = self.assertRaisesRegex(ValueError, f"^1 faults .* two parts must make {re.escape(odd)} with one key")
                    with contextlib.nullcontext() if good else refused:
                        shares.compare(".")

    def test_no_part_waits_for_a_bundle_that_nobody_makes(self):
        workflow = (ROOT / ".github/workflows/tests.yml").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"layers\.py (\w+)", workflow), ["find", "take", "pack"])
        compiler = workflow.split("\n  compiler:\n")[1].split("\n  compile-antt:\n")[0]
        # What the parts get comes from the lookup alone, which looks only if the compiler was finished before.
        self.assertIn("      layers: ${{ steps.shared.outputs.layers }}\n", compiler)
        self.assertIn("FINISHED: ${{ (steps.build.outputs.taken || !steps.build.outputs.built_with) && 'yes' || '' }}\n", compiler)
        self.assertRegex(compiler, r'if \[ "\$FINISHED" \]; then\n *tools/ci/proof-lookup 30s python3 tools/ci/layers\.py find ')
        test = workflow.split("\n  test:\n")[1].split("\n  antt:\n")[0]
        steps = {name: [step] for name in ("take", "pack") for step in test.split("\n\n") if f"layers.py {name}" in step}
        [take], [pack] = steps["take"], steps["pack"]
        self.assertIn("if: ${{ env.HANDING && needs.compiler.outputs.layers }}\n", take)
        self.assertLess(test.index("layers.py take"), test.index("shares.py prove"))
        # Only part 4 keeps them, before any test runs there. A fault in what it packs isn't silent.
        early = "env.HANDING && needs.compiler.outputs.early && !needs.compiler.outputs.layers && matrix.part == 4"
        self.assertIn(f"if: ${{{{ {early} }}}}\n", pack)
        self.assertLess(test.index("shares.py prove"), test.index("layers.py pack"))
        self.assertLess(test.index("layers.py pack"), test.index("id: tested\n"))
        keep = test.split("- name: Keep the early steps for this compiler\n")[1].split("\n\n")[0]
        self.assertNotIn("continue-on-error", pack + keep)
        self.assertNotRegex(
            test.split("steps:\n", 1)[0] + workflow.split("\n  all-tests:\n")[1], "LAYERS|outputs.fresh|outputs.made"
        )
