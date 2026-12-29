# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Build an edited compiler on a Mac. Its programs run here, and the proofs still run on Linux."""

import contextlib
import functools
import os
import platform
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pinned


def resolved(path, *, strict=True):
    """A symlink loop is a failed check, including on Python 3.9 where it raises RuntimeError."""
    try:
        destination = path.resolve(strict=strict)
    except RuntimeError as trouble:
        raise ValueError(f"cannot resolve {path}: {trouble}") from trouble
    # With a missing directory before "..", newer Python can leave a loop unresolved.
    if not strict and destination.is_symlink():
        raise ValueError(f"cannot resolve {path}: symlink loop")
    return destination


def copy_sources(tree, folder):
    """Include edits that aren't committed and keep links between source folders. Leave out ignored builds."""

    @functools.cache
    def through_link(directory):
        # Git still lists a moved folder's old files when a link has taken its place in the working tree.
        return directory != tree.root and (through_link(directory.parent) or directory.is_symlink())

    for name in tree.names("ls-files", "--cached", "--others", "--exclude-standard"):
        source, target = tree.root / name, folder / name
        if through_link(source.parent):
            continue
        if source.is_symlink():
            try:
                destination = resolved(source)
            except FileNotFoundError:
                # A file the author removed can leave a relative link dangling. Copy the link as it is.
                destination = resolved(source, strict=False)
            if Path(os.readlink(source)).is_absolute() or not destination.is_relative_to(tree.root):
                raise ValueError(f"{name} would lead out of the copy")
        elif not source.is_file():
            continue  # removed in the working tree
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=False)
    # run.py changes two rules in this copy, even if the author keeps the sources read-only.
    for name in ("rattle/bazel/rules.bzl", "rattle/tests/defs.bzl"):
        rule = folder / name
        if rule.is_file():
            target = resolved(rule)
            if not target.is_relative_to(folder):
                raise ValueError(f"{name} would lead out of the copy")
            target.chmod(target.stat().st_mode | stat.S_IWUSR)


def environment(scratch):
    """Give every invocation, even those in whole.sh and run.py, this copy's own Bazel output base."""
    if not os.environ.get("PATH"):
        raise FileNotFoundError("--mac-compiler needs bazelisk on PATH")
    tools = pinned.environment()
    env = {key: tools[key] for key in ("PATH", "HOME", "USER", "CARGO_HOME", "RUSTUP_HOME") if key in tools}
    host = shutil.which("bazelisk", path=env["PATH"])
    if not host:
        raise FileNotFoundError("--mac-compiler needs bazelisk on PATH")
    # Keep the caller's Bazelisk and startup files. run.py links the first bazelisk on PATH before narrowing it.
    wrapper = scratch / "bin/bazelisk"
    wrapper.parent.mkdir()
    command = shlex.join([os.path.abspath(host), f"--output_base={scratch / 'bazel'}"])
    wrapper.write_text(f'#!/bin/sh\nexec {command} "$@"\n', encoding="utf-8")
    wrapper.chmod(0o700)
    env["PATH"] = f"{wrapper.parent}{os.pathsep}{env['PATH']}"
    env.update(TMPDIR=str(scratch), TEST_TMPDIR=str(scratch))
    return env


def step(command, cwd, env):
    """The failure and its output, or None."""
    words = shlex.join(map(str, command))
    print(f"== {words}", flush=True)
    start = time.monotonic()
    try:
        result = subprocess.run(
            command, cwd=cwd, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"
        )
    except subprocess.CalledProcessError as trouble:
        return str(trouble), trouble.stdout
    except OSError as trouble:
        return f"{words}: {trouble}", None
    if result.stdout:
        print(result.stdout.rstrip() if command[-1] == "--version" else "\n".join(result.stdout.splitlines()[-3:]))
    print(f"  {time.monotonic() - start:.1f} seconds", flush=True)
    return None


@contextlib.contextmanager
def workspace():
    """Remove even read-only Bazel outputs without changing the files to which they link."""
    with tempfile.TemporaryDirectory() as folder:
        scratch = resolved(Path(folder))
        try:
            yield scratch
        finally:
            # On Python 3.9, TemporaryDirectory can chmod the target of a link it can't unlink.
            # Give the owner write access to the enclosing directories first. Leave all links alone.
            for parent, folders, _ in os.walk(scratch, followlinks=False):
                for name in folders:
                    child = Path(parent, name)
                    mode = child.lstat().st_mode
                    if stat.S_ISDIR(mode) and mode & 0o700 != 0o700:
                        child.chmod(mode | 0o700)


def check(tree):
    """Only ./dev check --mac-compiler asks for this. It runs code of the checkout, so only use it on a trusted change."""
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return ["--mac-compiler needs an Apple Silicon Mac"]
    failures = []
    try:
        seed = tree.root / "rattle/build/rattle"
        if seed.is_symlink():
            # Give a dangling link the same advice as a missing compiler. Report a loop in its own right.
            with contextlib.suppress(FileNotFoundError):
                seed = resolved(seed)
        library = seed.with_name("rattle.dylib")
        if not seed.is_file() or not os.access(seed, os.X_OK) or not library.is_file():
            return ["--mac-compiler needs an executable rattle/build/rattle and its rattle.dylib beside it"]
        # whole.sh installs the new pair, and the tests of programs edit the build rules. Both act only on the copy.
        with workspace() as scratch:
            folder = scratch / "checkout"
            build = folder / "rattle/build"
            whole = folder / "rattle/targets/aarch64-macos/tests/whole.sh"
            runner = folder / "rattle/targets/aarch64-linux/tests/run.py"
            env = environment(scratch)
            copy_sources(tree, folder)
            build.mkdir()
            shutil.copy2(seed, build / "rattle")
            shutil.copy2(library, build / "rattle.dylib")
            commands = [
                [whole, "build"],
                [whole, "library"],
                [build / "rattle", "--version"],
                [sys.executable, "-B", runner, "compiler", "1/1"],
            ]
            try:
                for command in commands:
                    if failure := step(command, folder, env):
                        failures.append(failure)
                        break
            finally:
                if failure := step(["bazelisk", "shutdown"], build.parent, env):
                    failures.append(failure)
    except (OSError, ValueError, subprocess.CalledProcessError) as trouble:
        failures.append((str(trouble), None))
    # check.py prints the first 30 lines. Keep both failures visible even if Bazel has a long log.
    return [message for message, _ in failures] + [log for _, log in failures if log]
