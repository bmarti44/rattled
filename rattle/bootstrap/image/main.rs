// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: `memory` is for x86-64 only. For a trial, `profiled` says who holds the memory.

//! Gathers what the compiler calls. Stage 1 writes the two files that this names.

#![no_main]

// (allocator.rs with counters, and beside it, since the program of the proof checker has that one too)
#[path = "counted.rs"]
mod allocator;
// Another processor has musl's own.
#[cfg(target_arch = "x86_64")]
mod memory;
mod profiled;

#[path = "antt.shims"]
mod shims;

// This object has `main`, and a table of the shims.
#[link(name = "rattle.imports", kind = "static", modifiers = "+verbatim")]
unsafe extern "C" {}

#[global_allocator]
static ALLOCATOR: profiled::Profiled = profiled::Profiled;
