# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Audit one disposable producer and two independent consumer builds. Never publish a usable answer."""
import hashlib
import json
import os
import re
import stat
import struct
import sys
from collections import Counter
from pathlib import Path

HEX = r"[a-f0-9]{64}"
# The corresponding part of tests/programs/variants.sh's baseline check.
LIBRARY = tuple(f"library/{crate}/{crate}.{step}" for crate in ("alloc", "heap") for step in ("theorem", "contracts"))


def require(value, why):
    if not value:
        raise ValueError(why)


def write(path, obj):
    with path.open("x") as file:
        json.dump(obj, file, indent=1, sort_keys=True)
        file.write("\n")


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for piece in iter(lambda: file.read(1 << 20), b""):
            digest.update(piece)
    return digest.hexdigest()


def build_id(path):
    # Read the program headers. A linked Rattle executable need not have ELF sections.
    with path.open("rb") as file:
        header = file.read(64)
        require(header[:6] == b"\x7fELF\x02\x01", "expected a 64-bit Linux compiler")
        start = struct.unpack_from("<Q", header, 32)[0]
        step, count = struct.unpack_from("<HH", header, 54)
        for i in range(count):
            file.seek(start + i * step)
            kind, _, offset, _, _, length, _, align = struct.unpack("<IIQQQQQQ", file.read(56))
            if kind != 4 or length > 65536:
                continue
            file.seek(offset)
            block = file.read(length)
            for pad in ([8, 4] if align == 8 else [4]):
                at = 0
                while at + 12 <= length:
                    ns, ds, tag = struct.unpack_from("<III", block, at)
                    at += 12
                    data = at + (ns + pad - 1) // pad * pad
                    if tag == 3 and block[at:at + ns] == b"GNU\0" and ds and data + ds <= length:
                        return block[data:data + ds].hex()
                    at = data + (ds + pad - 1) // pad * pad
    raise ValueError("compiler has no GNU build ID")


def compilers(work, out):
    items = {}
    for n in ("27", "28"):
        path = work / n / "rattle/build/rattle"
        source = (out / ("source-" + n)).read_text()
        [stamp] = re.findall(r'HASH: &\[u8\] = b"([0-9a-f]{16})"', source)
        items[n] = dict(binary=sha(path), build_id=build_id(path), source=stamp)
    a, b = items.values()
    require(a["binary"] != b["binary"] and a["source"] != b["source"], "same compiler twice")
    require(a["build_id"] == b["build_id"], "different embedded prover IDs")
    write(out / "compilers.json", items)


def plain(root, name):
    path = Path(name)
    require(not path.is_absolute() and str(path) == name and ".." not in path.parts and name != ".", name)
    for part in path.parts:
        root = root / part
        require(not root.is_symlink(), f"link at {root}")
    return root


def inventory(root, name):
    # Include empty directories, sidecars, the whole cache and every single module.
    queue, result = [name], {}
    while queue:
        key = queue.pop()
        path = plain(root, key)
        meta = path.lstat()
        mode = stat.S_IMODE(meta.st_mode)
        if stat.S_ISDIR(meta.st_mode):
            queue.extend(f"{key}/{child.name}" for child in path.iterdir())
            result[key] = [mode, None, 0]
        else:
            require(stat.S_ISREG(meta.st_mode), key)
            result[key] = [mode, sha(path), meta.st_size]
    return result


def actions(stage, bin_dir):
    notices = stage / "begun"
    pairs = {}
    for p in notices.iterdir():
        require(p.suffix in (".began", ".made") and p.is_file() and not p.is_symlink(), p)
        pairs.setdefault(p.stem, {})[p.suffix] = p.read_text().splitlines()
    require(pairs, "missing proof receipts")
    outputs, files = {}, {}
    for key, pair in pairs.items():
        begin, end = pair[".began"], pair[".made"]
        config, name, cache, archive, mode = end[:5]
        require(config.startswith("bazel-out/") and tuple(bin_dir.parts[-3:]) == Path(config).parts, config)
        require(cache == archive == "-" and mode in ("-", "filed"), "unexpected reuse or module mode")
        require(begin[:4] == end[:4] and begin[4] == "-", key)
        members = []
        for line in end[5:]:
            digest, item = line.split("  ", 1)
            require(re.fullmatch(HEX, digest) and item not in files, line)
            entries = inventory(bin_dir, item)
            found = entries[item][1]
            if found is None:
                # hashes_in of checked.sh, for a checked logic directory.
                prefix = item + "/"
                listing = "".join(f"{v[1]}  ./{k[len(prefix):]}\n" for k, v in sorted(entries.items()) if v[1])
                found = hashlib.sha256(listing.encode()).hexdigest()
            require(found == digest, f"receipt disagrees with {item}")
            files.update(entries)
            members.append(item)
        require(members and members[0] == name and name not in outputs, f"repeated or missing action {name}")
        require(begin[5:] == ["-  " + x for x in members], key)
        if not name.endswith(".logic"):
            files.update(inventory(bin_dir, name + ".cache"))
        outputs[name] = members
    for label in Path(__file__).with_name("targets").read_text().splitlines():
        stem = label[2:].replace(":", "/")
        for extension in ("contracts", "theorem", "typing"):
            require(stem + "." + extension in outputs, f"missing {stem}.{extension}")
    return outputs, files


def fields(text, prefix=None):
    words = text.split()
    if prefix:
        require(words.pop(0) == prefix, text)
    values = dict(word.split("=", 1) for word in words)
    require(values and len(values) == len(words), text)
    if prefix:
        require(all(re.fullmatch(HEX, v) for v in values.values()), text)
    return values


def events(stage, outputs):
    root = stage / "events"
    seen = {}
    for action in outputs:
        folders = plain(root, action)
        if not folders.exists():
            continue  # an action can finish without asking AnTT
        for i, number in enumerate(sorted(int(x.name) for x in folders.iterdir())):
            require(i == number, f"missing question of {action}")
            at = folders / str(i)
            require(at.is_dir() and not at.is_symlink(), at)
            status = (at / "status").read_text()
            asked = (at / "asked").exists()
            require(status in ("fresh", "taken") and (status == "fresh") == asked, f"false hit or no execution at {at}")
            require(stage.name == "take" or status == "fresh", f"reuse in {stage}")
            info = dict(status=status, guard=fields((at / "guard").read_text()), answer=(at / "answer").read_text())
            require(re.fullmatch(HEX + " " + HEX, info["answer"]), at)
            if (at / "question").exists():
                q, sums, wire, prover = (at / "question").read_text().splitlines()
                require(re.fullmatch(HEX, q) and prover.startswith("antt-checked-"), at)
                info.update(name=q, sums=fields(sums, "sums"), wire=fields(wire, "wire"), prover=prover)
            if (at / "unnamed").exists():
                info["why"] = (at / "unnamed").read_text()
                require(asked and info["why"], at)
            else:
                require(info.get("name"), f"unidentified {at}")
            require((at / "packet").exists() == (stage.name == "fill" and "why" not in info), at)
            seen[f"{action}/{i}"] = info
    found = {str(path.parent.relative_to(root)) for path in root.rglob("status")}
    require(seen and found == seen.keys(), "missing question or question outside the action receipts")
    return seen


def collect(phase, work, out):
    stage = work / phase
    n = "27" if phase == "fill" else "28"
    hashes = json.loads((out / "compilers.json").read_text())
    require(sha(work / n / "rattle/build/rattle") == hashes[n]["binary"], "compiler replaced")
    bin_dir = (work / n / "rattle/bazel-bin").resolve(strict=True)
    require((stage / "base") in bin_dir.parents, f"shared output tree {bin_dir}")
    outputs, files = actions(stage, bin_dir)
    # Check what actually wrote the files, independently of the executable selected by the build.
    expected = f"rattle {hashes[n]['source']} proof\n".encode()
    for name in outputs:
        if name.endswith((".theorem", ".contracts")):
            with (bin_dir / name).open("rb") as proof:
                require(proof.readline(64) == expected, f"wrong compiler stamp on {name}")
    checks = events(stage, outputs)
    require(all(it["prover"].endswith(".bid-" + hashes[n]["build_id"])
                for it in checks.values() if "prover" in it), "wrong build")
    print(phase, len(outputs), "actions", len(checks), "questions", len(files), "paths", Counter(x["status"] for x in checks.values()))
    write(out / (phase + ".json"), dict(outputs=outputs, checks=checks, files=files))


def changes(old, new, prefix):
    return [prefix + k for k in sorted(old.keys() | new.keys()) if old.get(k) != new.get(k)]


def audit(fill, take, fresh):
    require(take["outputs"] == fresh["outputs"], "consumer actions differ")
    changed = changes(take["files"], fresh["files"], "")
    require(not changed, f"fresh output differs at {changed[:10]}")
    checks, source = fresh["checks"], fill["checks"]
    require(checks.keys() == take["checks"].keys(), "consumer calls differ")
    counts, detail = Counter(), {}
    for key in sorted(checks.keys() | source.keys()):
        if key not in checks:
            detail[key] = ["producer only"]
            counts["producer only"] += 1
            continue
        new, got, old = checks[key], take["checks"][key], source.get(key)
        require(new["status"] == "fresh" and {**got, "status": "fresh"} == new, f"consumer disagrees at {key}")
        why = []
        if not old or "why" in old or "why" in new:
            why.append("consumer only" if not old else "unnamed")
            counts[why[0]] += 1
        else:
            counts["paired"] += 1
            require(old["prover"] == new["prover"], f"different provers at {key}")
            why += changes(old["wire"], new["wire"], "wire.")
            why += changes(old["sums"], new["sums"], "project.")
            equal = old["name"] == new["name"]
            require(equal == (not why), f"unexplained key at {key}")
            counts["equal" if equal else "different"] += 1
            why += changes(old["guard"], new["guard"], "guard.")
        require((got["status"] == "taken") == (not why), f"incorrect take decision at {key}")
        if not why:
            require(old["answer"] == got["answer"], f"producer disagrees at {key}")
        counts[got["status"]] += 1
        if why:
            detail[key] = why
    modules = {}
    for name in LIBRARY:
        require(name + ".cache/no-module-files" not in take["files"], "unfiled " + name)
        paths = [k for k, v in take["files"].items() if k.startswith(name + ".cache/") and k.endswith(".oantt") and v[1]]
        hits = [v["status"] for k, v in take["checks"].items() if k.startswith(name + "/")]
        modules[name] = dict(files=len(paths), taken=hits.count("taken"), calls=len(hits))
    return dict(counts=dict(counts), changes=detail, modules=modules,
                files=sum(v[1] is not None for v in take["files"].values()),
                bytes=sum(v[2] for v in take["files"].values()))


def compare(out):
    result = audit(*(json.loads((out / (s + ".json")).read_text()) for s in ("fill", "take", "fresh")))
    write(out / "comparison.json", result)
    totals = result["counts"]
    print(f"**{totals.get('equal', 0)} of {totals.get('paired', 0)} paired names equal.** "
          f"{totals.get('taken', 0)} taken, {totals.get('fresh', 0)} fresh on the reader. "
          f"{result['files']} regular files compared, {result['bytes']} bytes.\n")
    for k, why in result["changes"].items():
        print(f"* `{k}` changed in " + ", ".join(why))
    for label, v in result["modules"].items():
        print(f"* `{label}` returned {v['files']} module files with {v['taken']} of {v['calls']} checks taken")
        require(v["files"] and v["taken"] == v["calls"] > 0, "no complete library replay")
    require(totals.get("different"), "no changed-question control")


if __name__ == "__main__":
    mode, root, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
    if mode == "compilers":
        compilers(root, out)
    elif mode == "compare":
        compare(out)
    else:
        collect(mode, root, out)
