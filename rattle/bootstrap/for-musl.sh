#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project for the early build, baseline startup and the pinned profile.

# Cargo runs its compiler through this. It builds even build scripts for musl, since the toolchain has
# that library and its linker. The machine's own would need a C compiler.

[[ " $* " != *" --emit="* || " $* " == *" --target"* ]] || set -- "$@" --target x86_64-unknown-linux-musl

# Cargo runs rustc in different directories. Only rustc needs the absolute path.
# Putting it in RUSTFLAGS instead would stamp antt-elab with the checkout's location.
if [[ -n ${RATTLED_PROFILE_DIR:-} ]]; then
  args=("$@")
  for i in "${!args[@]}"; do
    if [[ ${args[i]} == -Cprofile-use=image-*.profdata ]]; then
      args[i]=-Cprofile-use=$RATTLED_PROFILE_DIR/${args[i]#*=}
    fi
  done
  set -- "${args[@]}"
fi

# Only main.rs reads the shims and links the imports. Cargo runs rustc in the package directory.
# The caller owns the wait directory and stops this whole process group if generation fails.
if [[ -n ${RATTLED_STAGE2:-} && " $* " == *" --crate-name image "* ]]; then
  until [[ -f $RATTLED_STAGE2/ready ]]; do sleep 1; done
  cp "$RATTLED_STAGE2"/{antt.shims,rattle.imports} . || exit 1
fi
unset RATTLED_STAGE2

# antt words its linker option for a C compiler.
set -- "${@/#link-arg=-Wl,/link-arg=}" -Clinker=rust-lld

# musl copies TLS with the image's memcpy before Rattle can check for v3. Replace
# Cargo's flag and set the baseline last in case rustc also sees a split -C or --codegen.
if [[ " $* " == *" --crate-name image "* && " $* " == *"target-cpu=x86-64-v3 "* ]]; then
  set -- "${@/#-Ctarget-cpu=x86-64-v3/-Ctarget-cpu=x86-64}" -Ctarget-cpu=x86-64
fi
exec "$@"
