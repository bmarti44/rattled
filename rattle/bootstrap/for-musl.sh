#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project to let the libraries start before stage 2 finishes.

# Cargo runs its compiler through this. It builds even build scripts for musl, since the toolchain has
# that library and its linker. The machine's own would need a C compiler.

[[ " $* " != *" --emit="* || " $* " == *" --target"* ]] || set -- "$@" --target x86_64-unknown-linux-musl

# musl calls the image's memcpy to copy TLS before Rattle can check for v3. Replace
# the option on the actual rustc invocation, independent of Cargo's argument order.
if [[ " $* " == *" --crate-name image "* ]]; then
  set -- "${@/#-Ctarget-cpu=x86-64-v3/-Ctarget-cpu=x86-64}"
fi

# Only main.rs reads the shims and links the imports. Cargo runs rustc in the package directory.
# The caller owns the wait directory and stops this whole process group if generation fails.
if [[ -n ${RATTLED_STAGE2:-} && " $* " == *" --crate-name image "* ]]; then
  until [[ -f $RATTLED_STAGE2/ready ]]; do sleep 1; done
  cp "$RATTLED_STAGE2"/{antt.shims,rattle.imports} . || exit 1
fi
unset RATTLED_STAGE2

# antt words its linker option for a C compiler.
exec "${@/#link-arg=-Wl,/link-arg=}" -Clinker=rust-lld
