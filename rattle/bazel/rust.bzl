# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

"""The flags for all the foreign crates that this workspace builds."""

RUSTC_FLAGS = [
    # TRIAL: so that a profile can follow the calls.
    "-Cforce-frame-pointers=yes",
    # Two passes that antt is built without.
    "-Cllvm-args=-opt-disable=ipsccp,argpromotion",
    # Otherwise there is a line of output for every pass.
    "-Cllvm-args=-opt-bisect-verbose=false",
]
