#!/bin/bash
# What the second trial needs: a tree whose compiler lets `build` take an image, the sources that antt writes, and the whole
# compiler of an earlier commit, as it is published.
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
lscpu | grep -E 'Thread|Core|L2|L3|Hyper' || true
mkdir -p out bin published
gcc -O2 -o bin/trace patched/trial/trace.c
sudo apt-get install -y "linux-tools-$(uname -r)" > /dev/null 2>&1 || { sudo apt-get update > /dev/null 2>&1; sudo apt-get install -y linux-tools-azure > /dev/null 2>&1; } || true
sudo sysctl -q kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 || true
perf=$({ ls -d /usr/lib/linux-tools/*/perf /usr/lib/linux-azure*-tools-*/perf 2> /dev/null || true; } | head -n 1)
echo "PERF=$perf" >> "$GITHUB_ENV"
name=rattle-06ce59436f537a0a
gh release download toolchain --repo "$GITHUB_REPOSITORY" --dir published --pattern "$name.zst" --pattern "$name.sha256"
zstd -qdf "published/$name.zst" -o published/rattle
echo "$(cut -d ' ' -f 1 "published/$name.sha256")  published/rattle" | sha256sum --check
chmod +x published/rattle
sed -i 's/!matches!(self.step, Step::Link | Step::Verdict)/!matches!(self.step, Step::Link | Step::Verdict | Step::Build)/' patched/rattle/compiler/cli/src/arguments.rt
git -C patched diff --stat
[ "$(git -C patched diff --numstat | cut -f 1)" = 1 ]
cd patched/rattle
(cd ../antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl)
source bootstrap/steps.sh
TIMEFORMAT='TIME %R s on the clock, %U s of user, %S s of system'
time build_antt --config profile.release.lto=false --config profile.release.codegen-units=16 --config profile.release.opt-level=0 2>&1 | tail -1
echo "the generated sources:"
time ANTT_HUGE_PAGES=1 generate_sources
