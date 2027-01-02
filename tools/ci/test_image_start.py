# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""In tools/ci, run RATTLED_TEST_COMPILER=/path/to/rattle python3 -m unittest -v test_image_start on Linux."""

import mmap
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class LinkedStart(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        cls.copy = Path(scratch.name) / "rattle"
        shutil.copyfile(os.environ["RATTLED_TEST_COMPILER"], cls.copy)

    def audit(self, fault=None):
        script = Path(__file__).with_name("image_start.py")
        result = subprocess.run([sys.executable, "-B", script, self.copy], text=True, capture_output=True)
        if fault is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn(fault, result.stderr)
            self.assertIn("Conroe", result.stderr)

    def plant(self, data, offset, change, fault):
        saved = data[offset : offset + len(change)]
        try:
            data[offset : offset + len(change)] = change
            self.audit(fault)
        finally:
            data[offset : offset + len(change)] = saved

    def test_original(self):
        self.audit()

    def test_wrong_main_register(self):
        with self.copy.open("r+b") as file, mmap.mmap(file.fileno(), 0) as data:
            # mov %rdi,%rbx -> mov %rsi,%rbx before call *%rbx in libc_start_main_stage2.
            pattern = bytes.fromhex("4889c5 53 4889fb 4883ec08 e8")
            at = data.find(pattern)
            self.assertGreaterEqual(at, 0)
            self.assertEqual(at, data.rfind(pattern))
            self.plant(data, at + 6, b"\xf3", "libc_start_main_stage2 sequence")

    def test_interpreter(self):
        with self.copy.open("r+b") as file, mmap.mmap(file.fileno(), 0) as data:
            phoff = struct.unpack_from("<Q", data, 32)[0]
            size, count = struct.unpack_from("<HH", data, 54)
            # Replace PT_GNU_STACK with PT_INTERP pointing at a terminated string in e_ident.
            header = next(i for i in range(phoff, phoff + count * size, size) if struct.unpack_from("<I", data, i)[0] == 0x6474E551)
            self.plant(data, header, struct.pack("<II6Q", 3, 4, 1, 0, 0, 8, 8, 1), "PT_INTERP")

    def test_resolver(self):
        with self.copy.open("r+b") as file, mmap.mmap(file.fileno(), 0) as data:
            shoff = struct.unpack_from("<Q", data, 40)[0]
            size, count = struct.unpack_from("<HH", data, 58)
            # Change the first SHT_RELA entry from RELATIVE to IRELATIVE.
            header = next(i for i in range(shoff, shoff + count * size, size) if struct.unpack_from("<I", data, i + 4)[0] == 4)
            info = struct.unpack_from("<Q", data, header + 24)[0] + 8
            self.assertEqual(struct.unpack_from("<Q", data, info)[0], 8)
            self.plant(data, info, struct.pack("<Q", 37), "IRELATIVE")


class Conroe(unittest.TestCase):
    def test_refusal_before_avx(self):
        compiler = os.environ["RATTLED_TEST_COMPILER"]
        result = subprocess.run(["qemu-x86_64-static", "-cpu", "Conroe", compiler, "--version"], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 127, result.stderr)
        self.assertEqual(result.stdout, b"")
        self.assertEqual(
            result.stderr, b"this program needs a processor with AVX2 and the rest of x86-64-v3, and a system that enables them\n"
        )
