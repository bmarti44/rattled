// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The arm or the element that decides the type of the others is moved, so a `move` closure captures and uses it up.

#![allow(unused_mut)]

struct Loud(&'static str);

impl Drop for Loud {
    fn drop(&mut self) {
        print!(" -{}", self.0);
    }
}

fn coerced(a: &mut Box<[u8; 2]>, b: &mut [u8; 2], flag: bool) {
    let mut v = Loud("coerced");
    let mut f = move || {
        let _keep = &v;
        let s = match flag { true => a, false => b };
        s[0] = 1;
    };
    f();
    print!(" after");
    print!(" dropped");
}

fn element(a: &mut Box<[u8; 2]>, b: &mut [u8; 2]) {
    let v = Loud("element");
    let mut f = move || {
        let _keep = &v;
        let [s, t] = [a, b];
        s[0] = t[0];
    };
    f();
    print!(" after");
}

fn main() {
    print!("coerced:"); coerced(&mut Box::new([0, 1]), &mut [2, 3], true); println!();
    print!("element:"); element(&mut Box::new([0, 1]), &mut [2, 3]); println!();
}
