"""TRIAL. held.py LABEL...: what a crate's theorem holds, over its whole time.

First Bazel builds it, as released. Then the same command runs on one thread. AnTT then checks one module after another and
writes each one's file when it is done, so what the process holds between two files belongs to the later module.
Own memory is anonymous memory and swap. It includes what AnTT's allocator has freed but not given back.
"""
import json, os, re, shutil, subprocess, sys, threading, time
from pathlib import Path

RATTLE = Path(__file__).resolve().parent.parent / "rattle"
OUT = Path("out").resolve()
OUT.mkdir(exist_ok=True)


def bazel(*words):
    return subprocess.run(["bazelisk", *words], cwd=RATTLE, check=True, stdout=subprocess.PIPE, text=True).stdout


class Curve:
    """Every quarter of a second: when, own memory in MiB, mapped files in MiB, threads, of this crate's theorem step."""

    def __init__(self, crate):
        self.crate, self.points, self.words, self.done = crate, [], "", threading.Event()
        self.thread = threading.Thread(target=self.run)
        self.thread.start()

    def find(self):
        for folder in Path("/proc").glob("[0-9]*"):
            try:
                words = (folder / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                continue
            if re.match(rf"\S*\brattle theorem .*?--crate-name {self.crate} ", words):
                self.words = words
                return folder

    def run(self):
        folder = None
        while not self.done.wait(0.25):
            folder = folder or self.find()
            try:
                text = (folder / "status").read_text() if folder else ""
            except OSError:
                folder = None
                continue
            k = {a: int(b) for a, b in re.findall(r"^(RssAnon|RssFile|RssShmem|VmSwap|Threads|VmHWM):\s+(\d+)", text, re.M)}
            if "RssAnon" in k:
                own = (k["RssAnon"] + k["RssShmem"] + k["VmSwap"]) / 1024
                self.points.append((time.time(), round(own), k["RssFile"] >> 10, k["Threads"]))

    def end(self):
        self.done.set()
        self.thread.join()
        return self.points


def say(name, points, zero):
    top = max(points, key=lambda it: it[1])
    print(f"== {name}: at most {top[1]} MiB of its own at {top[0] - zero:.0f} s of {points[-1][0] - zero:.0f} s, {points[-1][1]} at the last look, files {max(it[2] for it in points)}, threads {max(it[3] for it in points)}", flush=True)
    step = max(1, len(points) // 40)
    print("   " + " ".join(f"{it[0] - zero:.0f}s:{it[1]}" for it in points[::step]), flush=True)


for label in sys.argv[1:]:
    crate = label.rpartition(":")[2]
    began, curve = time.time(), Curve(crate)
    bazel("build", "--noshow_progress", f"{label}_test")
    points = curve.end()
    print(curve.words[:300])
    print("   " + " ".join(re.findall(r"--threads \d+", curve.words)))
    say(f"{crate}, as Bazel runs it", points, points[0][0])
    (OUT / f"{crate}.released.json").write_text(json.dumps(points))

for label in sys.argv[1:]:
    crate = label.rpartition(":")[2]
    root = Path(bazel("info", "execution_root").strip())
    asked = json.loads(bazel("aquery", "--output=jsonproto", "--include_param_files", f'mnemonic("RattleTheorem$", {label})'))
    [action] = [it for it in asked["actions"] if f"{crate}.theorem" in " ".join(it["arguments"])]
    for it in action.get("paramFiles", []):
        file = root / it["execPath"]
        file.parent.mkdir(parents=True, exist_ok=True)
        if not file.exists():
            file.write_text("\n".join(it.get("arguments", [])) + "\n")
    own = list(action["arguments"])
    place, at = own.index("--output") + 1, own.index("--threads") + 1
    made, folder = root / own[place], Path(f"/tmp/step-{crate}")
    shutil.rmtree(folder, ignore_errors=True)
    (folder / f"{crate}.theorem.cache").mkdir(parents=True)
    own[place], own[at] = str(folder / f"{crate}.theorem"), "1"
    began, curve = time.time(), Curve(crate)
    done = subprocess.run(own, cwd=root, capture_output=True, text=True, errors="replace")
    points = curve.end()
    print(f"== {crate} on one thread: status {done.returncode}, {time.time() - began:.0f} s")
    print(done.stderr[-800:], flush=True)
    files = sorted((it.stat().st_mtime, it.stat().st_size, str(it.relative_to(folder))) for it in folder.rglob("*.oantt"))
    (OUT / f"{crate}.one.json").write_text(json.dumps({"began": began, "status": done.returncode, "points": points, "files": files}))
    if done.returncode == 0:
        print("   same output as Bazel's:", (folder / f"{crate}.theorem").read_bytes() == made.read_bytes(), "files", len(files), flush=True)
    say(f"{crate}, one thread", points, began)
    shutil.rmtree(folder, ignore_errors=True)
