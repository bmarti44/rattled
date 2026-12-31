#!/usr/bin/env python3
"""What the compiler's image is made from, and what its build may read."""

import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIST = "rattle/bootstrap/image/sources"


class Image(unittest.TestCase):
    def test_the_list_has_every_crate_that_the_image_needs(self):
        lines = [line.split() for line in (ROOT / LIST).read_text().splitlines() if line and line[0] != "#"]
        kept = [(source, place) for source, place in (it if len(it) == 2 else it * 2 for it in lines) if place != "-"]
        places = {place: source for source, place in kept}
        self.assertEqual(len(places), len(kept))
        for source in places.values():
            self.assertTrue((ROOT / source).exists(), source)

        def crates(manifest, unless):
            """The place of each crate that this one needs, and of those below it. Its own tests may need others."""
            self.assertIn(manifest, places)
            for table in re.split(r"(?m)^\[", (ROOT / places[manifest]).read_text()):
                kind = table.partition("]\n")[0]
                if re.fullmatch(r"(target\..*\.)?(build-)?dependencies", kind) and unless not in kind:
                    for path in re.findall(r'\bpath = "(.*?)"', table):
                        crate = os.path.normpath(os.path.join(os.path.dirname(manifest), path))
                        yield crate
                        yield from crates(f"{crate}/Cargo.toml", unless)

        # Before it builds anything, Cargo looks for all of them, whatever the condition is that a table has.
        everything, found = set(crates("Cargo.toml", "no such condition")), set(crates("Cargo.toml", "cfg(antt_recheck)"))
        self.assertGreater(len(found), 10)
        unused = everything - found  # Cargo compiles none of these
        self.assertEqual(
            {place for place in places if any(place.startswith(f"{crate}/") for crate in unused)},
            {f"{crate}/{part}" for crate in unused for part in ("Cargo.toml", "src/lib.rs")},
        )
        for crate in found:
            for part in ("src", "prelude", "modules", "build.rs"):
                if (ROOT / crate / part).exists():
                    self.assertEqual(places.get(f"{crate}/{part}"), f"{crate}/{part}")
        listed = {place.rpartition("/")[0] for place in places if place.startswith("antt/") and place.endswith("/Cargo.toml")}
        self.assertEqual(listed - {"antt"}, everything)  # and none that it doesn't need
        scripts = {LIST, "rattle/bootstrap/image.sh", "rattle/bootstrap/for-musl.sh", "rattle/bazel/rust.bzl"}
        settings = {".cargo", "antt/.cargo", "antt/rust-toolchain", "antt/rust-toolchain.toml"}
        self.assertEqual(scripts | settings, {it[0] for it in lines if it[-1] == "-"})

    def layout(self, folder, listed, script, **files):
        """Runs a script with the real functions in a checkout that has these files."""
        rattle = Path(folder, "rattle")
        for name, text in {LIST: listed, "rattle/bazel/rust.bzl": '"-Cx",\n', "antt/Cargo.lock": "lock\n", **files}.items():
            file = Path(folder, name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        shutil.copy(ROOT / "rattle/bootstrap/image.sh", rattle / "bootstrap")
        script = f"export CARGO_TARGET_DIR=$PWD/build/cargo; source bootstrap/image.sh; {script}"
        return subprocess.run(["bash", "-euo", "pipefail", "-c", script], cwd=rattle, capture_output=True, text=True)

    def test_the_workspace_has_what_the_list_names_and_nothing_else(self):
        listed = "# x\nantt/a/src\nantt/Cargo.lock  Cargo.lock\nantt/a/src/deep  facade/src\nantt/absent -\n"
        files = {
            "antt/a/src/lib.rs": "lib",
            "antt/a/src/deep/b.txt": "b",
            "antt/a/README": "no",
            "rattle/build/cargo/image/old": "x",
        }
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "antt/a/src").mkdir(parents=True)
            Path(folder, "antt/a/src/linked.rs").symlink_to("../../elsewhere.rs")
            files["antt/elsewhere.rs"] = "linked"
            long_ago = time.time() - 10_000
            done = self.layout(folder, listed, "true", **files)
            for path in (Path(folder, "antt/a/src/lib.rs"), Path(folder, "antt/a/src")):
                os.utime(path, (long_ago, long_ago))
            done = self.layout(folder, listed, "lay_out_image; lay_out_image", **{"antt/elsewhere.rs": "linked"})
            self.assertEqual(done.returncode, 0, done.stderr)
            made = Path(folder, "rattle/build/cargo/image")
            found = {str(it.relative_to(made)): it.read_text() for it in made.rglob("*") if it.is_file()}
            src = {"antt/a/src/lib.rs": "lib", "antt/a/src/deep/b.txt": "b", "antt/a/src/linked.rs": "linked"}
            self.assertEqual(found, {**src, "facade/src/b.txt": "b", "Cargo.lock": "lock\n"})
            self.assertFalse([it for it in made.rglob("*") if it.is_symlink()])
            # Cargo builds a crate again if a source is newer, or a folder that its build script names.
            for path in ("antt/a/src/lib.rs", "antt/a/src"):
                self.assertAlmostEqual((made / path).stat().st_mtime, long_ago, delta=2)
            done = self.layout(folder, listed + "antt/a/gone.rs\n", "lay_out_image; echo went on")
            self.assertNotEqual(done.returncode, 0)
            self.assertIn("lists antt/a/gone.rs", done.stderr)
            self.assertNotIn("went on", done.stdout)

    def test_a_file_that_was_read_elsewhere_is_an_error(self):
        lib, inner = "rattle/build/cargo/image/facade/src/lib.rs", "rattle/build/cargo/image/antt/with a space.rs"
        for case, record, wrong in (
            ("all in it", [lib, inner, "rattle/build/cargo/image/facade/../antt/with a space.rs"], None),
            ("a folder", [lib, "rattle/build/cargo/image/facade/src"], None),
            ("a source elsewhere", [lib, "antt/with a space.rs"], "/antt/with a space.rs, which"),
            ("out of it by its parents", [lib, "rattle/build/cargo/image/../../../../antt/other.rs"], "/antt/other.rs, which"),
            ("a folder beside it", [lib, "rattle/build/cargo/image-2/x"], "/image-2/x, which"),
            ("a file that isn't there", [lib, "rattle/build/cargo/image/gone.rs"], "gone.rs"),
            ("not whole", [inner], "no whole record"),
            ("empty", [], "no whole record"),
        ):
            with self.subTest(case), tempfile.TemporaryDirectory() as folder:
                here = {it: "x" for it in (lib, inner, "antt/with a space.rs", "antt/other.rs", "rattle/build/cargo/image-2/x")}
                names = [f"{folder}/{it}".replace(" ", "\\ ") for it in ["rattle/build/cargo/x y", *record]]
                here["rattle/build/record.d"] = f"{names[0]}: {' '.join(names[1:])}\n"
                done = self.layout(folder, "", "require_listed_sources build/record.d; echo went on", **here)
                self.assertEqual("went on" in done.stdout, not wrong, done.stderr)
                self.assertEqual(done.returncode == 0, not wrong)
                self.assertIn(wrong or "", done.stderr)


if __name__ == "__main__":
    unittest.main()
