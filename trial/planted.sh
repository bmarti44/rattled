#!/bin/bash
# TRIAL. All four variants of a program pass; with a false contract, or a false test, none may. Then a real verdict.
set -uo pipefail
cd "$(dirname "$0")/.."
dir=rattle/tests/programs/semicolons at=//tests/programs/semicolons
all=("$at:semicolons_test" "$at:semicolons.baseline_test" "$at:semicolons.o3_test" "$at:semicolons.o3_crates_test")
wrong=0
try() { # NAME WANTED: how many of the four pass
  rm -f results-1-of-1.json
  python3 tools/ci/tests.py 1 1 --keep_going "${all[@]}" > "$1.log" 2>&1
  python3 - "$1" "$2" <<'P' || wrong=1
import json, sys
found = json.load(open("results-1-of-1.json"))
tests = {k: v["status"] for k, v in found.items() if k.endswith("_test")}
print(f"== {sys.argv[1]}: {tests}")
print("   failed builds:", [k for k in found if k.startswith("the build of")])
passed = sum(v == "PASSED" for v in tests.values())
print("   as it should be" if len(tests) == 4 and passed == int(sys.argv[2]) else "   WRONG")
sys.exit(not (len(tests) == 4 and passed == int(sys.argv[2])))
P
  grep -E "error|refused|not proved|goal" "$1.log" | cut -c1-300 | head -12
}
try true 4
(cd rattle && bazelisk build --noshow_progress --output_groups=verdict "${all[@]/%_test/}" > /dev/null 2>&1
 for v in "" .baseline .o3 .o3_crates; do echo "-- rests_on of semicolons$v"; tail -n 2 "bazel-bin/tests/programs/semicolons/semicolons$v.verdict.rests_on"; done)
cp "$dir/specs/Lib.antt" /tmp/specs; cp "$dir/src/main.rt" /tmp/main
sed -i 's/cond (eqb byte 44) 59 byte/cond (eqb byte 44) 58 byte/' "$dir/specs/Lib.antt"; git diff --stat -- "$dir"
try false-contract 0
cp /tmp/specs "$dir/specs/Lib.antt"
printf '\n#[test]\nfn wrong() {\n    assert!(separated(b"a,b").len() == 4);\n}\n' >> "$dir/src/main.rt"; git diff --stat -- "$dir"
try false-test 0
cp /tmp/main "$dir/src/main.rt"
try true-again 4
git status --short
echo "wrong: $wrong"; exit $wrong
