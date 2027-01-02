// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

use super::*;
use crate::project::question::tests::Build;
use std::os::unix::fs::PermissionsExt;

const STATUS: &str = "Umask: 0022
TracerPid: 0
Uid: 1001 1001 1001 1001
Gid: 1002 1002 1002 1002
Groups: 1001 27
CapInh: 0000000000000000
CapPrm: 0000000000000000
CapEff: 0000000000000000
CapBnd: 000001ffffffffff
CapAmb: 0000000000000000
NoNewPrivs: 1
Seccomp: 0
Seccomp_filters: 0
SigBlk: 0000000000000000
SigIgn: 0000000000001000
SigCgt: 0000000100000000
Cpus_allowed: f
Mems_allowed: 1
THP_enabled: 1
";

fn sum(f: impl FnOnce(&mut Encoder) -> Option<()>) -> Option<String> {
    let mut key = Encoder::default();
    f(&mut key)?;
    Some(key.0.finish().to_hex())
}

#[test]
fn process_fields_are_required_and_bound() {
    let key = |s: &str| sum(|e| status(s, e));
    let original = key(STATUS);
    assert!(original.is_some());
    for line in STATUS.lines() {
        let (name, _) = line.split_once(':').unwrap();
        assert_eq!(key(&STATUS.replace(&format!("{line}\n"), "")), None, "{name}");
        assert_eq!(key(&format!("{STATUS}{line}")), None, "{name}");
        assert_ne!(key(&STATUS.replace(line, &format!("{name}: 1a"))), original, "{name}");
    }
    for wrong in [
        "Umask: 0777",
        "Seccomp: 2",
        "Uid: 1001 1001 1001 0",
        "CapEff: 0000000000000001",
    ] {
        let line = STATUS
            .lines()
            .find(|s| s.starts_with(wrong.split_once(':').unwrap().0))
            .unwrap();
        assert_eq!(key(&STATUS.replace(line, wrong)), None);
    }
    assert_eq!(key(&format!("{STATUS}Unreviewed: 0")), None);
    assert_eq!(key(&format!("{STATUS}Pid: 724")), original);
}

#[test]
fn changed_or_incomplete_limits() {
    let names = [
        "cpu time",
        "file size",
        "data size",
        "stack size",
        "core file size",
        "resident set",
        "processes",
        "open files",
        "locked memory",
        "address space",
        "file locks",
        "pending signals",
        "msgqueue size",
        "nice priority",
        "realtime priority",
        "realtime timeout",
    ];
    let lines = names.map(|name| format!("Max {name} 128 unlimited"));
    let all = format!("Limit Soft Hard\n{}", lines.join("\n"));
    let key = |s: &str| sum(|e| limits(s, e));
    let original = key(&all);
    assert!(original.is_some());
    for line in lines {
        assert_eq!(key(&all.replace(&line, "")), None);
        for word in ["128", "unlimited"] {
            let changed = key(&all.replace(&line, &line.replace(word, "32")));
            assert!(changed.is_some());
            assert_ne!(original, changed);
        }
    }
}

#[test]
fn mount_flags_locale_and_allocator_matter() {
    let key = |text: &str| sum(|e| mounts(text, Path::new("/work"), e));
    let text = "1 2 3 / / rw - ext4 /dev/root rw\n2 3 4 / /work rw - tmpfs tmpfs rw";
    assert!(key(text).is_some());
    assert_ne!(key(text), key(&text.replace("/work rw", "/work ro")));
    assert_eq!(key(&text.replace(" / / rw", " / /other rw")), None);
    let env = |pairs: &[(&str, &str)]| sum(|e| environment(pairs.iter().map(|&(k, v)| (k.into(), v.into())), e));
    let standard = ("LC_ALL", "C");
    assert!(env(&[standard]).is_some());
    assert_eq!(env(&[]), None);
    assert_eq!(env(&[("LC_ALL", "other")]), None);
    for name in ["LD_PRELOAD", "ANTT_TIME", "MALLOC_ARENA_MAX", "UNKNOWN"] {
        assert_eq!(env(&[standard, (name, "x")]), None);
    }
    assert_ne!(env(&[standard]), env(&[standard, ("GLIBC_TUNABLES", "x")]));
}

#[test]
fn an_existing_read_only_or_shared_output_is_never_replaced() {
    let b = Build::new("readonly");
    let original = b.place("src");
    let name = || sum(|e| check(&original, &super::super::tree(&original, false).ok()?, e));
    assert!(name().is_some());
    let file = b.place("src/Lib.antt");
    fs::set_permissions(&file, fs::Permissions::from_mode(0o444)).unwrap();
    assert_eq!(name(), None);
    fs::set_permissions(&file, fs::Permissions::from_mode(0o644)).unwrap();
    fs::hard_link(&file, b.place("other")).unwrap();
    assert_eq!(name(), None);
}
