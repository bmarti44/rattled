#!/usr/bin/env python3
"""When a kept image of the compiler serves again, when it is made from source, and what is red."""

import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import unittest
import zipfile
from collections import Counter
from pathlib import Path

import merge

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / "tools/ci"
LIST = "rattle/bootstrap/image/sources"
PIN = "rattle/bootstrap/image/profile.sha256"
SUM = hashlib.sha256(b"counters").hexdigest()
PROFILE = f"image-{SUM}.profdata"
GIT = ["git", "-c", "user.name=test", "-c", "user.email=test", "-c", "commit.gpgsign=false"]
KINDS = ("image", "wide", "")  # the hashes that count what the image is made from
TOOLS = all(shutil.which(it) for it in ("sha256sum", "zstd"))

# Cargo's place is taken by functions of the same names. The image that they make has all that a build would read, also
# a file that the list lacks. `built` counts them.
STEPS = r"""
export CARGO_TARGET_DIR=$PWD/build/cargo
musl=target workspace=build/cargo/image image=build/cargo/target/release/image
lay_out_image() { :; }
require_plain_files() { for file; do test -f "$file" && test ! -L "$file" || return 1; done; }
build_antt() {
  echo antt >> built
  mkdir -p build/cargo/release
  { echo fresh; cat ../antt/program; } > build/cargo/release/antt
}
generate_sources() {
  local antt=build/cargo/release/antt
  [ -e "$antt" ] || antt=build/kept/antt
  grep -q poison "$antt" && touch ran-anothers-antt
  mkdir -p build/compiler
  if grep -q others "$antt"; then echo others; else echo sources; fi > build/compiler/file
}
compile_with_prover() { echo shims > build/stage2/antt.shims; echo "${IMPORTS:-imports}" > build/stage2/rattle.imports; }
build_image() {
  echo image >> built
  mkdir -p "$CARGO_TARGET_DIR/target/release" "$workspace"
  echo 'Compiling antt-facade '
  if [ "${2:-}" ]; then
    (cd "$workspace" && RATTLED_STAGE2="$OLDPWD/$2" bash "$OLDPWD/bootstrap/for-musl.sh" true --crate-name image)
  else
    cp build/stage2/{antt.shims,rattle.imports} "$workspace"
  fi
  if [ "${DAMAGE_COPY:-}" ]; then echo bad > "$workspace/$DAMAGE_COPY"; fi
  cat ../antt/{listed,forgotten} "$workspace"/{antt.shims,rattle.imports} > "$CARGO_TARGET_DIR/target/release/image"
}
optimize() { :; }
link() { cat "$5" > "$2/$3"; }
"""


def commit(folder, **files):
    for name, text in files.items():
        file = Path(folder, name)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    for words in (["add", "--all"], ["commit", "--quiet", "--allow-empty", "--message", "one"]):
        subprocess.run([*GIT, *words], cwd=folder, check=True)


def key(folder, kind, tools=CI):
    return subprocess.run([tools / "compiler-inputs", kind], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def sources():
    """What the list has, as the repository names it."""
    return {line.split()[0] for line in (ROOT / LIST).read_text().splitlines() if line and line[0] != "#"}


def filters():
    text = (ROOT / ".github/workflows/compiler.yml").read_text(encoding="utf-8")
    return [entry.strip().strip('"') for entry in text.partition("    paths: [")[2].partition("]")[0].split(",")]


def publishes(path):
    """Whether an edit of it on main starts the workflow Compiler, as GitHub decides it: of all that match, the last counts."""
    ways = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*"}

    def matches(pattern):
        return re.fullmatch("".join(ways.get(word, re.escape(word)) for word in re.split(r"(\*\*/|\*\*|\*)", pattern)), path)

    found = [one for one in filters() if matches(one.removeprefix("!"))]
    return bool(found) and not found[-1].startswith("!")


class Image(unittest.TestCase):
    def test_only_what_the_list_names_changes_the_exact_hash(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([*GIT, "init", "--quiet"], cwd=folder, check=True)
            link = Path(folder, "antt/crates/a/src/linked.rs")
            link.parent.mkdir(parents=True)
            link.symlink_to("../../../third_party/x/linked.rs")
            commit(folder, **{"antt/third_party/x/linked.rs": "one", "antt/crates/a/src/lib.rs": "one"})
            self.assertEqual(key(folder, "image"), key(folder, "wide"))  # nothing says what the image is made from
            # The finished compiler serves again by the hash with no name. What the image is made from counts there wherever it is.
            commit(folder, **{LIST: f"# a comment\n\nantt/crates/a/src\nx/facade/src  facade/src\nantt/.cargo  -\n{LIST}  -\n"})
            seen = {kind: {key(folder, kind)} for kind in KINDS}
            self.assertFalse(seen["image"] & (seen["wide"] | seen[""]))
            for number, (name, exact) in enumerate(
                (
                    ("antt/crates/a/src/lib.rs", True),
                    ("antt/crates/a/src/new.txt", True),
                    ("antt/third_party/x/linked.rs", True),
                    ("x/facade/src/lib.rs", True),  # where nothing else looks
                    ("x/facade/src/notes.md", True),  # a source may include it
                    ("x/facade/src/tests/a.rs", True),
                    ("antt/.cargo/config.toml", True),  # it wasn't there before
                    (LIST, True),
                    ("antt/crates/a/tests/a.rs", False),
                    ("antt/crates/b/src/lib.rs", False),
                    ("antt/rust-toolchain.toml", False),  # which this list lacks
                    ("rattle/bootstrap/steps.sh", False),
                    ("rattle/bootstrap/image.sh", False),
                    ("rattle/.bazelrc", False),
                )
            ):
                text = Path(folder, LIST).read_text() + "\n" if name == LIST else str(number)
                commit(folder, **{name: text})
                for kind, changes in (("image", exact), ("wide", True), ("", True)):
                    self.assertEqual(key(folder, kind) not in seen[kind], changes, f"{kind}: {name}")
                    seen[kind].add(key(folder, kind))
            before = key(folder, "image"), key(folder, "wide")
            commit(folder, **{"antt/docs/a.md": "x", "rattle/compiler/x.rt": "x"})
            self.assertEqual((key(folder, "image"), key(folder, "wide")), before)

    def test_a_link_to_a_folder_is_no_source(self):
        """The image's build follows every link, also those in a folder behind another one. Git follows only the first. And an edit
        of what is on the way has to publish a compiler, as one of the source does. So nothing may be on the way."""
        listed = "antt/crates/a/src\nx/facade/src  facade/src\nx/absent/settings  -\n"
        sources = {"antt/crates/a/src/lib.rs": "a", "x/facade/src/lib.rs": "x", "far/off.rs": "one", "far/deep/er.rs": "one"}
        sources |= {"antt/far/off.rs": "one"}
        for case, links, files, refused in (
            ("to a file", {"x/facade/src/off.rs": "../../../antt/far/off.rs"}, {}, None),
            ("to a source", {"antt/crates/a/src/off.rs": "../../../../x/facade/src/lib.rs"}, {}, None),
            ("to a file elsewhere", {"x/facade/src/off.rs": "../../../far/off.rs"}, {}, "x/facade/src/off.rs"),
            (
                "to a link to a file",
                {"x/facade/src/off.rs": "lib.rs", "x/facade/src/lib.rs": "../../../antt/far/off.rs"},
                {},
                "x/facade/src/off.rs",
            ),
            (
                "to a file, through a folder's link",
                {"x/facade/src/off.rs": "../../../antt/way/off.rs", "antt/way": "far"},
                {},
                "x/facade/src/off.rs",
            ),
            # Git leaves out `way/..` before it looks for the file, and a build leaves the folder that `way` leads to.
            (
                "to a file, past a folder's link",
                {"x/facade/src/off.rs": "../../../antt//way/../off.rs", "antt/way": "../docs/deep"},
                {"antt/off.rs": "one", "docs/off.rs": "one", "docs/deep/er.rs": "one"},
                "x/facade/src/off.rs",
            ),
            (
                "to a file, past a link with a space",
                {"x/facade/src/off.rs": "../../../antt/way to/../off.rs", "antt/way to": "../docs/deep"},
                {"antt/off.rs": "one", "docs/off.rs": "one", "docs/deep/er.rs": "one"},
                "x/facade/src/off.rs",
            ),
            ("to a file, past a folder", {"x/facade/src/off.rs": "../../../antt/far/../far/off.rs"}, {}, None),
            # Its folder is counted. What the link in there leads to isn't.
            ("to a folder", {"x/facade/src/way": "../../../near", "near/off.rs": "../far/off.rs"}, {}, "x/facade/src/way"),
            ("to a folder of files alone", {"antt/crates/a/src/deep": "../../../../far"}, {}, "antt/crates/a/src/deep"),
            ("to a link to a folder", {"x/facade/src/way": "../../on", "x/on": "../far"}, {}, "x/facade/src/way"),
            ("out of the repository", {"x/facade/src/way.rs": "/etc/hosts"}, {}, "x/facade/src/way.rs"),
            ("to nothing", {"x/facade/src/way.rs": "gone.rs"}, {}, "x/facade/src/way.rs"),
            ("above a source", {"x/facade": "../y/facade"}, {"y/facade/src/lib.rs": "x"}, "x/facade"),
            ("at the top", {"x": "y"}, {"y/facade/src/lib.rs": "x"}, "x"),
            ("above what may be absent", {"x/absent": "../far"}, {}, "x/absent"),
            ("a source itself", {"x/facade/src": "../../far"}, {}, "x/facade/src"),
            ("the list itself", {LIST: "../../../list"}, {"list": listed}, LIST),
            ("above the list", {"rattle/bootstrap": "../started"}, {"started/image/sources": listed}, LIST),
        ):
            with self.subTest(case), tempfile.TemporaryDirectory() as folder:
                subprocess.run([*GIT, "init", "--quiet"], cwd=folder, check=True)
                behind = tuple(f"{name}/" for name in links)
                for name, target in links.items():
                    Path(folder, name).parent.mkdir(parents=True, exist_ok=True)
                    Path(folder, name).symlink_to(target)
                kept = {LIST: listed, **sources, **files}
                commit(folder, **{name: text for name, text in kept.items() if name not in links and not name.startswith(behind)})
                for kind in KINDS:
                    done = subprocess.run([CI / "compiler-inputs", kind], cwd=folder, capture_output=True, text=True)
                    self.assertEqual((done.returncode != 0, not done.stdout), (bool(refused),) * 2, done.stderr)
                    self.assertRegex(done.stderr, f"^error: {re.escape(refused)} .*\n$" if refused else "^$")
                self.assertTrue(key(folder, "antt"))  # which is made from nothing of this
                if not refused:
                    before = [key(folder, kind) for kind in KINDS]
                    Path(folder, *links).write_text("two")  # into the file where it leads
                    commit(folder)
                    for one, kind in zip(before, KINDS):
                        self.assertNotEqual(key(folder, kind), one, kind)

    def test_another_recipe_changes_the_wide_hash_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            tools, checkout = Path(folder, "tools"), Path(folder, "checkout")
            checkout.mkdir()
            tools.mkdir()
            subprocess.run([*GIT, "init", "--quiet"], cwd=checkout, check=True)
            commit(checkout, **{LIST: "antt/a\n", "antt/a": "one"})
            for name in ("compiler-inputs", "get-compiler", "earlier.py"):
                shutil.copy(CI / name, tools)
            hashes = {kind: {key(checkout, kind, tools)} for kind in ("image", "wide")}
            for name in ("get-compiler", "earlier.py"):
                with (tools / name).open("a") as file:
                    file.write("\n# x\n")
                for kind, found in hashes.items():
                    found.add(key(checkout, kind, tools))
        self.assertEqual({kind: len(found) for kind, found in hashes.items()}, {"image": 1, "wide": 3})

    def test_the_list_has_every_crate_that_the_image_needs(self):
        lines = [line.split() for line in (ROOT / LIST).read_text().splitlines() if line and line[0] != "#"]
        kept = [(source, place) for source, place in (it if len(it) == 2 else it * 2 for it in lines) if place != "-"]
        places = {place: source for source, place in kept}
        self.assertEqual(len(places), len(kept))
        # Of the folders that could have sources, ./dev merge asks for a run of all tests only if one of these changes.
        self.assertEqual([it[0] for it in lines if not it[0].startswith((".cargo", "antt/", "rattle/"))], [])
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
        # Cargo would run this one without being told, but only if it is copied.
        self.assertEqual("build.rs" in places, (ROOT / "rattle/bootstrap/image/build.rs").exists())
        scripts = {LIST, PIN, "rattle/bootstrap/image.sh", "rattle/bootstrap/for-musl.sh", "rattle/bazel/rust.bzl"}
        settings = {".cargo", "antt/.cargo", "antt/rust-toolchain", "antt/rust-toolchain.toml"}
        self.assertEqual(scripts | settings, {it[0] for it in lines if it[-1] == "-"})

    def test_a_change_of_any_source_publishes_a_compiler(self):
        """The workflow leaves out some endings and folders, but not where the list has them. Else main would have a compiler that
        nobody published, and each run would make it again."""
        for path, expected in (
            ("rattle/compiler/cli/rattle/src/lib.rt", True),
            ("rattle/docs/a.rt", False),
            ("rattle/tests/a.rt", False),
            ("rattle/compiler/cli/tests/deep/a.rt", False),
            ("rattle/compiler/README.md", False),
            ("antt/README.md", False),
            ("docs/a.txt", False),
        ):
            self.assertEqual(publishes(path), expected, path)
        # What each of them leaves out, as it would be in a folder of the list: `x.md`, `docs/x`, `tests/x`, `seed`...
        left_out = {"/".join(one.split("/")[-2 if one.endswith("/**") else -1 :]) for one in filters() if one.startswith("!")}
        left_out = {name.removeprefix("!").replace("**", "x") for name in left_out}
        self.assertLessEqual({"x.md", "docs/x", "examples/x", "tests/x", "recheck/x", "seed"}, left_out)
        self.assertGreater(len(sources()), 50)
        for source in sorted(sources()):
            self.assertTrue(publishes(source) or (ROOT / source).is_dir() or source == ".cargo", source)
            if (ROOT / source).is_dir() or Path(source).name == ".cargo":  # which isn't there today
                for name in ("x.rs", *sorted(left_out)):
                    self.assertTrue(publishes(f"{source}/{name}"), f"{source}/{name}")

    def test_a_source_leads_only_to_what_publishes_a_compiler_and_needs_all_tests(self):
        """An edit of the file that a link leads to changes the compiler. So ./dev merge has to ask for all tests, and main has to
        get a compiler published."""
        found = [it for source in sources() for it in ((ROOT / source), *(ROOT / source).rglob("*")) if it.is_symlink()]
        self.assertGreater(len(found), 5)
        for link in found:
            target = os.path.normpath(link.relative_to(ROOT).parent / os.readlink(link))
            self.assertTrue(link.is_file() and link.resolve() == ROOT.resolve() / target, link)
            self.assertTrue(publishes(target) and target.startswith(merge.TESTED), link)
        listed, link = "x/facade/src  facade/src\n", "x/facade/src/linked.rs"
        places = ("antt/third_party/x/a.rs", "antt/tests/a.rs", "x86-model/a.rs", "rattle/compiler/a.rs", ".cargo/a.toml")
        places += (
            "rattle/docs/linked.md",
            "rattle/docs/a.rs",
            "rattle/examples/a.rs",
            "rattle/tests/a.rs",
            "rattle/x/tests/y/a.rs",
        )
        places += ("rattle/bootstrap/seed", "rattle/bootstrap/recheck/a.rs", "rattle/rattle-run", "rattle/verdict.sh")
        places += ("antt/docs/a.md", "antt/a.md", "docs/input.rs", "tools/ci/a.rs", "tools/dev/a.rs", "antto/a.rs", "a.rs")
        taken = []
        for place in places:
            with self.subTest(place), tempfile.TemporaryDirectory() as folder:
                subprocess.run([*GIT, "init", "--quiet"], cwd=folder, check=True)
                Path(folder, link).parent.mkdir(parents=True)
                Path(folder, link).symlink_to(f"../../../{place}")
                commit(folder, **{LIST: listed, place: "one"})
                ended = {
                    subprocess.run([CI / "compiler-inputs", kind], cwd=folder, capture_output=True).returncode for kind in KINDS
                }
                self.assertEqual(ended, {0 if publishes(place) and place.startswith(merge.TESTED) else 1})
                taken += [place] * (ended == {0})
        self.assertEqual(taken, [*places[:5]])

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

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_only_the_x86_release_image_gets_v3_and_four_elaborator_units(self):
        # Capture the complete invocation on a Mac too, where env -C may be missing.
        script = r"""
        mkdir -p build/stage2
        touch build/stage2/{antt.shims,rattle.imports}
        require_listed_sources() { :; }
        unset CARGO_HOME RUSTUP_HOME
        PATH=$PATH HOME=/example JOBS=4
        env() {
          [[ $1 == -i && $2 == -C && $3 == ../antt && $4 == "PATH=$PATH" && $5 == HOME=/example ]] || exit 1
          printf '%s\0' "${@:6}" ''
        }
        build_image
        build_image release
        build_image release build/early
        build_image quick
        musl=aarch64-unknown-linux-musl
        build_image
        printf '%s' "$RUSTFLAGS"
        """
        with tempfile.TemporaryDirectory() as folder:
            files = {PIN: SUM + "\n", f"rattle/build/profiles/{PROFILE}": "counters"}
            done = self.layout(folder, "antt/Cargo.lock Cargo.lock\n", script, **files)
            root = Path(folder, "rattle").resolve()
        self.assertEqual(done.returncode, 0, done.stderr)
        expected = []
        for profile, arch, early in (
            ("release", "x86_64", False),
            ("release", "x86_64", False),
            ("release", "x86_64", True),
            ("quick", "x86_64", False),
            ("release", "aarch64", False),
        ):
            tuned = arch == "x86_64" and profile == "release"
            expected += [
                f"RUSTFLAGS=-Ctarget-cpu=x86-64-v3 -Cx -Cllvm-args=-pgso=false -Cprofile-use={PROFILE}"
                if tuned
                else "RUSTFLAGS=-Cx",
                f"RUSTC_WRAPPER={root}/bootstrap/for-musl.sh",
            ]
            if tuned:
                expected += [f"RATTLED_PROFILE_DIR={root}/build/cargo/image"]
            if early:
                expected += [f"RATTLED_STAGE2={root}/build/early"]
            expected += [
                "cargo",
                "rustc",
                "--profile",
                profile,
                "--jobs",
                "4",
                "--offline",
                "--target",
                f"{arch}-unknown-linux-musl",
                "--target-dir",
                f"{root}/build/cargo",
            ]
            if tuned:
                expected += ["--config", "profile.release.package.antt-elab.codegen-units=4"]
            expected += [
                "--manifest-path",
                f"{root}/build/cargo/image/Cargo.toml",
                "--bin",
                "image",
                "--",
                "-Lnative=.",
                "-Clink-arg=--build-id=sha1",
                "",
            ]
        self.assertEqual(done.stdout.split("\0"), [*expected, "-Cx"])

    def test_profile_pin_changes_all_three_keys_but_not_standalone_antt(self):
        self.assertRegex((ROOT / PIN).read_bytes(), rb"\A[0-9a-f]{64}\n\Z")
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([*GIT, "init", "--quiet"], cwd=folder, check=True)
            commit(folder, **{LIST: (ROOT / LIST).read_text(), PIN: "a" * 64 + "\n"})
            was = {kind: key(folder, kind) for kind in (*KINDS, "antt")}
            commit(folder, **{PIN: SUM + "\n"})
            self.assertEqual({kind for kind, old in was.items() if key(folder, kind) != old}, set(KINDS))

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_profile_download_offline_copy_and_record(self):
        with tempfile.TemporaryDirectory() as folder:
            script = """
            mkdir -p build/cargo/image/facade/src
            touch build/cargo/image/facade/src/lib.rs
            curl() { echo "${!#}" >&2; printf counters; }
            image_profile
            curl() { exit 22; }
            rm "$workspace/$profile"
            image_profile
            printf 'image: %s %s\\n' "$PWD/$workspace/facade/src/lib.rs" "$PWD/$workspace/$profile" > image.d
            require_listed_sources image.d "$profile"
            """
            done = self.layout(folder, "", script, **{PIN: SUM + "\n"})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stderr.strip(), f"https://github.com/bmarti44/rattled/releases/download/toolchain/{PROFILE}")
            for path in ("profiles", "cargo/image"):
                self.assertEqual(Path(folder, "rattle/build", path, PROFILE).read_bytes(), b"counters")
            missing = 'echo "image: $PWD/$workspace/facade/src/lib.rs" > image.d; require_listed_sources image.d ' + PROFILE
            done = self.layout(folder, "", missing)
            self.assertNotEqual(done.returncode, 0)
            self.assertIn(PROFILE, done.stderr)

    def test_profile_size_limit_includes_exactly_64_mib(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "rattle/profile")
            file.parent.mkdir()
            with file.open("wb") as stream:
                for extra in (0, 1):
                    stream.truncate((64 << 20) + extra)
                    done = self.layout(folder, "", "require_profile_size profile")
                    self.assertEqual(done.returncode, extra, done.stderr)
            self.assertIn("64 MiB", done.stderr)

    def test_profile_cache_never_follows_a_linked_directory(self):
        for hit in (False, True):
            with self.subTest(hit=hit), tempfile.TemporaryDirectory() as folder:
                files = {PIN: SUM + "\n"}
                if hit:
                    files[f"rattle/elsewhere/{PROFILE}"] = "counters"
                script = """
                mkdir -p build/cargo/image elsewhere
                ln -s ../elsewhere build/profiles
                curl() { printf counters; }
                image_profile
                """
                done = self.layout(folder, "", script, **files)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("build/profiles", done.stderr)
                self.assertEqual(sorted(p.name for p in Path(folder, "rattle/elsewhere").iterdir()), [PROFILE] if hit else [])

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_profile_cache_is_published_only_by_rename(self):
        with tempfile.TemporaryDirectory() as folder:
            script = """
            mkdir -p build/cargo/image
            curl() { printf counters; }
            mv() { return 39; }
            image_profile
            """
            done = self.layout(folder, "", script, **{PIN: SUM + "\n"})
            self.assertEqual(done.returncode, 39, done.stderr)
            self.assertEqual(list(Path(folder, "rattle/build/profiles").iterdir()), [])

    def test_wrong_or_missing_profile_never_gets_to_cargo(self):
        for pin, fetch, cached, error in (
            ("broken", "exit 22", None, "profile.sha256"),
            (SUM + "\nother", "exit 22", None, "profile.sha256"),
            (SUM, "printf partial; return 22", None, "download"),
            (SUM, "printf other", None, "SHA-256"),
            (SUM, "exit 22", "other", "SHA-256"),
        ):
            with self.subTest(error, cached=cached), tempfile.TemporaryDirectory() as folder:
                files = {PIN: pin + "\n"}
                if cached:
                    files[f"rattle/build/profiles/{PROFILE}"] = cached
                script = f"""
                curl() {{ {fetch}; }}
                mkdir -p build/stage2
                touch build/stage2/{{antt.shims,rattle.imports}}
                env() {{ echo cargo; exit 0; }}
                build_image
                """
                done = self.layout(folder, "antt/Cargo.lock Cargo.lock\n", script, **files)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(error, done.stderr)
                self.assertNotIn("cargo", done.stdout)
                if not cached:
                    self.assertFalse(list(Path(folder, "rattle/build/profiles").glob("*")))

    def test_only_rustc_gets_the_absolute_profile_path(self):
        wrapper = ROOT / "rattle/bootstrap/for-musl.sh"
        for crate in ("image", "antt_elab"):
            cmd = ["bash", wrapper, "printf", "%s\\n", "--crate-name", crate, f"-Cprofile-use={PROFILE}"]
            done = subprocess.run(
                cmd, env={**os.environ, "RATTLED_PROFILE_DIR": "/a & b"}, capture_output=True, text=True, check=True
            )
            self.assertEqual(
                done.stdout.splitlines(), ["--crate-name", crate, f"-Cprofile-use=/a & b/{PROFILE}", "-Clinker=rust-lld"]
            )

    def test_the_final_crate_keeps_memcpy_at_the_baseline(self):
        # Stand in for rustc, after the real wrapper has handled both target and linker.
        wrapper = ROOT / "rattle/bootstrap/for-musl.sh"
        v3 = "-Ctarget-cpu=x86-64-v3"
        baseline = "-Ctarget-cpu=x86-64"
        split = ["-C", "target-cpu=x86-64-v3"]
        long = ["--codegen=target-cpu=x86-64-v3"]
        target = ["--target", "x86_64-unknown-linux-musl"]
        for name, options, last in (
            ("image", [v3], [baseline]),
            ("image", split, [baseline]),
            ("image", long, [baseline]),
            ("image", [v3, *split], [baseline]),
            ("antt_facade", [v3], []),
            ("image", [], []),
        ):
            prefix = ["--crate-name", name, "--emit=dep-info,link", *target]
            cmd = ["bash", wrapper, "printf", "%s\\n", *prefix, *options, "link-arg=-Wl,--as-needed"]
            done = subprocess.run(cmd, capture_output=True, text=True, check=True)
            self.assertEqual(done.stdout.splitlines(), [*prefix, *options, "link-arg=--as-needed", "-Clinker=rust-lld", *last])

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

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_a_kept_image_serves_only_where_a_second_job_makes_it_again(self):
        with tempfile.TemporaryDirectory() as folder, concurrent.futures.ThreadPoolExecutor(8) as pool:
            cases = {}
            # What the commit changes since the compiler that was published last, the mode, what an earlier run left,
            # whether Cargo makes an image and an AnTT, and what the script says if it fails.
            elsewhere, facade, near = {"rattle/x.rt": "new"}, {"antt/listed": "new"}, {"antt/tests": "new"}
            forgotten, program = {"antt/forgotten": "new"}, {"antt/program": "new"}
            for mode in ("", "release", "trial", "finished", "compare"):
                cases[f"{mode}: nothing that counts"] = elsewhere, mode, None, "", None
                cases[f"{mode}: a source"] = facade, mode, None, "antt image", None
            for change in (near, program):
                for mode in ("", "release", "compare"):
                    cases[f"{mode}: {[*change]}"] = change, mode, None, "antt image", None
                for mode in ("trial", "finished"):
                    cases[f"{mode}: {[*change]}"] = change, mode, None, "antt", None
            cases["finished: a source, as in an earlier run"] = facade, "finished", "same", "antt", None
            cases["finished: it was made from something else"] = facade, "finished", "other", "antt image", None
            cases["finished: a source, and something near it has changed since"] = facade, "finished", "near", "antt image", None
            cases["finished: it lacks a file"] = facade, "finished", "partial", "antt image", None
            cases["compare: a source, as in an earlier run"] = facade, "compare", "same", "antt image", None
            cases["release: a source, as in an earlier run"] = facade, "release", "same", "antt image", None
            # The two planted faults. The job that the tests take their compiler from doesn't see them.
            list_lacks = "isn't the one that rattle-last has"
            cases["finished: the list lacks a file"] = forgotten, "finished", None, "antt", None
            cases["compare: the list lacks a file"] = forgotten, "compare", None, "antt image", list_lacks
            cases["finished: another recipe"] = {}, "finished", "recipe", "antt", None
            cases["compare: another recipe"] = {}, "compare", "recipe", "antt image", list_lacks
            # The published AnTT writes other sources than the fresh one. So the early image doesn't count, and the one that is
            # made in its place is compared too.
            late = "Making stage 2 again"
            cases["compare: a source, and the early image doesn't count"] = facade, "compare", "others", "antt image", None
            cases["compare: the list lacks a file, seen late"] = forgotten, "compare", "others", "antt image", list_lacks
            work = {
                case: pool.submit(self.get_compiler, Path(folder, str(n)), *it[:3]) for n, (case, it) in enumerate(cases.items())
            }
            for case, (_, mode, earlier, builds, fault) in cases.items():
                done, checkout, asked, first, now = work[case].result()
                with self.subTest(case):
                    said = done.stdout + done.stderr
                    self.assertEqual(done.returncode != 0, bool(fault), said)
                    self.assertIn(fault or "", said)
                    self.assertEqual(late in said, earlier == "others", said)
                    built = checkout / "rattle/built"
                    self.assertEqual(" ".join(sorted(set(built.read_text().split()))) if built.exists() else "", builds, said)
                    self.assertFalse((checkout / "rattle/ran-anothers-antt").exists())
                    if mode not in ("trial", "finished"):
                        self.assertNotIn("parts", asked)
                    if fault:
                        continue
                    kept = checkout / "rattle/build/kept"
                    if mode in ("trial", "finished"):  # a later run finds it under the first hash
                        self.assertEqual((kept / "inputs").read_text().strip(), key(checkout, "image"))
                        # The second is that of the commit that the image was made from, and the program goes with it.
                        own = "image" in builds or (mode == "finished" and earlier == "same")
                        self.assertEqual((kept / "wide").read_text(), now if own else first)
                        self.assertEqual((kept / "antt").read_text().split()[0], "fresh" if own else "published")
                    self.assertFalse([it for it in kept.iterdir() if "poison" in it.read_text()])
                    self.assertTrue((kept / "antt").exists())

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_the_first_job_uses_both_fresh_inputs_even_when_the_published_ones_differ(self):
        for stale in (None, "antt.shims", "rattle.imports"):
            with self.subTest(stale), tempfile.TemporaryDirectory() as folder:
                done, checkout, _, _, _ = self.get_compiler(Path(folder), {"antt/listed": "new\n"}, "finished", None, stale)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertIn("reproduced the sources", done.stdout)
                root = checkout / "rattle"
                self.assertEqual(Counter((root / "built").read_text().split()), {"antt": 1, "image": 1})
                for name in ("rattle", "kept/image"):
                    self.assertEqual((root / "build" / name).read_text(), "new\nold\nshims\nimports\n")
                for name in ("antt.shims", "rattle.imports"):
                    self.assertEqual((root / "build/kept" / name).read_bytes(), (root / "build/stage2" / name).read_bytes())
                self.assertEqual((root / "build/kept/antt").read_text(), "fresh\nold\n")

    @unittest.skipUnless(TOOLS, "GitHub's machines have them")
    def test_a_different_copy_of_either_input_stops_the_first_job(self):
        for damage in ("antt.shims", "rattle.imports"):
            with self.subTest(damage), tempfile.TemporaryDirectory() as folder:
                made = self.get_compiler(Path(folder), {"antt/listed": "new"}, "finished", None, damage=damage)
                done, checkout = made[:2]
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("used different files from stage 2", done.stderr)
                self.assertFalse((checkout / "rattle/build/rattle").exists())

    def get_compiler(self, folder, change, mode, earlier, stale=None, damage=""):
        checkout, release, bin, tools = (folder / it for it in ("checkout", "release", "bin", "tools"))
        for it in (checkout, release, bin, tools):
            it.mkdir(parents=True)
        subprocess.run([*GIT, "init", "--quiet"], cwd=checkout, check=True)
        first = {"antt/listed": "old\n", "antt/forgotten": "old\n", "antt/program": "old\n", "rattle/bootstrap/steps.sh": STEPS}
        first["rattle/bootstrap/for-musl.sh"] = (ROOT / "rattle/bootstrap/for-musl.sh").read_text()
        commit(checkout, **first, **{LIST: f"antt/listed\n{LIST} -\n", "rattle/bootstrap/mounts/generate.sh": "#!/bin/sh\n"})
        (checkout / "rattle/bootstrap/mounts/generate.sh").chmod(0o755)

        def image():
            return "".join((checkout / "antt" / it).read_text() for it in ("listed", "forgotten")) + "shims\nimports\n"

        def parts():
            return {"inputs": key(checkout, "image") + "\n", "wide": key(checkout, "wide") + "\n", "image": image()}

        # What the workflow Compiler published for the first commit.
        program = "published, writes others\n" if earlier == "others" else "published\n"
        files = {**parts(), "antt": program, "antt.shims": "shims\n", "rattle.imports": "imports\n"}
        if stale:
            files[stale] = "different\n"
        with tarfile.open(folder / "kept.tar", "w") as packed:
            for name, text in files.items():
                (release / name).write_text(text)
                packed.add(release / name, name)
        (release / "rattle").write_text("the last compiler")
        for source, name in ((folder / "kept.tar", "rattle-last.kept.tar.zst"), (release / "rattle", "rattle-last.zst")):
            subprocess.run(["zstd", "-q", source, "-o", release / name], check=True)
        digest = hashlib.sha256((release / "rattle").read_bytes()).hexdigest()
        (release / "rattle-last.sha256").write_text(f"{digest}  rattle  first\n")

        for name in ("compiler-inputs", "get-compiler", "earlier.py"):
            shutil.copy(CI / name, tools)
        if earlier == "recipe":
            script = (tools / "get-compiler").read_text()
            source = "source bootstrap/steps.sh\n"
            self.assertEqual(script.count(source), 1)
            other = 'eval "$(declare -f build_image | sed "s/^build_image/usual_image/")"\nbuild_image() {\n  usual_image\n'
            script = script.replace(source, f'{source}{other}  echo quick >> "$CARGO_TARGET_DIR/target/release/image"\n}}\n')
            (tools / "get-compiler").write_text(script)
        commit(checkout, **change)
        now = key(checkout, "wide", tools) + "\n"
        # What an earlier run of the branch left for this commit. Its AnTT and its other files must never count.
        left = {**parts(), "antt": "poison", "antt.shims": "shims\n", "rattle.imports": "imports\n", "x": "poison"}
        if earlier == "other":
            left["rattle.imports"] = "others\n"
        if earlier == "near":
            left["wide"] = "0" * 16 + "\n"
        if earlier == "partial":
            del left["wide"]
        with zipfile.ZipFile(folder / "7.zip", "w") as packed:
            for name, text in left.items():
                packed.writestr(name, text)
        digest = f"sha256:{hashlib.sha256((folder / '7.zip').read_bytes()).hexdigest()}"
        run = {"head_repository_id": 1, "repository_id": 1, "id": 70}
        found = (
            [{"id": 7, "digest": digest, "expired": False, "workflow_run": run}]
            if earlier not in (None, "recipe", "others")
            else []
        )
        (folder / "list").write_text(json.dumps({"artifacts": found}))
        (bin / "gh").write_text(f"""#!/bin/bash
case "$1 $2" in
  "release view") echo rattle-last ;;
  "release download") cp "{release}/${{@: -1}}" "${{@: -3:1}}" ;;
  *artifacts/7/zip) cat "{folder}/7.zip" ;;
  *artifacts\\?name=parts-*) echo "$2" >> "{folder}/asked"; cat "{folder}/list" ;;
  *artifacts\\?name=*) echo '{{"artifacts": []}}' ;;
  *) exit 1 ;;
esac
""")
        for name in ("rustup", "cargo", "renice"):
            (bin / name).write_text("#!/bin/sh\n")
        for it in bin.iterdir():
            it.chmod(0o755)
        if install := shutil.which("ginstall"):  # macOS's own can't make folders
            (bin / "install").symlink_to(install)
        settings = {**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "a/b"}
        settings["DAMAGE_COPY"] = damage
        words = [mode, "rattle-last"] if mode == "compare" else [mode]
        command = ["bash", tools / "get-compiler", checkout, *words]
        done = subprocess.run(command, env=settings, capture_output=True, text=True, timeout=60)
        asked = folder / "asked"
        return done, checkout, asked.read_text() if asked.exists() else "", files["wide"], now


if __name__ == "__main__":
    unittest.main()
