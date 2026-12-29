#!/usr/bin/env bash
# Order 23: the theorem of `alloc`, by the compiler before it and by the one that makes the text of the givens once.
source "$(dirname "$0")/common.sh"
new=$repo old=/tmp/old
git -C "$new" worktree add -q --detach $old 9886bba1b6 || exit 1
(cd $old && tools/ci/get-compiler . trial > /tmp/get.log 2>&1 && tools/ci/kept_proofs.py get) || { tail /tmp/get.log; exit 1; }
chmod +x $old/rattle/build/rattle; [ ! -f $old/rattle/build/antt ] || chmod +x $old/rattle/build/antt
sha256sum $new/rattle/build/rattle $old/rattle/build/rattle
sudo apt-get install -y -q linux-tools-common "linux-tools-$(uname -r)" > /dev/null 2>&1
sudo sysctl --quiet --write kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0
# prepare SIDE: builds what is below, and writes the step's command to /tmp/SIDE.sh
prepare() {
  cd "${!1}/rattle" || exit 1
  options=(--noshow_progress)
  [ ! -f build/antt ] || options+=(--//bazel:antt=//:build/antt)
  [ ! -d build/checked ] || options+=(--define=checked=keep)
  timed "proofs below, $1" bazelisk build "${options[@]}" //library/alloc:alloc || exit 1
  bazelisk aquery --noshow_progress --output=jsonproto --include_commandline "mnemonic('RattleTheorem', //library/alloc:alloc)" 2>/dev/null > /tmp/$1.json
  python3 - /tmp/$1.json /tmp/$1.sh "$1" <<'P'
import json, shlex, sys
actions = json.load(open(sys.argv[1])).get("actions", [])
print("theorem actions:", len(actions))
words = actions[0]["arguments"]
at = words.index("--output") + 1
words[at] = f"/tmp/made/{sys.argv[3]}/theorem"
open(sys.argv[2], "w").write(shlex.join(words) + "\n")
P
  (cd "$(bazelisk info execution_root 2>/dev/null)" && pwd > /tmp/$1.root)
  cut -c1-250 /tmp/$1.sh
}
prepare old; prepare new
for round in old-1 new-1 new-2 old-2; do
  side=${round%-*}; rm -rf /tmp/made/$side; mkdir -p /tmp/made/$side
  cd "$(cat /tmp/$side.root)" || exit 1
  timed "theorem $round" bash /tmp/$side.sh
  ls -l /tmp/made/$side | tail -n +2
  mkdir -p /tmp/kept; for file in /tmp/made/$side/*; do mv "$file" "/tmp/kept/$round.${file##*/}"; done
done
# The first line names the compiler
rest() { tail -n +2 "/tmp/kept/$1.theorem" | sha256sum; }
for round in old-1 old-2 new-1 new-2; do echo "NOTED $round: $(head -c 60 /tmp/kept/$round.theorem | head -1 | cat -v) $(rest $round)"; done
[ "$(rest old-1)" = "$(rest old-2)" ] && echo "SAME theorem twice by the old compiler" || echo "OTHER theorem by the old compiler twice"
[ "$(rest old-1)" = "$(rest new-1)" ] && echo "SAME theorem by both compilers" || echo "OTHER theorem by the new compiler"
for side in old new; do
  cd "$(cat /tmp/$side.root)" || exit 1
  rm -rf /tmp/made/$side; mkdir -p /tmp/made/$side
  timed "theorem $side under perf" perf record -F 999 -g -o /tmp/$side.perf -- bash /tmp/$side.sh
  echo "with all that each calls, $side:"
  perf report -i /tmp/$side.perf --children --stdio -g none 2>/dev/null | grep -aE "given_text|goals_text|each_goal|proof_terms" | head -15
done
echo END
