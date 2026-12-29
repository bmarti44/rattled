#!/usr/bin/env bash
# Order 15: planted faults, with the twins that share a crate.
source "$(dirname "$0")/common.sh"
side head
# Another type for a foreign function, which each twin has to refuse.
sed -i 's/safe fn total(numbers: &\[u32\]) -> u32;/safe fn total(numbers: \&[u32]) -> u64;/' tests/ffi/values/src/main.rt
git diff --stat
for twin in values values.baseline values.o3 values.o3_crates; do fails "a foreign function of another type, $twin" "main.rt|error" //tests/ffi/values:${twin}_test; done
side head
# Another foreign library, which each twin has to run.
sed -i 's/a\.x + b\.x, a\.y + b\.y/a.x - b.x, a.y - b.y/' tests/ffi/values/values.c
git diff | head -30
for twin in values values.baseline values.o3 values.o3_crates; do fails "another foreign library, $twin" "panicked|assert|error|FAILED" //tests/ffi/values:${twin}_test; done
side head
# With this contract the program isn't proved, and no twin may keep the old proof.
sed -i 's/ensures { result ≡ x % 256 \* 256 + x \/ 256 }/ensures { result ≡ x }/' tests/programs/assuming/src/main.rt
git diff --stat
for twin in assuming assuming.baseline assuming.o3; do fails "a contract with which the program isn't proved, $twin" "goal|not proved|isn't proved|antt" //tests/programs/assuming:${twin}_test; done
side head
# A twin of another crate.
sed -i 's/deps = \["\/\/tests\/programs\/assuming\/numbers"\]/deps = ["\/\/tests\/programs\/assuming\/numbers"] + (["\/\/library\/os"] if o3 else [])/' tests/programs/assuming/BUILD.bazel
fails "a twin with another dependency" "aren't the same crate" //tests/programs/assuming:assuming.o3_test
side head
echo END
