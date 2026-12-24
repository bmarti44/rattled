// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A constant can't depend on itself through a type, a generic argument, a pattern or a block with items.

const TYPE: usize = { let _list: [u8; TYPE]; 1 };

const fn same<const N: usize>() -> usize { N }
const ARGUMENT: usize = same::<{ ARGUMENT }>();

const PATTERN: u8 = match 1 { PATTERN => 1, _ => 2 };

const ITEMS: u8 = { const fn one() -> u8 { 1 } ITEMS + one() };

const FIRST: usize = { let _list: [u8; SECOND]; 1 };
const SECOND: usize = FIRST;
