"""TRIAL. needs.py: what the files of core's `crate-needs` are made of. It runs after modules.py, on the files of its step."""
import collections, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CACHE, OUT = Path("/tmp/step-core/core.theorem.cache"), Path("out").resolve()
ANTT = HERE / "antt/target/release/antt"
files = sorted(CACHE.rglob("*crate-needs*.oantt"))
keys, body, items = collections.Counter(), 0, 0
for file in files:
    data = file.read_bytes()
    at = 0
    while data.startswith(b"--@ ", at):
        end = data.index(b"\n", at)
        key = data[at + 4 : end].split(b" ", 1)[0].decode()
        keys[key] += end + 1 - at
        if key == "items":
            items += int(data[at + 4 : end].split()[1])
        at = end + 1
        if key == "body":
            break
    body += len(data) - at
total = sum(keys.values()) + body
print(f"{len(files)} files, {total >> 20} MiB, {items} items; after the header {body >> 20} MiB")
for key, size in keys.most_common(12):
    print(f"  {size / 2**20:8.1f} MiB in lines `{key}`")
some = sorted(files, key=lambda it: -it.stat().st_size)[:3] + files[:: max(1, len(files) // 12)]
for file in dict.fromkeys(some):
    to = OUT / (file.name + ".txt")
    with to.open("wb") as said:
        done = subprocess.run(["timeout", "120", ANTT, "print", file], stdout=said, stderr=subprocess.PIPE)
    print(file.name, file.stat().st_size >> 10, "KiB, listing", to.stat().st_size >> 10, "KiB, status", done.returncode, done.stderr[-200:], flush=True)
    if to.stat().st_size > 400 << 20:
        to.unlink()
names = Path("/tmp/names")
names.write_text("\n".join(str(it.relative_to(CACHE)) for it in files))
subprocess.run(["tar", "-C", CACHE, "-T", names, "-cf", "/tmp/needs.tar"], check=True)
for words in (["-3"], ["-12", "--long=30"]):
    subprocess.run(["zstd", "-q", "-f", "-T0", *words, "/tmp/needs.tar", "-o", "/tmp/needs.tar.zst"], check=True)
    print("zstd", *words, Path("/tmp/needs.tar.zst").stat().st_size >> 20, "MiB")
subprocess.run(["zstd", "-q", "-T0", "-6", "--rm", *map(str, OUT.glob("*.txt"))], check=True)
Path("/tmp/needs.tar.zst").rename(OUT / "needs.tar.zst")
