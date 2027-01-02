// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use std::os::unix::fs::symlink;

use super::*;
use crate::project::question::tests::{Build, IS_SMALL};

fn setup(test: &str) -> Build {
    let b = Build::new(test);
    b.set_limit(1);
    b.check_logic("logic");
    for folder in ["trace", "new", "old"] {
        fs::create_dir(b.place(folder)).unwrap();
    }
    b
}

fn trace(b: &Build, label: &str) -> PathBuf {
    let step = b.place("trace").join(label);
    fs::create_dir(&step).unwrap();
    for file in ["calls", "asked", "answers"] {
        File::create(step.join(file)).unwrap();
    }
    step
}

fn ask(b: &Build, step: &Path, output: &str, limits: &str, p: Project) -> Report {
    perform(p, b.place(output), 2, limits, &b.place(""), step).unwrap()
}

fn fill(b: &Build) -> (String, PathBuf) {
    fs::write(b.place("mode"), "fill").unwrap();
    let step = trace(b, "one");
    let answer = ask(b, &step, "out", "512", b.over("logic", IS_SMALL));
    assert!(answer.is_accepted());
    let text = fs::read_to_string(step.join("answers")).unwrap();
    let words = text.split_ascii_whitespace().collect::<Vec<_>>();
    let [key, digest, "0"] = words[..] else {
        panic!("{text}")
    };
    let to = b.place("old").join(key);
    fs::copy(b.place("new").join(format!("{key}.{digest}")), &to).unwrap();
    fs::write(to.with_extension("from"), format!("42 {digest}")).unwrap();
    fs::write(b.place("mode"), "take").unwrap();
    (key.to_string(), to)
}

#[test]
fn two_calls_one_hit_one_smaller_limit_and_a_weekly_check() {
    let b = setup("two");
    let (key, _) = fill(&b);
    fs::rename(b.place("out"), b.place("saved")).unwrap();
    let step = trace(&b, "two");
    let a = ask(&b, &step, "out", "512", b.over("logic", IS_SMALL));
    fs::rename(b.place("out"), b.place("taken")).unwrap();
    let fresh = ask(&b, &step, "out", "256", b.over("logic", IS_SMALL));
    fs::rename(b.place("out"), b.place("smaller")).unwrap();
    assert_eq!(fs::read_to_string(step.join("calls")).unwrap(), "11");
    assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "1\n");
    let log = fs::read_to_string(step.join("answers")).unwrap();
    assert!(log.starts_with(&key) && log.lines().next().unwrap().ends_with(" 42"));
    assert!(!log.lines().nth(1).unwrap().starts_with(&key));
    assert_eq!(a.interface(), fresh.interface());
    fs::write(b.place("mode"), "weekly").unwrap();
    let step = trace(&b, "week");
    let week = ask(&b, &step, "out", "512", b.over("logic", IS_SMALL));
    assert_eq!(week.interface(), a.interface());
    assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "0\n");
    assert_eq!(
        fs::read(step.join("answers")).unwrap(),
        fs::read(b.place("trace/one/answers")).unwrap()
    );
    assert!(!b.files_in("taken").is_empty());
    assert_eq!(b.files_in("taken"), b.files_in("out"));
    assert_eq!(
        tree(&b.place("saved"), false).unwrap(),
        tree(&b.place("taken"), false).unwrap()
    );
}

#[test]
fn a_broken_packet_and_an_axiom_both_ask_again_and_no_refusal_is_written() {
    let b = setup("broken");
    let (key, old) = fill(&b);
    fs::remove_dir_all(b.place("out")).unwrap();
    let mut bytes = fs::read(&old).unwrap();
    *bytes.last_mut().unwrap() ^= 1;
    fs::write(&old, &bytes).unwrap();
    assert!(read(&b.place("old"), &key).is_err());
    let step = trace(&b, "again");
    assert!(ask(&b, &step, "out", "512", b.over("logic", IS_SMALL)).is_accepted());
    fs::remove_file(&old).unwrap();
    let digest = fs::read_to_string(old.with_extension("from")).unwrap().split_off(3);
    let new = b.place("new").join(format!("{key}.{digest}"));
    symlink(&new, &old).unwrap();
    assert!(read(&b.place("old"), &key).is_err());
    fs::remove_file(&old).unwrap();
    fs::copy(&new, &old).unwrap();
    let mut p = b.over("logic", IS_SMALL);
    p.accept_axiom("Prim.Axiom.lem");
    ask(&b, &step, "axiom", "512", p);
    let expected = name(
        &b.over("logic", &IS_SMALL.replace("≤ 1", "≤ 0")),
        &b.place("bad"),
        2,
        "512",
    )
    .unwrap();
    let refused = ask(
        &b,
        &step,
        "bad",
        "512",
        b.over("logic", &IS_SMALL.replace("≤ 1", "≤ 0")),
    );
    assert!(!refused.is_accepted());
    assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "0\n1\n2\n");
    assert_eq!(b.place("new").read_dir().unwrap().count(), 1);
    assert_eq!(
        fs::read_to_string(step.join("answers")).unwrap().lines().last(),
        Some(format!("{expected} - 0").as_str())
    );
}

#[test]
fn an_interface_is_bound_to_the_question_and_no_link_can_escape() {
    let b = setup("files");
    let (key, old) = fill(&b);
    let bytes = fs::read(old).unwrap();
    assert!(decode(&bytes, &"b".repeat(64)).is_none());
    assert!(decode(&bytes[..12], &key).is_none());
    for name in [
        "child//dir",
        "child/./file",
        "sub/../peer",
        "name\0end",
        "/absolute",
        "extra/",
    ] {
        let mut bad = bytes.clone();
        for field in [name.as_bytes(), &0o755u32.to_le_bytes(), &[0]] {
            bad.extend((field.len() as u64).to_le_bytes());
            bad.extend(field);
        }
        assert!(decode(&bad, &key).is_none(), "{name}");
    }
    let mut answer = decode(&bytes, &key).unwrap().0;
    answer.computed = vec![vec![1, 2], vec![]];
    answer.described = vec!["First".to_string(), "Second".to_string()];
    let file = b.place("packet");
    write(&file, &key, &answer, &b.place("out")).unwrap();
    let bytes = fs::read(file).unwrap();
    let (copy, modules) = decode(&bytes, &key).unwrap();
    assert_eq!(copy.computed, answer.computed);
    assert_eq!(copy.described, answer.described);
    let dir = b.place("out");
    symlink(&dir, b.place("link")).unwrap();
    assert!(restore(modules, &b.place("link")).is_err());
    let before = tree(&dir, false).unwrap();
    let path = dir.join(before.iter().find(|(_, (_, digest))| digest.is_some()).unwrap().0);
    fs::write(&path, b"changed").unwrap();
    assert_ne!(before, tree(&dir, false).unwrap());
}

#[test]
fn too_long_for_the_original_mount_refuses_even_with_a_short_answer() {
    let b = setup("long_mount");
    fill(&b);
    fs::remove_dir_all(b.place("out")).unwrap();
    let last = if cfg!(target_os = "macos") { 1024 } else { 4096 };
    let mut long = b.folder("src");
    long.push_str(&"/.".repeat((last - 3 - long.len()) / 2));
    assert!(fs::read(Path::new(&long).join("Lib.antt")).is_err());
    let make = || {
        let mut p = b.over("logic", IS_SMALL);
        p.folders[0].1 = PathBuf::from(&long);
        p
    };
    let step = trace(&b, "long");
    let taken = ask(&b, &step, "out", "512", make());
    let fresh = b.check(make(), "fresh");
    assert!(fresh.is_err());
    assert!(!taken.is_accepted());
    assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "0\n");
    assert!(name(&make(), &b.place("fresh"), 2, "512").is_none());
}

#[test]
fn a_restrictive_mask_cannot_hide_a_refusal() {
    // Change only a child's mask. Preparing a trace and the old answer needs normal permissions.
    const ROOT: &str = "TEST_RESTRICTIVE_MASK";
    if let Some(path) = env::var_os(ROOT) {
        let b = std::mem::ManuallyDrop::new(Build(path.into()));
        let step = b.place("trace/masked");
        let answer = ask(&b, &step, "out", "512", b.over("logic", IS_SMALL));
        let clean = || {
            if b.place("out").exists() {
                fs::set_permissions(b.place("out"), fs::Permissions::from_mode(0o700)).unwrap();
                fs::remove_dir_all(b.place("out")).unwrap();
            }
        };
        clean();
        let fresh = b.check(b.over("logic", IS_SMALL), "out");
        clean();
        assert!(fresh.unwrap_err().contains("Permission denied"));
        assert!(!answer.is_accepted(), "a stored success hid a fresh refusal");
        assert_eq!(fs::read_to_string(step.join("asked")).unwrap(), "0\n");
        assert_eq!(fs::read_to_string(step.join("answers")).unwrap(), "- - 0\n");
        return;
    }
    let b = setup("mask");
    fill(&b);
    fs::remove_dir_all(b.place("out")).unwrap();
    trace(&b, "masked");
    let status = std::process::Command::new("/bin/sh")
        .args(["-c", "umask 0777 && exec \"$@\"", "mask"])
        .arg(env::current_exe().unwrap())
        .args([
            "--exact",
            "check::answers::tests::a_restrictive_mask_cannot_hide_a_refusal",
        ])
        .env(ROOT, b.place(""))
        .status()
        .unwrap();
    assert!(status.success());
    assert_eq!(fs::read_to_string(b.place("trace/masked/asked")).unwrap(), "0\n");
}
