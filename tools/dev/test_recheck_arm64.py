# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Exercise the release recheck's choice of tools, targets, proofs and program, without a real compiler."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "ci/recheck-arm64"


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def script(path, text):
    write(path, "#!/usr/bin/env bash\nset -euo pipefail\n" + text)
    path.chmod(0o755)


def archive(path, files):
    with tempfile.TemporaryDirectory() as folder:
        for name, text in files.items():
            write(Path(folder) / name, text)
        data = subprocess.check_output(["tar", "-C", folder, "-cf", "-", *files])
    path.write_bytes(subprocess.check_output(["zstd", "-qc"], input=data))


@unittest.skipUnless(all(shutil.which(tool) for tool in ("nproc", "sha256sum", "zstd")), "GitHub's machines have all three")
class Recheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        tool = self.root / "tools/ci" / SCRIPT.name
        tool.parent.mkdir(parents=True)
        shutil.copy(SCRIPT, tool)
        for name in ("mktemp", "realpath"):  # macOS's own take no TMPDIR and no -m
            if gnu := shutil.which(f"g{name}"):
                (self.root / name).symlink_to(gnu)
        self.commit = "d" * 40
        script(self.root / "git", f'[[ "$*" = "rev-parse HEAD" ]] && echo {self.commit}\n')
        self.proofs = self.root / "proofs"
        self.proofs.mkdir()
        archive(
            self.root / "tools.tar.zst", {"listing": "listing", "cargo/release/antt": "antt", "cargo/release/antt-core": "core"}
        )
        script(
            self.root / "bazelisk",
            """
if [ "$1" = build ]; then
  [ "${!#}" = //compiler/cli/source-hash:source ]
  [[ " $* " = *" --//bazel:antt=//:build/antt "* ]]
  [ "$(cat build/antt)" = antt ]
  mkdir -p bazel-bin/compiler/cli/source-hash/src
  echo actual > bazel-bin/compiler/cli/source-hash/src/lib.rt
fi
""",
        )
        here = self.root / "rattle/bootstrap/recheck"
        script(
            here / "for-target.sh",
            """
mkdir -p "$3/rattle/bootstrap"
cp -R bootstrap/recheck "$3/rattle/bootstrap"
echo "$1:$2:$4" > "$3/rattle/layout"
echo 'generate_sources() { mkdir -p build/compiler/cli/source-hash/src; }' > "$3/rattle/bootstrap/steps.sh"
""",
        )
        script(
            here / "mir.sh",
            """
cd "$(dirname "$0")/../.."
[ "$(cat "$1")" = listing ]
if [ "${2##*/}" = verified ]; then [ "$(cat build/compiler/cli/source-hash/src/lib.rt)" = actual ]; fi
echo "$(cat layout):$2"
""",
        )
        both = """
[ "$(cat "$ANTT")" = antt ] && [ "$(cat "$ANTT_CORE")" = core ] || exit 3
[ "$KERNEL" = both ]
[ "$RUN_UNDER" = '' ]
[[ $WORK = "$TMPDIR/"* ]]
mkdir "$WORK"
echo "$WORK" >> "$LOCATIONS"
mkdir "$WORK/part.cache"
touch "$WORK/part.cache/answer.oantt"
chmod 555 "$WORK/part.cache"
ln -s "$LINKED" "$WORK/linked"
"""
        script(
            here / "by-compiler/compiler.sh",
            both
            + """
[ "$(cat "$MIR")" = "$1:linux:plain:targets/$1/verified" ]
[ "$(cat "$3")" = "$1:verified:theorem" ] || { echo "wrong compiler proof" >&2; exit 1; }
[ "$(cat "$4")" = "$1:verified:verdict" ]
mkdir -p "$2"
echo "verified $1" > "$2/verified"
""",
        )
        script(
            here / "by-compiler/recheck.sh",
            both
            + """
[ "$2" = cat ]
[ "$(cat "$MIR")" = "$1:${1#*-}:plain:tests/programs/cat" ]
[ "$(cat "$4")" = "$1:cat:theorem" ]
[ "$(cat "$5")" = "$1:cat:verdict" ]
sed "s/^verified //" "$COMPILER/verified" | cmp - "$SAME_AS" || { echo "different program" >&2; exit 1; }
cp "$SAME_AS" "$3"
""",
        )

    def check(self, target, tools="tools.tar.zst"):
        return subprocess.run(
            ["bash", f"tools/ci/{SCRIPT.name}", "check", target, "proofs", tools],
            cwd=self.root,
            env={
                **os.environ,
                "PATH": f"{self.root}:{os.environ['PATH']}",
                "TMPDIR": str(self.root),
                "LINKED": str(self.root / "linked"),
                "WORK": str(self.root),
                "LOCATIONS": str(self.root / "locations"),
            },
            text=True,
            capture_output=True,
        )

    def test_failed_permission_repair_still_tries_to_remove_the_tree(self):
        script(self.root / "find", 'echo "$1" >> "$LOCATIONS"\nexit 1\n')
        failed = self.check("aarch64-linux", "missing/tools.tar.zst")
        self.assertNotEqual(failed.returncode, 0)
        [folder] = (self.root / "locations").read_text().splitlines()
        self.assertEqual(Path(folder).parent, self.root)
        self.assertFalse(Path(folder).exists())

    def test_each_target_needs_its_own_proofs_and_matching_program(self):
        linked = self.root / "linked"
        linked.mkdir(mode=0o555)
        self.addCleanup(linked.chmod, 0o755)
        for target in ("aarch64-macos", "aarch64-linux"):
            for name in ("verified", "cat"):
                files = {f"{i}-{part}": f"{target}:{name}:{part}" for i, part in enumerate(("theorem", "verdict"))}
                archive(self.proofs / f"{name}.tar.zst", files)
            program = self.proofs / "cat"
            write(program, f"{target}\n")
            done = self.check(target)
            self.assertEqual(done.returncode, 0, done.stderr)
            made = self.root / "rattle/build" / target / "cat"
            self.assertEqual(made.read_bytes(), program.read_bytes())
            locations = (self.root / "locations").read_text().splitlines()[-2:]
            self.assertEqual(len(set(locations)), 2)
            self.assertFalse(any(Path(location).parent.exists() for location in locations))
            self.assertEqual(linked.stat().st_mode & 0o200, 0)
            digest = hashlib.sha256(program.read_bytes()).hexdigest()
            compiler = hashlib.sha256(f"verified {target}\n".encode()).hexdigest()
            expected = f"ARM64 recheck {target} commit {self.commit} verified {compiler} cat {digest}\n"
            self.assertIn(expected, done.stdout)
            self.assertEqual((made.parent / "record").read_text(), expected)
            (made.parent / "verified.compiles").touch()
            (made.parent / "verified.sha256").touch()
            self.assertNotEqual(self.check(target, "missing/tools.tar.zst").returncode, 0)
            self.assertFalse(list(made.parent.glob("verified.*")))
            self.assertFalse((made.parent / "record").exists())
            self.assertFalse(made.exists())
            self.assertFalse((made.parent / "verified").exists())
            write(program, "different\n")
            mismatch = self.check(target)
            self.assertNotEqual(mismatch.returncode, 0)
            self.assertIn("different program", mismatch.stderr)
            self.assertNotIn("ARM64 recheck ", mismatch.stdout)
            self.assertFalse(made.exists())
            self.assertFalse((made.parent / "record").exists())
            other = "aarch64-linux" if target.endswith("macos") else "aarch64-macos"
            write(program, f"{other}\n")
            wrong = self.check(other)
            self.assertNotEqual(wrong.returncode, 0)
            self.assertIn("wrong compiler proof", wrong.stderr)
            self.assertNotIn("ARM64 recheck ", wrong.stdout)
