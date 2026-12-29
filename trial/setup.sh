#!/bin/bash
# What both builds need: the tracer, perf, the toolchain, antt's packages and the seed. It waits until make-room is done.
set -euo pipefail
grep -m1 'model name' /proc/cpuinfo
lscpu | grep -E 'Thread|Core|L2|L3|Hyper' || true
free -g | head -2
mkdir -p out bin
gcc -O2 -o bin/trace src/trial/trace.c
sudo apt-get install -y "linux-tools-$(uname -r)" > /dev/null 2>&1 || { sudo apt-get update > /dev/null 2>&1; sudo apt-get install -y linux-tools-azure > /dev/null 2>&1; } || true
sudo sysctl -q kernel.perf_event_paranoid=-1 kernel.kptr_restrict=0 || true
perf=$({ ls -d /usr/lib/linux-tools/*/perf /usr/lib/linux-azure*-tools-*/perf 2> /dev/null || true; } | head -n 1)
echo "PERF=$perf" >> "$GITHUB_ENV"
"$perf" --version || true
(cd src/antt && rustup toolchain install && rustup target add x86_64-unknown-linux-musl && cargo fetch --quiet)
[ "$(zstd -dc seed/seed.zst | sha256sum)" = "fa05c823f8fc06f4b84e2ccec85deaad887f106b1888ab3a33191a9860458e31  -" ]
for ((i = 0; i < 60; i++)); do
  left=$(ls -d /usr/local/lib/android /usr/share/{dotnet,swift,miniconda} /opt/hostedtoolcache/CodeQL 2> /dev/null || true)
  [ "$left" ] || break
  sleep 5
done
df -h / | tail -1
