// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Only the Linux CI sandbox may supply or take. Decline on a missing observation.
//! Never change process-wide permissions or limits in the multithreaded compiler.

use super::{Encoder, Hash, Path, Tree, fs};
use std::collections::BTreeMap;
use std::os::unix::fs::MetadataExt;

pub(super) fn check(own: &Path, original: &Tree, to: &mut Encoder) -> Option<()> {
    let parent = own.parent()?;
    let folder = if original.is_empty() {
        if parent.as_os_str().is_empty() {
            Path::new(".")
        } else {
            parent
        }
    } else {
        own
    };
    if cfg!(target_os = "linux") {
        linux(folder, to)?;
    } else if !cfg!(test) {
        return None;
    }
    // Check the effective defaults, including inherited ACLs. Use exclusive creation, and
    // remove only our own entries. Failure to create a directory can itself be a refusal.
    let probe = folder.join(format!(".antt-permissions-{}", std::process::id()));
    fs::create_dir(&probe).ok()?;
    let dir = probe.metadata();
    let file = probe.join("file");
    let made = fs::File::create_new(&file).map(|f| {
        let info = f.metadata();
        fs::remove_file(&file).ok()?;
        info.ok()
    });
    fs::remove_dir(&probe).ok()?;
    let dir = dir.ok()?;
    let file = made.ok()??;
    (dir.mode() & 0o7777 == 0o755 && file.mode() & 0o7777 == 0o644).then_some(())?;
    // Restoration must never turn a read-only file into a writable one by unlinking it.
    for (name, (mode, data)) in original {
        let meta = own.join(name).symlink_metadata().ok()?;
        let need = if data.is_some() { 0o600 } else { 0o700 };
        (meta.uid() == dir.uid() && mode & need == need && (data.is_none() || meta.nlink() == 1)).then_some(())?;
    }
    Some(())
}

fn status(text: &str, to: &mut Encoder) -> Option<()> {
    let mut fields = BTreeMap::new();
    for line in text.lines() {
        let (name, value) = line.split_once(':')?;
        fields.insert(name, value.trim()).is_none().then_some(())?;
    }
    for (key, value) in [
        ("Umask", "0022"),
        ("TracerPid", "0"),
        ("Seccomp", "0"),
        ("Seccomp_filters", "0"),
        ("CapInh", "0000000000000000"),
        ("CapPrm", "0000000000000000"),
        ("CapEff", "0000000000000000"),
        ("CapAmb", "0000000000000000"),
    ] {
        (fields.remove(key)? == value).then_some(())?;
    }
    for key in ["Uid", "Gid"] {
        let ids = fields.remove(key)?.split_ascii_whitespace().collect::<Vec<_>>();
        (ids.len() == 4 && ids[0].parse::<u32>().ok()? != 0 && ids.iter().all(|id| id == &ids[0])).then_some(())?;
        ids[0].hash(to);
    }
    for key in [
        "Groups",
        "CapBnd",
        "NoNewPrivs",
        "SigBlk",
        "SigIgn",
        "SigCgt",
        "Cpus_allowed",
        "Mems_allowed",
        "THP_enabled",
    ] {
        let value = fields.remove(key)?;
        (!value.is_empty() || key == "Groups").then_some(())?;
        value.hash(to);
    }
    // Identity, occupancy, pending work and statistics are not checker settings. Fail closed
    // on a new status field until it has been classified.
    let ignored = "Name State Tgid Ngid Pid PPid FDSize NStgid NSpid NSpgid NSsid Kthread
        VmPeak VmSize VmLck VmPin VmHWM VmRSS RssAnon RssFile RssShmem VmData VmStk VmExe
        VmLib VmPTE VmSwap HugetlbPages CoreDumping Threads SigQ SigPnd ShdPnd
        Cpus_allowed_list Mems_allowed_list voluntary_ctxt_switches nonvoluntary_ctxt_switches";
    for name in ignored.split_ascii_whitespace() {
        fields.remove(name);
    }
    for name in fields.keys() {
        if !matches!(
            *name,
            "untag_mask"
                | "Speculation_Store_Bypass"
                | "SpeculationIndirectBranch"
                | "x86_Thread_features"
                | "x86_Thread_features_locked"
        ) {
            return None;
        }
    }
    fields.hash(to);
    Some(())
}

fn read(path: impl AsRef<Path>) -> Option<String> {
    fs::read_to_string(path).ok().filter(|value| !value.trim().is_empty())
}

fn limits(text: &str, to: &mut Encoder) -> Option<()> {
    let mut lines = text.lines();
    lines.next()?.strip_prefix("Limit ")?;
    for label in [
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
    ] {
        let mut row = lines
            .next()?
            .strip_prefix("Max ")?
            .strip_prefix(label)?
            .split_ascii_whitespace();
        for _ in 0..2 {
            let value = row.next()?;
            if value != "unlimited" {
                value.parse::<u64>().ok()?;
            }
        }
    }
    lines.next().is_none().then_some(())?;
    text.hash(to);
    Some(())
}

fn cgroup(to: &mut Encoder) -> Option<()> {
    let group = read("/proc/thread-self/cgroup")?;
    let relative = group.trim_end().strip_prefix("0::/")?;
    let root = Path::new("/sys/fs/cgroup");
    let mut here = root.join(relative);
    (here.starts_with(root) && here.canonicalize().ok()? == here && here.join("cgroup.procs").is_file())
        .then_some(())?;
    here.components().count().hash(to);
    read(root.join("cgroup.controllers"))?.hash(to);
    while here != root {
        let parent = here.parent()?;
        let controls = fs::read_to_string(parent.join("cgroup.subtree_control")).ok()?;
        controls.hash(to);
        for (controller, names) in [
            ("cpu", "cpu.max cpu.max.burst cpu.weight"),
            (
                "memory",
                "memory.min memory.low memory.high memory.max memory.swap.max memory.oom.group",
            ),
            ("pids", "pids.max"),
            ("cpuset", "cpuset.cpus.effective cpuset.mems.effective"),
        ] {
            if controls.split_ascii_whitespace().any(|it| it == controller) {
                for name in names.split_ascii_whitespace() {
                    read(here.join(name))?.hash(to);
                }
            }
        }
        here = parent.to_owned();
    }
    Some(())
}

// Bind mount flags, filesystem type and superblock options along the actual paths.
// Device numbers, mount IDs and Bazel's per-sandbox directory names do not travel.
fn mounts(text: &str, path: &Path, to: &mut Encoder) -> Option<()> {
    let mut found = false;
    for line in text.lines() {
        let (left, right) = line.split_once(" - ")?;
        let mut columns = left.split_ascii_whitespace();
        let point = columns.nth(4)?;
        (!point.contains('\\') && Path::new(point).is_absolute()).then_some(())?;
        if path.starts_with(point) {
            let mut tail = right.split_ascii_whitespace();
            (columns.next()?, tail.next()?, tail.nth(1)?).hash(to);
            found |= point == "/";
        }
    }
    found.then_some(())?;
    "".hash(to);
    Some(())
}

fn environment(vars: impl Iterator<Item = (std::ffi::OsString, std::ffi::OsString)>, to: &mut Encoder) -> Option<()> {
    let mut settings = BTreeMap::new();
    for (key, value) in vars {
        match key.to_str()? {
            // The facade never searches PATH or uses the shell. Locations of receipts and
            // scratch are private to the job. The limit words themselves are in the question.
            "PWD"
            | "OLDPWD"
            | "SHLVL"
            | "_"
            | "PATH"
            | "TMPDIR"
            | "RATTLED_ANSWERS"
            | "RATTLED_ANSWER_STEP"
            | "RATTLED_ANSWER_LIMITS" => (),
            #[cfg(test)]
            "TEST_RESTRICTIVE_MASK" => (),
            "GLIBC_TUNABLES" | "LANG" | "LC_ALL" | "TZ" => {
                settings.insert(key, value);
            }
            _ => return None,
        }
    }
    (settings.get(std::ffi::OsStr::new("LC_ALL"))? == "C").then_some(())?;
    settings.hash(to);
    Some(())
}

fn linux(folder: &Path, to: &mut Encoder) -> Option<()> {
    // Bare unit tests can inherit Cargo settings. The Linux trial uses the CI environment.
    if !cfg!(test) || std::env::var_os("RATTLED_ANSWER_LIMITS").is_some() {
        environment(std::env::vars_os(), to)?;
    }
    status(&read("/proc/self/status")?, to)?;
    status(&read("/proc/thread-self/status")?, to)?;
    (read("/proc/thread-self/personality")?.trim() == "00000000").then_some(())?;
    (read("/proc/thread-self/attr/current")?.trim() == "unconfined").then_some(())?;
    limits(&read("/proc/self/limits")?, to)?;
    cgroup(to)?;
    let cwd = std::env::current_dir().ok()?;
    (fs::read_link("/proc/thread-self/root").ok()? == Path::new("/")
        && fs::read_link("/proc/thread-self/cwd").ok()? == cwd)
        .then_some(())?;
    let table = read("/proc/thread-self/mountinfo")?;
    for path in [&cwd, &folder.canonicalize().ok()?, Path::new("/sys/fs/cgroup")] {
        mounts(&table, path, to)?;
    }
    // Only stdin, stdout, stderr and this directory stream.
    let mut fds = fs::read_dir("/proc/thread-self/fd")
        .ok()?
        .map(|entry| entry.ok()?.file_name().to_str()?.parse::<u32>().ok())
        .collect::<Option<Vec<_>>>()?;
    fds.sort_unstable();
    (fds == [0, 1, 2, 3]).then_some(())?;
    let memory = read("/proc/meminfo")?;
    for label in ["MemTotal:", "SwapTotal:", "CommitLimit:"] {
        memory.lines().find(|line| line.starts_with(label))?.hash(to);
    }
    for name in "kernel/osrelease kernel/pid_max kernel/threads-max kernel/randomize_va_space
        vm/max_map_count vm/mmap_min_addr vm/overcommit_memory vm/overcommit_ratio vm/overcommit_kbytes
        vm/mmap_rnd_bits vm/nr_hugepages vm/oom_kill_allocating_task vm/min_free_kbytes vm/admin_reserve_kbytes vm/user_reserve_kbytes vm/legacy_va_layout
        fs/file-max fs/nr_open fs/protected_symlinks fs/protected_hardlinks fs/protected_fifos fs/protected_regular"
        .split_ascii_whitespace() {
        read(Path::new("/proc/sys").join(name))?.hash(to);
    }
    Some(())
}

#[cfg(test)]
mod tests;
