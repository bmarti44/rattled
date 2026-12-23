// SPDX-License-Identifier: Apache-2.0

//! An interface has one part for each module.

use antt_formats::archive::{listed, written};

#[test]
fn a_module_that_is_listed_twice_is_refused() {
    let part = |module: &str, byte| (module.to_string(), vec![byte]);
    let read = |parts: &[_]| listed(&written("a build", "M", parts));
    let (root, parts) = read(&[part("M", 1), part("M.N", 2)]).expect("each module has one part");
    assert_eq!(
        (&*root, &parts["M"][..], &parts["M.N"][..]),
        ("M", &[1][..], &[2][..])
    );
    for second in [1, 2] {
        let refused = read(&[part("M", 1), part("M", second)]).expect_err("M has two parts");
        assert!(refused.contains("the interface is damaged"), "{refused}");
    }
}
