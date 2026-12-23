// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Arguments that are calls with more than one answer. Where a `let` has the type, that picks one.

struct Two;

impl AsRef<[u8]> for Two {
    fn as_ref(&self) -> &[u8] {
        b"unsized"
    }
}

impl AsRef<&'static [u8]> for Two {
    fn as_ref(&self) -> &&'static [u8] {
        &(b"sized" as &[u8])
    }
}

struct Own(u8);

impl AsRef<Own> for Own {
    fn as_ref(&self) -> &Own {
        self
    }
}

impl AsRef<[u8]> for Own {
    fn as_ref(&self) -> &[u8] {
        b"own"
    }
}

fn number(own: &Own) -> u8 {
    own.0
}

fn same<P: PartialEq + ?Sized>(one: &P, other: &P) -> bool {
    one == other
}

pub fn show() {
    let bytes: &[u8] = b"sized";
    let other: &[u8] = Two.as_ref();
    println!("{:?} {}", bytes.cmp(other), same(bytes, other));
    println!("{:?}", bytes.cmp(<Two as AsRef<[u8]>>::as_ref(&Two)));

    let list = vec![1u8, 2];
    let part: &[u8] = list.as_ref();
    println!("{part:?} {}", number(Own(3).as_ref()));
}
