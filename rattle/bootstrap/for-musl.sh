#!/bin/bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Cargo runs its compiler through this. It builds even build scripts for musl, since the toolchain has
# that library and its linker. The machine's own would need a C compiler.

[[ " $* " != *" --emit="* || " $* " == *" --target"* ]] || set -- "$@" --target x86_64-unknown-linux-musl

# The image's own crate reads two files that a compiler of this build writes. Cargo is here before that.
[[ " $* " != *" --crate-name image "* ]] || until [ -e "${0%/*}/../build/cargo/image/ready" ]; do sleep 0.2; done

# antt words its linker option for a C compiler.
exec "${@/#link-arg=-Wl,/link-arg=}" -Clinker=rust-lld
