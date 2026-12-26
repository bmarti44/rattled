"""merge.py WORK COUNT: joins each COUNT neighbours of the modules Mir* in WORK/src to one, as larger batches would be, and
prints where the new ones start and the end."""
import os, re, sys
work, count = sys.argv[1], int(sys.argv[2])
cuts = [0] + [int(n) for n in re.findall(r"\d+", open(work + "/Ends").read())]
starts = cuts[:-1]
print(*starts[::count], cuts[-1])
for i in range(0, len(starts), count):
    head, skipped, definitions = None, "", ""
    for start in starts[i:i + count]:
        path = f"{work}/src/Mir{start}.antt"
        above, value = open(path, encoding="utf-8").read().rstrip().split("\nvalue = ")
        m = re.fullmatch(r"record \{failures = \[\]; skipped = (.*?); definitions = (.*)\}", value)
        assert m and m[1].endswith("[]") and m[2].endswith("[]"), path
        for part in m.groups():
            assert part == "[]" or part.endswith("∷ []"), path
            assert part.count("(") == part.count(")"), path
        head = head or above
        assert head == above, path
        skipped += m[1][:-2]
        definitions += m[2][:-2]
        os.remove(path)
    with open(f"{work}/src/Mir{starts[i]}.antt", "w", encoding="utf-8") as out:
        out.write(f"{head}\nvalue = record {{failures = []; skipped = {skipped}[]; definitions = {definitions}[]}}\n")
