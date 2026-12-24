// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::future::ready;
use std::{mem, ptr};

struct Writer<'a> {
    out: &'a mut Vec<u8>,
    size: u8,
}

fn note() {}

fn next(size: &u8) -> u8 {
    *size
}

fn two_fields() -> u8 {
    let mut boxed = Box::new((1, 2));
    let _pointer = &raw mut boxed;
    let one = &mut boxed.0;
    note();
    let other = &mut boxed.1;
    *one + *other
}

/// Only the type before the cast shows what the pointer leads to.
fn two_fields_beside_bytes() -> u8 {
    let mut boxed = Box::new((1, 2));
    let _pointer = &raw mut boxed as *mut u8;
    let one = &mut boxed.0;
    note();
    let other = &mut boxed.1;
    *one + *other
}

fn receiver(writer: &mut Writer<'_>) {
    let _pointer = ptr::from_mut(&mut writer.out);
    writer.out.push(writer.out.len() as u8 + next(&writer.size));
}

async fn receiver_before_an_await(writer: &mut Writer<'_>) {
    writer.out.push(ready(1).await);
    let _pointer = ptr::from_mut(&mut writer.out);
}

struct Holder<'a, 'b>(&'a mut &'b mut Vec<u8>);

/// Only a pointer to the holder shows, and reading that gives a second `&mut`.
fn copied_holder(holder: Holder<'_, '_>) {
    holder.0.push({
        let twin = unsafe { ptr::read(&holder) };
        **twin.0 = Vec::new();
        5
    });
}

/// No raw pointer shows.
fn copied_reference(slot: &mut &mut Vec<u8>) {
    slot.push({
        let twin = unsafe { mem::transmute_copy::<_, &mut &mut Vec<u8>>(&slot) };
        **twin = Vec::new();
        5
    });
}

/// Nor does a type as it is written show the `&mut`.
fn transmuted_holder(holder: Holder<'_, '_>) {
    holder.0.push({
        let twin = unsafe { mem::transmute_copy::<_, Holder<'_, '_>>(&holder) };
        **twin.0 = Vec::new();
        5
    });
}

// These are fine.

fn all_of_the_box() -> u8 {
    let mut boxed = Box::new((1, 2));
    let _pointer = &raw mut boxed;
    let all = &mut *boxed;
    let one = &mut all.0;
    note();
    let other = &mut all.1;
    *one + *other
}

fn argument_first(writer: &mut Writer<'_>) {
    let _pointer = ptr::from_mut(&mut writer.out);
    let argument = writer.out.len() as u8 + next(&writer.size);
    writer.out.push(argument);
}

fn beside_other_pointers(writer: &mut Writer<'_>) {
    let pointer = writer.out.as_mut_ptr();
    unsafe { *pointer = 1 };
    writer.out.push(writer.out.len() as u8 + next(&writer.size));
}

fn main() {}
