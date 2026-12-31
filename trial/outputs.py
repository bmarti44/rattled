#!/usr/bin/env python3
"""A trial. outputs.py CALLS OUT [--as HERE=THERE]... [--pack FOLDER]

Lists in OUT each compiler call that trial/rustc noted, with the files that it wrote: size, SHA-256, that of its parts, and the paths in
it. With --as, it also has the SHA-256 after each path HERE is replaced by THERE, which is as long. --pack keeps them, packed per call,
and once all together.
"""

import collections
import concurrent.futures
import hashlib
import json
import mmap
import os
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

PATHS = re.compile(rb"/(?:home|tmp|opt|usr|mnt)/[\w.+/-]{3,}")


def sha(data):
    return hashlib.sha256(data).hexdigest()[:20]


def sections(data):
    """Of an ELF file, by name."""
    offset, size, count, names = struct.unpack_from("<Q", data, 0x28)[0], *struct.unpack_from("<HHH", data, 0x3A)
    rows = [struct.unpack_from("<IIQQQQ", data, offset + k * size) for k in range(count)]
    table = rows[names]
    found = collections.defaultdict(hashlib.sha256)
    for name, kind, _, _, at, length in rows:
        end = data.find(b"\0", table[4] + name)
        if kind != 8:  # .bss has no bytes
            found[bytes(data[table[4] + name : end]).decode()].update(data[at : at + length])
    return {name: it.hexdigest()[:20] for name, it in found.items()}


def members(data):
    """Of an archive of GNU's kind, by name."""
    at, long, found = 8, b"", {}
    while at + 60 <= len(data):
        name, size = bytes(data[at : at + 16]).rstrip(), int(data[at + 48 : at + 58])
        body = data[at + 60 : at + 60 + size]
        if name == b"//":
            long = bytes(body)
        elif re.fullmatch(rb"/\d+", name):
            name = long[int(name[1:]) :].split(b"\n")[0]
        found[name.rstrip(b"/").decode() or "/"] = sha(body)
        at += 60 + size + size % 2
    return found


def look(job):
    path, pairs = job
    with open(path, "rb") as file:
        size = os.fstat(file.fileno()).st_size
        data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) if size else b""
        made = {"size": size, "sha": sha(data)}
        if pairs:
            other = bytes(data)
            for here, there in pairs:
                other = other.replace(here.encode(), there.encode())
            made["as"] = sha(other)
        if data[:4] == b"\x7fELF":
            made["kind"], made["parts"] = "program", sections(data)
        elif data[:8] == b"!<arch>\n":
            made["kind"], made["parts"] = "library", members(data)
        else:
            made["kind"] = path.suffix[1:] or "other"
        paths = collections.Counter(m[0].decode() for m in PATHS.finditer(data))
        made["paths"] = [sum(paths.values()), len(paths), [p for p, _ in paths.most_common(400)]]
    return made


def after(argv, option):
    return [argv[k + 1] for k, it in enumerate(argv[:-1]) if it == option]


def codegen(argv, name):
    return next((it.partition("=")[2] for it in after(argv, "-C") if it.startswith(name + "=")), "")


def main(calls, out, *more):
    options = list(zip(more[::2], more[1::2], strict=True))
    pairs = [tuple(value.split("=")) for option, value in options if option == "--as"]
    if any(len(here) != len(there) for here, there in pairs):
        sys.exit("the paths have different lengths")
    done, kept = [], collections.Counter()
    for file in sorted(Path(calls).glob("*.json")):
        call = json.loads(file.read_text())
        argv = call["argv"]
        name = after(argv, "--crate-name")
        if not name or name == ["___"]:
            kept["questions to the compiler"] += 1
        elif Path(argv[0]).name == "clippy-driver" or name == ["build_script_build"] or name[0].startswith("build_script"):
            kept["Clippy" if "clippy" in argv[0] else "build scripts"] += 1
        elif call["status"] or not after(argv, "--out-dir"):
            kept["failed, or without a folder"] += 1
        else:
            folder, extra = Path(call["cwd"], after(argv, "--out-dir")[0]), codegen(argv, "extra-filename")
            stem = name[0] + extra
            call["number"], call["name"] = file.stem, name[0]
            # (a program and a library of one name differ by `extra`)
            call["files"] = {str(f): None for f in sorted(folder.iterdir()) if f.is_file() and f.name.split(".")[0] in (stem, "lib" + stem)}
            done.append(call)
    print(f"{len(done)} calls that could be kept, and {dict(kept)}")
    began = time.time()
    jobs = [(Path(f), pairs) for call in done for f in call["files"]]
    with concurrent.futures.ProcessPoolExecutor() as pool:
        found = {str(path): made for (path, _), made in zip(jobs, pool.map(look, jobs, chunksize=1), strict=True)}
    for call in done:
        call["files"] = {f: found[f] for f in call["files"]}
    print(f"{len(jobs)} files read in {time.time() - began:.0f} s")
    lost = [call["name"] for call in done if not call["files"]]
    print(f"{len(lost)} calls without a file: {lost[:9]}")
    sizes = collections.Counter()
    for call in done:
        for made in call["files"].values():
            sizes[made["kind"]] += made["size"]
    print("GB as they are: " + ", ".join(f"{kind} {size / 1e9:.2f}" for kind, size in sizes.most_common()))
    about = {"calls": done, "sizes": sizes}
    about["processor"] = subprocess.run("lscpu | sed -n 's/^Model name: *//p'", shell=True, capture_output=True, text=True).stdout.strip()
    about["flags"] = subprocess.run("lscpu | sed -n 's/^Flags: *//p'", shell=True, capture_output=True, text=True).stdout.split()
    about["system"] = subprocess.run(["dpkg-query", "--show", "binutils*", "gcc-1*", "libc6*", "libgcc-*"], capture_output=True, text=True).stdout if sys.platform == "linux" else ""
    if folder := dict(options).get("--pack"):
        about["packed"] = pack(done, Path(folder))
    Path(out).write_text(json.dumps(about))


def pack(done, folder):
    (folder / "calls").mkdir(parents=True)
    made = {}

    def one(call):
        file = folder / "calls" / f"{call['number']}.tar.zst"
        tar = subprocess.Popen(["tar", "-cPf", "-", *call["files"]], stdout=subprocess.PIPE)
        subprocess.run(["zstd", "-q", "-3", "-o", str(file)], stdin=tar.stdout, check=True)
        if tar.wait():
            raise OSError(f"tar failed for {call['name']}")
        call["packed"] = file.stat().st_size

    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(os.cpu_count()) as pool:
        list(pool.map(one, done))
    made["each call"] = [sum(call["packed"] for call in done), time.time() - began]
    began = time.time()
    names = "".join(f + "\n" for call in done for f in call["files"])
    tar = subprocess.Popen(["tar", "-cPf", "-", "-T", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    zstd = subprocess.Popen(["zstd", "-T0", "--long=27", "-q", "-o", str(folder / "all.tar.zst")], stdin=tar.stdout)
    tar.stdout.close()
    tar.stdin.write(names.encode())
    tar.stdin.close()
    if tar.wait() or zstd.wait():
        raise OSError("packing failed")
    made["all together"] = [(folder / "all.tar.zst").stat().st_size, time.time() - began]
    for what, (size, seconds) in made.items():
        print(f"packed, {what}: {size / 1e9:.2f} GB in {seconds:.0f} s")
    return made


if __name__ == "__main__":
    main(*sys.argv[1:])
