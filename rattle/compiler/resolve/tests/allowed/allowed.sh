#!/bin/bash
# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

# Checks that the crates any_call and any_impl, whose theorems say that they are safe, do all that allowed_uses lists.
set -euo pipefail
export LC_ALL=C

here=$(dirname "$0")
top=$here/../../../..
mkdir -p "$1"

crates=()
library=()
for name in core os access heap global alloc std arena bump; do
    crates+=("$name=$top/library/$name/src")
    library+=("$top/library/$name/$name.rtm")
done
"$here/allowed_uses" "${crates[@]}" > "$1/allowed"

# Without the library's MIR, its functions would have no names here.
"$RATTLE" explain --crate-name any_call --only any_call:: --output "$1/calls" \
    "$top/tests/library/any_call/_unchecked/any_call.rtm" "${library[@]}"
"$RATTLE" explain --crate-name any_impl --only any_impl:: --output "$1/impls" \
    "$top/tests/library/traits/any_impl/_unchecked/any_impl.rtm"
{
    sed -nE 's/^ *Call\([0-9]+, Function\(([^,]+), .*/call \1/p' "$1/calls"
    sed -nE 's/^fn any_impl::(.*::)?impl-(\w+)-for-.*::(\w+)$/impl \2::\3/p' "$1/impls"
} | sort -u > "$1/proved"

# A closure's own call means the first three, and no other crate can name the last two.
sort > "$1/left_out" << 'END'
call core::ops::Fn::call
call core::ops::FnMut::call_mut
call core::ops::FnOnce::call_once
call core::object::shim::FnOnce::call_once
call std::slice::cached_keys::sort_by_keys
END
sed -E 's/^impl .*::(\w+::\w+)$/impl \1/' "$1/allowed" | sort -u | comm -23 - "$1/proved" | diff "$1/left_out" -

# Those names leave out the trait's path, so no two traits here may share one.
[[ -z $(sed -nE 's/^impl .*::(\w+::\w+)$/\1/p' "$1/allowed" | sort | uniq -d) ]]

# So that an empty list can't pass
[[ $(grep -c '^call ' "$1/allowed") -gt 100 && $(grep -c '^impl ' "$1/allowed") -gt 20 ]]
