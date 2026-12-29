#!/usr/bin/env bash
# Order 16: `sizes` and `floor` before and after, and that what moved measures the same.
BASE=9883dcb341
source "$(dirname "$0")/common.sh"
X=compiler/backend/build/tests/executables
programs=($X/sizes:optimized_sizes $X/floor:optimized_floor)
once() {
  local round=$1 path program name
  side "${round%-*}"
  bazelisk build "${options[@]}" "//${programs[0]}_test" "//${programs[1]}_test" > $out/build.log 2>&1 || { tail -30 $out/build.log; exit 1; }
  for path in "${programs[@]}"; do
    name=${path##*:} program=$PWD/bazel-bin/${path/:/\/}
    mkdir -p $out/$round /tmp/w
    cd "${path%:*}"
    timed "$round $name" /usr/bin/time -f "MEMORY %M KiB" -o /tmp/memory bash -c '"$1" /tmp/w > "$2" 2> "$3"' - "$program" $out/$round/$name.said $out/$round/$name.err
    sed "s/^/$round $name /" /tmp/memory
    cd "$repo/rattle"
  done
}
for round in base-1 head-1 head-2 base-2; do once $round; done
whole() { cat $out/$1/*.err | tr ';' '\n' | grep -A1 "whole O3 with std:" | tr '\n' ';'; }
for round in base-1 head-1 head-2 base-2; do echo "NOTED $round: $(whole $round)"; done
if [ "$(whole base-1)" = "$(whole head-1)" ] && [ -n "$(whole head-1)" ]; then echo "SAME measure of the whole programs with std"; else echo "OTHER measure"; fi
if cmp <(sort $out/base-1/*.said) <(sort $out/head-1/*.said); then echo "SAME lines in both outputs together: $(cat $out/head-1/*.said | wc -l)"; else echo "OTHER lines"; diff <(sort $out/base-1/*.said) <(sort $out/head-1/*.said) | head; fi
side head
run_test "//${programs[0]}_test" "//${programs[1]}_test" 2>&1 | grep -a "PASSED\|FAILED"
# The measure sees functions with a frame: a bound of 0 has to fail in both tests, for whole programs and for apart ones
sed -i 's/^const LIBRARY_FRAMED_O3: u64 = 200;/const LIBRARY_FRAMED_O3: u64 = 0;/' $X/corpus/src/elf.rt; git diff --stat
fails "no frame allowed, whole" "whole O3 with std: library framed a thousand at most 0: false" "//${programs[0]}_test"
fails "no frame allowed, apart" "apart O3 with std: library framed a thousand at most 0: false" "//${programs[1]}_test"
side head
# One program less for `sizes`
sed -i '0,/programs.append(&mut larger(pool));/s//programs.append(\&mut larger(pool)); programs.pop();/' $X/sizes/src/programs.rt; git diff --stat
fails "one program less" "whole O3 with std: built 13" "//${programs[0]}_test"
side head
echo END
