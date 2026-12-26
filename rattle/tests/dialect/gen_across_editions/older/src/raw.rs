// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! One file may have both spellings.

use crate::Plain;

trait Other {
    fn r#gen(&self) -> u8;
}

impl Other for Plain {
    fn gen(&self) -> u8 {
        9
    }
}

pub fn both() -> (u8, u8, u8) {
    let r#gen = Plain.r#gen() + Plain.gen() + Other::gen(&Plain);
    (gen, crate::kind_of!(gen 1), crate::kind_of!(r#gen 1))
}
