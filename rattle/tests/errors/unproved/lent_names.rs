// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// For what the caller writes, a permission counts only if the caller also writes the lint's name.

lent::named!(allow first { unsafe { *(&1 as *const u8) } });

lent::noted!(#[allow(unproved_code)] second { unsafe { *(&2 as *const u8) } });

// The macro's own is for what it writes itself.
lent::permitted!(third);
