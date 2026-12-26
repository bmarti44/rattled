"""The tools that work here needs, each at one version, checked by its SHA-256.

They go to a cache folder of the user's own, so nothing else on the machine changes.
"""

import hashlib
import os
import platform
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "rattled/tools"
GITHUB = "https://github.com"

# name: (version, address, {machine: (the machine's name in the address, SHA-256)})
TOOLS = {
    "ruff": (
        "0.17.8",
        GITHUB + "/astral-sh/ruff/releases/download/{version}/ruff-{machine}.tar.gz",
        {
            "Darwin arm64": ("aarch64-apple-darwin", "4a03725c823daa642e533db3a50b8d76b11149626ec39b0bcc1ad4b356704f5b"),
            "Linux x86_64": ("x86_64-unknown-linux-musl", "fdd7fac9ac7658db5c045c6683438e08e3f524f9bad68ed7e898b96e3915b96e"),
            "Linux aarch64": ("aarch64-unknown-linux-musl", "4c2f3c40d424e66fb888fad9b4fdae1f08459f45ddd09bb5b517cbdeac41e2aa"),
        },
    ),
    "shellcheck": (
        "0.12.0",
        GITHUB + "/koalaman/shellcheck/releases/download/v{version}/shellcheck-v{version}.{machine}.tar.gz",
        {
            "Darwin arm64": ("darwin.aarch64", "c014f7e5f766d68c9ce6f2cd322f8c2b7e531dc7ad7f008b30ec76b6d606a307"),
            "Linux x86_64": ("linux.x86_64", "11b3672390576d2dc9d7172d52d51a90f917100b07e0f840a1a96bcc6bc9294e"),
            "Linux aarch64": ("linux.aarch64", "67c620344c90f87fe229844d537bc45499c9e6bb93efeb136d0ccf05b6f51aed"),
        },
    ),
    "actionlint": (
        "1.7.12",
        GITHUB + "/rhysd/actionlint/releases/download/v{version}/actionlint_{version}_{machine}.tar.gz",
        {
            "Darwin arm64": ("darwin_arm64", "aba9ced2dee8d27fecca3dc7feb1a7f9a52caefa1eb46f3271ea66b6e0e6953f"),
            "Linux x86_64": ("linux_amd64", "8aca8db96f1b94770f1b0d72b6dddcb1ebb8123cb3712530b08cc387b349a3d8"),
            "Linux aarch64": ("linux_arm64", "325e971b6ba9bfa504672e29be93c24981eeb1c07576d730e9f7c8805afff0c6"),
        },
    ),
    "bazelisk": (
        "1.31.0",
        GITHUB + "/bazelbuild/bazelisk/releases/download/v{version}/bazelisk-{machine}",
        {
            "Darwin arm64": ("darwin-arm64", "c3e737c6728970d967a9b0a06d1314fe1b829224f13ffc2360b9b97dae8db0d8"),
            "Linux x86_64": ("linux-amd64", "37c6c243a5a0d2cb6a16a74012c108c47ae9eb5c0455251881e66e7f393a4ce1"),
            "Linux aarch64": ("linux-arm64", "202bd85dfd6b427187ffa0cf4892dbae7796ddd37a66f69c75519260492c4aaf"),
        },
    ),
    "rustup-init": (
        "1.29.3",
        "https://static.rust-lang.org/rustup/archive/{version}/{machine}/rustup-init",
        {
            "Darwin arm64": ("aarch64-apple-darwin", "63752a1919a3a4793173ec70f8f212621a7ce38ba6a246095984482f4de20f9f"),
            "Linux x86_64": ("x86_64-unknown-linux-gnu", "b1c8cb14e30889e7e2999e6b69e62d9e9b9ffc0f4df8180564d306d9680e6c55"),
            "Linux aarch64": ("aarch64-unknown-linux-gnu", "9f608c142e0e38a78957d0661ba1dfaf0b6fb37184cfaa4b9a0aa57af6184282"),
        },
    ),
}


def state():
    """The folder .agent of the main clone, also when this runs in another worktree. Git ignores it."""
    git = ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"]
    folder = Path(subprocess.run(git, cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()).parent / ".agent"
    folder.mkdir(exist_ok=True)
    return folder


def path(name):
    """Where the tool is, whether or not it is there yet."""
    return FOLDER / f"{name}-{TOOLS[name][0]}" / name


def missing():
    return [name for name in TOOLS if not path(name).exists()] + ([] if cargo().exists() else ["cargo"])


def cargo():
    return FOLDER / "cargo/bin/cargo"


def rust():
    """The version of Rust that this checkout names."""
    return re.search('^channel = "(.+)"$', (ROOT / "antt/rust-toolchain.toml").read_text(encoding="utf-8"), re.MULTILINE)[1]


def environment():
    """The caller's environment, with our Rust in front of any other."""
    ours = {"RUSTUP_HOME": str(FOLDER / "rustup"), "CARGO_HOME": str(FOLDER / "cargo")}
    return {**os.environ, **ours, "PATH": f"{cargo().parent}{os.pathsep}{os.environ['PATH']}"}


def install(name):
    version, address, machines = TOOLS[name]
    machine = f"{platform.system()} {platform.machine()}"
    if machine not in machines:
        raise SystemExit(f"FAIL setup: there is no pinned {name} for {machine}. Use an Apple Silicon Mac or Linux.")
    label, expected = machines[machine]
    url = address.format(version=version, machine=label)
    FOLDER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=FOLDER) as scratch:
        download, unpacked = Path(scratch) / "download", Path(scratch) / "tool"
        with urllib.request.urlopen(url, timeout=120) as response, open(download, "wb") as file:
            shutil.copyfileobj(response, file)
        found = hashlib.sha256(download.read_bytes()).hexdigest()
        if found != expected:
            raise SystemExit(f"FAIL setup: {url} has SHA-256 {found}, and not {expected}. Nothing was installed.")
        unpacked.mkdir()
        if url.endswith(".tar.gz"):
            with tarfile.open(download) as archive:
                member = next(m for m in archive.getmembers() if m.isfile() and Path(m.name).name == name)
                (unpacked / name).write_bytes(archive.extractfile(member).read())
        else:
            shutil.move(download, unpacked / name)
        (unpacked / name).chmod(0o755)
        shutil.rmtree(path(name).parent, ignore_errors=True)
        unpacked.rename(path(name).parent)
    print(f"  {name} {version}", flush=True)


def setup():
    """Installs what is missing, and runs one small test of the proof checker's."""
    print(f"Tools go to {FOLDER}", flush=True)
    for name in TOOLS:
        if not path(name).exists():
            install(name)
    env = environment()
    if not cargo().exists():
        options = ["-y", "--quiet", "--no-modify-path", "--profile", "minimal", "--default-toolchain", "none"]
        quiet = {**env, "RUSTUP_INIT_SKIP_PATH_CHECK": "yes"}
        subprocess.run([path("rustup-init"), *options], env=quiet, check=True, capture_output=True)
    # antt/rust-toolchain.toml names the version.
    subprocess.run(["rustup", "toolchain", "install"], cwd=ROOT / "antt", env=env, check=True, capture_output=True)
    test = ["cargo", "test", "--quiet", "--package", "antt-bytes"]
    result = subprocess.run(test, cwd=ROOT / "antt", env=env, capture_output=True, text=True)
    if result.returncode:
        print((result.stdout + result.stderr)[-3000:])
        print("FAIL setup: the tools are there, but the small test fails. Its output is above.")
        return 1
    print("PASS setup, with one small test")
    return 0
