// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#[test]
fn a_smaller_arena_refuses_a_previously_good_question() {
    let b = setup("arena");
    let mut text = String::from("from Prim.Native.String use String\n");
    for i in 0..96 {
        text += &format!("pub item{i} : String\nitem{i} = \"{}item{i}\"\n", "a".repeat(6144));
    }
    let make = || b.over("logic", &text);
    fs::write(b.place("mode"), "fill").unwrap();
    let step = trace(&b, "base");
    assert!(ask(&b, &step, "out", "512", make()).is_accepted());
    let log = fs::read_to_string(step.join("answers")).unwrap();
    let mut row = log.split_whitespace();
    let (key, digest) = (row.next().unwrap(), row.next().unwrap());
    let old = b.place("old").join(key);
    fs::copy(b.place("new").join(format!("{key}.{digest}")), &old).unwrap();
    fs::write(old.with_extension("from"), format!("42 {digest}")).unwrap();
    fs::remove_dir_all(b.place("out")).unwrap();
    fs::write(b.place("mode"), "take").unwrap();
    let small = std::env::temp_dir().join("small-arena");
    fs::write(&small, "").unwrap();
    assert_eq!(antt_terms::address_space_limit(), Some(32 << 20));
    let step = trace(&b, "limited");
    let taken = ask(&b, &step, "out", "512", make());
    let fresh = b.check(make(), "fresh").unwrap_err();
    fs::remove_file(small).unwrap();
    assert!(fresh.contains("literal bytes"), "{fresh}");
    assert!(!taken.is_accepted());
    assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "0\n");
    assert_ne!(fs::read_to_string(step.join("answers")).unwrap().split_whitespace().next(), Some(key));
}
