// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use low::Make;

pub use low::both;

struct Hidden;

impl Make<Hidden> for i32 {
    fn make(_: Hidden) -> i32 {
        -1
    }
}
