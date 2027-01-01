# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Two independent makers have to agree before the verdict tests may try an archive."""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))
import receipts
import verdict_modules as modules


class Modules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "makers"
        self.cache = self.root / "cache"
        self.run = ["1234", "1"]
        self.step = "library/core/core.contracts"
        self.bin = self.root / "bazel-out/k8-fastbuild/bin"
        self.files = self.bin / (self.step + ".cache")
        (self.files / "long").mkdir(parents=True)
        self.file = self.files / "long/Test.oantt"
        self.file.write_bytes(b"the module")
        outputs = {}
        for suffix in ("", ".layouts", ".below", ".records"):
            path = self.step + suffix
            (self.bin / path).write_bytes(path.encode())
            outputs[path] = modules.digest(self.bin / path)
        self.it = receipts.Step(
            "abcdefgh", "made", "bazel-out/k8-fastbuild/bin", self.step, "a" * 64, "b" * 64, outputs, modules="filed"
        )

    def make(self, primary, it=None):
        name = "primary" if primary else "other"
        modules.make(self.root, [it or self.it], self.source / name, self.run, name, primary=primary)

    def test_only_fresh_complete_steps(self):
        for it in [self.it._replace(modules="unfiled"), self.it._replace(what="taken"), self.it._replace(key="")]:
            with self.subTest(it=it):
                self.make(True, it)
                self.make(False)
                modules.install(self.source, self.cache, self.run)
                self.assertFalse(self.cache.exists())
                shutil.rmtree(self.source)

    def test_no_links_or_missing_files(self):
        self.file.unlink()
        with self.assertRaises(ValueError):
            self.make(False)
        self.file.symlink_to(self.bin / self.step)
        with self.assertRaises(ValueError):
            modules.module_hash(self.files)
        self.file.unlink()
        self.file.write_bytes(b"module")
        (self.files / "no-module-files").touch()
        with self.assertRaises(ValueError):
            modules.module_hash(self.files)

    def test_exact_directory_hash(self):
        (self.files / "Y.oantt").write_bytes(b"two")
        expected = f"{modules.digest(self.files / 'Y.oantt')}  ./Y.oantt\n{modules.digest(self.file)}  ./long/Test.oantt\n"
        self.assertEqual(modules.module_hash(self.files), hashlib.sha256(expected.encode()).hexdigest())

    def test_mismatches(self):
        for fault in ("module", "step", "key", "same", "attempt", "packed", "contents"):
            with self.subTest(fault=fault):
                with mock.patch.object(modules, "pack", return_value="1" * 64):
                    self.make(True)
                if fault == "module":
                    self.file.write_bytes(b"changed")
                self.make(False, self.it._replace(key="2" * 64) if fault == "key" else self.it)
                file = self.source / "other/manifest.json"
                other = json.loads(file.read_text(encoding="ascii"))
                if fault == "same":
                    other["maker"] = "primary"
                if fault == "attempt":
                    other["run"][1] = "2"
                if fault == "step":
                    other["files"][self.step]["outputs"][self.step] = "3" * 64
                file.write_text(json.dumps(other), encoding="ascii")
                with (
                    mock.patch.object(modules, "digest", return_value=("4" if fault == "packed" else "1") * 64),
                    mock.patch.object(subprocess, "check_output", return_value=b"different"),
                    self.assertRaisesRegex(
                        ValueError,
                        {"same": "independent", "attempt": "independent", "packed": "damaged", "contents": "different"}.get(
                            fault, "disagree"
                        ),
                    ),
                ):
                    modules.install(self.source, self.cache, self.run)
                self.assertFalse(self.cache.exists())
                self.file.write_bytes(b"the module")
                shutil.rmtree(self.source)

    @unittest.skipUnless(sys.platform == "linux" and shutil.which("zstd"), "uses GNU tar and zstd like checked.sh")
    def test_complete(self):
        self.make(True)
        self.make(False)
        modules.install(self.source, self.cache, self.run)
        archive = self.cache / "modules" / self.step / (self.it.key + ".tar")
        self.assertTrue(archive.is_file())
        module = self.file.relative_to(self.bin)
        self.assertEqual(subprocess.check_output(["tar", "--zstd", "-xOf", archive, module]), self.file.read_bytes())


if __name__ == "__main__":
    unittest.main()
