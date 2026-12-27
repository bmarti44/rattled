// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! antt in a dynamic library, for a host that isn't linked with it. `tests/a_librarys_stamp_is_its_own.rs` loads it.
#![forbid(unsafe_code)]

use std::ffi::CString;
use std::ffi::c_char;
use std::sync::OnceLock;

/// The stamp that this library's antt writes into the cache, as C's string. The library keeps it.
pub extern "C" fn antt_stamp_of_this_library() -> *const c_char {
    static STAMP: OnceLock<CString> = OnceLock::new();
    let stamp =
        || CString::new(antt_elab::artifact::kernel_build()).expect("a stamp has no zero byte");
    STAMP.get_or_init(stamp).as_ptr()
}
