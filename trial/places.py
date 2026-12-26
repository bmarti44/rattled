"""places.py FOLDER: each item in the modules of hints with its hash and its address, sorted, and the sizes in Layout."""
import glob, re, sys
folder = sys.argv[1]
found = []
for path in glob.glob(folder + "/src/Entries*.antt"):
    text = open(path, encoding="utf-8").read()
    here = re.findall(r"(\d+) \(at \((.*?)\) (\d+)\) (?=no_entries|\(entry)", text)
    assert len(here) == text.count("(entry "), path
    found += here
print(re.search(r"sizes = record \{[^}]*\}", open(folder + "/Layout").read())[0])
for key, item, offset in sorted(found, key=lambda it: (int(it[2]), int(it[0]), it[1])):
    print(offset, key, item)
