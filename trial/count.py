"""TRIAL. count.py: lists every file of core's `crate-needs`, and counts its stored terms by function, by part and by what repeats."""
import collections, json, re, subprocess
from multiprocessing import Pool
from pathlib import Path

TOP = Path(__file__).resolve().parent.parent
RAW, OUT, ANTT = Path("raw"), Path("out"), TOP / "antt/target/release/antt"
TOKEN = re.compile(r'[()]|"[^"]*"|[^\s()]+')
START = re.compile(r"(?:sealed |symbol |[a-z]+ )*\"[^\"]*?piece'\d+\.(?:@\{)?([^\"]*)\"")
PART = re.compile(r"-(lemma|from|cuts|cut|known|goal|needs|at|subject|steps|uses|given|allowed)(?=-|\.|$)")


def count(file):
    parts, functions, heads, again_heads = (collections.Counter() for _ in range(4))
    ids, seen = {}, collections.Counter()
    child = subprocess.Popen([ANTT, "print", file], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    for line in child.stdout:
        found = None if line.startswith("--") else START.match(line)
        if not found:
            continue
        whole = found[1]
        name = whole.split(".")[0].rstrip("}")
        cut = PART.search(name)
        part = cut[1] if cut else "other"
        side = "body" if ' = ' in line[: found.end() + 40] else "type"
        stack, mine = [[]], set()
        for word in TOKEN.findall(line, found.end()):
            if word == "(":
                stack.append([])
                continue
            if word == ")":
                if len(stack) < 2:
                    continue
                key = tuple(stack.pop())
            else:
                key = word
            number = ids.setdefault(key, len(ids))
            if word == ")":
                mine.add((number, key[0]))
            stack[-1].append(number)
        new = 0
        for number, _ in mine:
            seen[number] += 1
            new += seen[number] == 1
        parts[f"{part} {side}"] += len(mine)
        parts[f"again: {part} {side}"] += len(mine) - new
        functions[name[: cut.start()] if cut else name] += len(mine)
    assert child.wait() == 0, file
    return file.name, dict(parts), dict(functions), len(seen), sum(seen.values())


if __name__ == "__main__":
    files = sorted((it for it in RAW.rglob("*.oantt") if "piece'" in it.name), key=lambda it: -it.stat().st_size)
    OUT.mkdir(exist_ok=True)
    with Pool(4) as pool:
        rows = []
        for row in pool.imap_unordered(count, files):
            rows.append(row)
            if len(rows) % 20 == 0:
                print(len(rows), "files", flush=True)
    (OUT / "count.json").write_text(json.dumps(rows))
