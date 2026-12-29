# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Build an edited compiler on a Mac. Its programs run here, and the proofs still run on Linux."""

import os
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pinned


def copy_sources(tree, folder):
    """Include edits that aren't committed and keep links between source folders. Leave out ignored builds."""
    for name in tree.names("ls-files", "--cached", "--others", "--exclude-standard"):
        source, target = tree.root / name, folder / name
        if source.is_symlink():
            if Path(os.readlink(source)).is_absolute() or not source.resolve().is_relative_to(tree.root):
                raise ValueError(f"{name} would lead out of the copy")
        elif not source.is_file():
            continue  # removed in the working tree
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=False)


def environment(scratch):
    """Give every invocation, even those in whole.sh and run.py, this copy's own Bazel output base."""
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


def check(tree):
    """Only ./dev check --mac-compiler asks for this. It runs code of the checkout, so only use it on a trusted change."""
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return ["--mac-compiler needs an Apple Silicon Mac"]
    seed = (tree.root / "rattle/build/rattle").resolve()
    library = seed.with_name("rattle.dylib")
    if not seed.is_file() or not os.access(seed, os.X_OK) or not library.is_file():
        return ["--mac-compiler needs an executable rattle/build/rattle and its rattle.dylib beside it"]
    # whole.sh installs the new pair, and the tests of programs edit the build rules. Both act only on the copy.
    with tempfile.TemporaryDirectory() as scratch:
        scratch = Path(scratch).resolve()
        folder = scratch / "checkout"
        build = folder / "rattle/build"
        whole = folder / "rattle/targets/aarch64-macos/tests/whole.sh"
        runner = folder / "rattle/targets/aarch64-linux/tests/run.py"
        try:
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
                    print(f"== {' '.join(map(str, command))}", flush=True)
                    start = time.monotonic()
                    result = subprocess.run(
                        command,
                        cwd=folder,
                        env=env,
                        check=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        errors="replace",
                    )
                    print(result.stdout.rstrip() if command[-1] == "--version" else "\n".join(result.stdout.splitlines()[-3:]))
                    print(f"  {time.monotonic() - start:.1f} seconds", flush=True)
            finally:
                # Its server belongs to this temporary workspace.
                subprocess.run(["bazelisk", "shutdown"], cwd=build.parent, env=env, check=True)
        except subprocess.CalledProcessError as trouble:
            return [str(trouble), trouble.stdout or ""]
        except (OSError, ValueError) as trouble:
            return [str(trouble)]
    return []
