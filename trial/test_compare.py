# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
import copy
import os
import tempfile
import unittest
from pathlib import Path

import compare


class Trial(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        name = compare.LIBRARY[0]
        self.module = name + ".cache/Lib.oantt"
        self.slot = name + "/0"
        self.file = self.root / self.module
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b"one")
        self.outputs = {name: [name]}
        self.files = compare.inventory(self.root, name + ".cache")
        key = "a" * 64
        self.fresh = dict(outputs=self.outputs, files=self.files,
                          checks={self.slot: dict(status="fresh", prover="same", answer="same",
                                                  name=key, wire=dict(libraries=key), sums={}, guard={})})
        self.take = copy.deepcopy(self.fresh)
        self.take["checks"][self.slot]["status"] = "taken"

    def test_equal(self):
        result = compare.audit(self.fresh, self.take, self.fresh)
        self.assertEqual(result["counts"], dict(paired=1, taken=1, equal=1))
        self.assertEqual(result["files"], 1)

    def test_input_changed(self):
        other = copy.deepcopy(self.fresh)
        other["checks"][self.slot].update(name="b" * 64, wire=dict(libraries="b" * 64))
        with self.assertRaisesRegex(ValueError, "take decision"):
            compare.audit(other, self.take, self.fresh)
        self.assertEqual(compare.audit(other, self.fresh, self.fresh)["changes"][self.slot], ["wire.libraries"])

    def test_wrong_answer(self):
        other = copy.deepcopy(self.fresh)
        other["checks"][self.slot]["answer"] = "different"
        with self.assertRaisesRegex(ValueError, "producer disagrees"):
            compare.audit(other, self.take, self.fresh)

    def test_no_broken_link_or_file_link(self):
        self.file.unlink()
        self.file.symlink_to("gone")
        with self.assertRaisesRegex(ValueError, "link"):
            compare.inventory(self.root, self.module)
        self.file.with_name("gone").write_bytes(b"one")
        with self.assertRaisesRegex(ValueError, "link"):
            compare.inventory(self.root, self.module)

    def test_module_mode_and_contents(self):
        mode = self.file.stat().st_mode
        for flag, body in [(mode ^ 0o100, b"one"), (mode, b"two")]:
            self.file.write_bytes(body)
            os.chmod(self.file, flag)
            files = compare.inventory(self.root, self.module.split("/Lib")[0])
            with self.assertRaisesRegex(ValueError, "output differs"):
                compare.audit(self.fresh, dict(self.take, files=files), self.fresh)

    def test_taken_then_executed(self):
        path = self.root / "take/events" / self.slot
        path.mkdir(parents=True)
        (path / "asked").touch()
        (path / "status").write_text("taken")
        with self.assertRaisesRegex(ValueError, "false hit"):
            compare.events(self.root / "take", self.outputs)
