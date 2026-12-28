#!/bin/bash
# By the Rattled project. A throwaway: what the theorems of core and std take on a Mac if the watch counts swap.
set -xeuo pipefail
cd "$(dirname "$0")/../rattle"
sw_vers; sysctl hw.memsize hw.ncpu vm.swapusage; df -h /System/Volumes/Data
python3 - <<'END'
path = "../antt/crates/antt-meter/src/lib.rs"
text = open(path).read()
old = '#[cfg(target_os = "macos")]\nfn swap() -> u64 {\n    0\n'
assert old in text
open(path, "w").write(text.replace(old, old.replace("    0\n", "    8 << 30\n")))
END
sed -i '' 's/^_PROOF_THREADS = 12/_PROOF_THREADS = 3/' bazel/proofs.bzl
time targets/aarch64-macos/tests/whole.sh library
(while sleep 10; do echo "[mac] $(sysctl -n vm.swapusage) $(ps -axo rss,command | sort -rn | head -1 | cut -c1-80)"; done) > ../swap.txt 2>&1 &
time bazelisk build --noshow_progress --keep_going //library/std:std || true
cat > ../again.py <<'END'
import json, os, re, subprocess, tempfile, time
bazel = ["bazelisk"]
root = subprocess.run(bazel + ["info", "execution_root"], capture_output=True, text=True).stdout.strip()
for crate in ("core", "std"):
    said = subprocess.run(bazel + ["aquery", 'mnemonic("RattleTheorem", //library/%s:%s)' % (crate, crate), "--output=jsonproto"], capture_output=True, text=True).stdout
    words = [it["arguments"] for it in json.loads(said)["actions"] if it["arguments"][3] == crate][0]
    for count in ("3", "1"):
        with tempfile.TemporaryDirectory() as folder:
            new, out = list(words), words[words.index("--output") + 1]
            new[new.index("--output") + 1] = folder + "/" + os.path.basename(out)
            new[new.index("--threads") + 1] = count
            begin = time.time()
            it = subprocess.run(["/usr/bin/time", "-l"] + new, cwd=root, capture_output=True, text=True)
            peak = {k: round(int(v) / 2**20) for v, k in re.findall(r"(\d+)  (maximum resident set size|peak memory footprint)", it.stderr)}
            rest = [line[:200] for line in it.stderr.splitlines() if line.startswith(("antt:", "error")) or " real " in line]
            swap = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout.strip()
            print("[mac] theorem", crate, "threads", count, "status", it.returncode, "seconds", round(time.time() - begin), peak, swap, rest, flush=True)
END
time python3 -I ../again.py
awk 'NR%12==1' ../swap.txt | tail -60
