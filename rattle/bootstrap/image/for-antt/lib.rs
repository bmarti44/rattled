// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: `memory` is for x86-64 only.

//! Gives stage 0 the image's allocator and memory functions.

#[path = "../allocator.rs"]
mod allocator;

// Another processor has musl's own.
#[cfg(target_arch = "x86_64")]
#[path = "../memory.rs"]
mod memory;

pub use allocator::Allocator as MiMalloc;
