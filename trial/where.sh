#!/usr/bin/env bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
# Only for a trial. where.sh: in which functions `verified mir` spends its time, as it is and as it compiles itself at two levels.
# side.py has left those two in kept/. It runs by itself after all that is measured, so perf slows none of that.
set -euo pipefail
kept=$PWD/kept work=$(mktemp -d)
folder=compiler/cli/verified/tests name=compiles_itself_test_early
sudo apt-get -qq update
sudo apt-get -qq install -y "linux-tools-$(uname -r)" linux-tools-common > /dev/null
sudo sysctl -q kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0

cd "rattle/bazel-bin/$folder/$name.sh.runfiles/_main"
tar c --format=ustar --dereference --hard-dereference -T "$folder/$name.paths" > "$work/sources"
mapfile -t crates < "$folder/$name.crates"
library=$(sed -n 's|=library/.*||p' "$folder/$name.crates" | paste -sd,)
cp "$folder/$name.early" "$kept/default"
for which in default O3 baseline; do
  rate=199
  [ $which != baseline ] || rate=49
  echo "== $which, $rate looks a second"
  perf record -q --no-buildid -F $rate -e cpu-clock -o "$work/perf.data" \
    "$kept/$which" mir --threads 8 --library-crates "$library" "${crates[@]}" < "$work/sources" > "$work/$which.mir"
  cmp "$work/default.mir" "$work/$which.mir"
  # Each line has a count and a function.
  perf script -i "$work/perf.data" -F ip,sym 2> /dev/null | awk 'NF { $1 = ""; print substr($0, 2) }' | sort | uniq -c | sort -rn > "$kept/$which.txt"
  rm "$work/perf.data"
  awk '{ all += $1; line[NR] = $0 }
    END { print all " looks, " NR " functions"
      for (n = 1; n <= NR && n <= 45; n++) { $0 = line[n]; so_far += $1; count = $1; $1 = ""; printf "%5.1f%% %5.1f%% %s\n", 100 * count / all, 100 * so_far / all, substr($0, 1, 170) } }' "$kept/$which.txt"
done
rm -f "$kept/default" "$kept/O3" "$kept/baseline"
gzip "$kept"/*.txt
