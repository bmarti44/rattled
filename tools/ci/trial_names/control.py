# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""One image that holds all three forms, for the comparison of bytes and of words only. NAMES_FORM says which form a process has, and it tells.

  old      names in an ordered map, two searches for a spelling, no room made ahead, as on main
  buffers  names and their heads in hash maps, one search for a rare spelling, room made ahead
  names    the same, and a fixed table remembers how many parameters a module takes
"""

import sys
from pathlib import Path

CHOICE = """
#[derive(Clone, Copy, PartialEq)]
pub enum NamesForm { Old, Buffers, Names }

pub fn names_form() -> NamesForm {
    static FORM: std::sync::LazyLock<NamesForm> = std::sync::LazyLock::new(|| {
        let (word, form) = match std::env::var("NAMES_FORM").as_deref() {
            Ok("old") => ("old", NamesForm::Old),
            Ok("buffers") => ("buffers", NamesForm::Buffers),
            Ok("names") => ("names", NamesForm::Names),
            _ => panic!("no form is chosen"),
        };
        eprintln!("names-form {word}");
        form
    });
    *FORM
}

pub fn is_old_form() -> bool {
    names_form() == NamesForm::Old
}

impl Names {
    fn lookup_map(&self, name: &str) -> Option<&Named> {
        if is_old_form() { self.ordered.get(name) } else { self.entries.get(name) }
    }

    fn head(&self, name: &str, prefix: &str) -> bool {
        if !is_old_form() { return self.heads.contains_key(name); }
        let from = (std::ops::Bound::Included(prefix), std::ops::Bound::Unbounded);
        self.ordered.range::<str, _>(from).next().is_some_and(|(n, _)| n.starts_with(prefix))
    }
"""

INSERT = """
        if is_old_form() {
            use std::collections::btree_map::Entry as Old;
            match self.ordered.entry(name.clone()) {
                Old::Vacant(free) => _ = free.insert(new),
                Old::Occupied(old) => match (old.into_mut(), new) {
                    (Named::Cons(all), Named::Cons(new)) => all.extend(new),
                    _ => return Err(duplicate_error(&name, "what another hand has admitted")),
                },
            }
            return Ok(());
        }
        match self.entries.entry(name) {"""

FORGET = """
        if is_old_form() {
            match self.ordered.get_mut(name) {
                Some(it) if *it == its => _ = self.ordered.remove(name),
                Some(Named::Cons(all)) => all.retain(|c| ItemRef::Data(c.data) != item),
                _ => {}
            }
            return;
        }
        if let Some(old) = self.entries.get_mut(name)"""

ASKED = """if self.3.is_some() || antt_terms::globals::is_old_form() {
            return count();
        }
        if antt_terms::globals::names_form() == antt_terms::globals::NamesForm::Buffers {
            // (the cell says only whether the form that remembers would have searched too)
            if self.1.parameters.get().is_some() {
                return saved_search(count);
            }
            let found = count();
            _ = self.1.parameters.set(found);
            return found;
        }"""

# What the searches cost that a remembered count would save, measured on the way: of each 32 one is timed, and so is an empty span of time.
TIMED = """fn saved_search(count: impl Fn() -> u32) -> u32 {
    use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
    use std::time::Instant;
    static FILE: std::sync::LazyLock<Option<std::ffi::OsString>> = std::sync::LazyLock::new(|| std::env::var_os("NAMES_TIMED"));
    static ASKED: AtomicU64 = AtomicU64::new(0);
    static SUMS: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];
    let Some(file) = &*FILE else { return count() };
    let asked = ASKED.fetch_add(1, Relaxed);
    if asked % 32 != 0 {
        return count();
    }
    let begun = Instant::now();
    let found = std::hint::black_box(count());
    let took = begun.elapsed();
    let begun = Instant::now();
    let empty = begun.elapsed();
    SUMS[0].fetch_add(1, Relaxed);
    SUMS[1].fetch_add(took.as_nanos() as u64, Relaxed);
    SUMS[2].fetch_add(empty.as_nanos() as u64, Relaxed);
    if asked % 16_384 == 0 {
        let [timed, took, empty] = SUMS.each_ref().map(|it| it.load(Relaxed));
        _ = std::fs::write(file, format!("{asked} asked, {timed} timed, {took} ns, {empty} ns empty\\n"));
    }
    found
}

impl Exports {"""

# What stands in the sources once, and what takes its place.
CHANGES = {
    "antt/crates/antt-terms/src/globals.rs": [
        ("struct Names {", "struct Names {\n    ordered: BTreeMap<Arc<str>, Named>,"),
        ("impl Names {", CHOICE),
        ("match self.entries.entry(name) {", INSERT),
        ("if let Some(old) = self.entries.get_mut(name)", FORGET),
        ("self.tables.named(name).entries.get(name)", "self.tables.named(name).lookup_map(name)"),
        ("named.shelf(x).entries.contains_key(*x)", "named.shelf(x).lookup_map(x).is_some()"),
        ("shelves.read(at).heads.contains_key(name)", "shelves.read(at).head(name, &head)"),
    ],
    "antt/crates/antt-elab/src/scope/exports.rs": [
        (
            "let count = if rest.first()",
            "let count = if antt_terms::globals::is_old_form() {\n"
            "            rest.partition_point(|i| i.spelling == spelling)\n"
            "        } else if rest.first()",
        ),
        ("if self.3.is_some() {\n            return count();\n        }", ASKED),
        ("impl Exports {", TIMED),
    ],
    "rattle/compiler/antt-facade/src/replay.rs": [
        (
            "    group.reserve_nodes(room(",
            "    if antt_terms::globals::is_old_form() {\n        return group;\n    }\n    group.reserve_nodes(room(",
        ),
    ],
}


def install(root):
    for name, changes in CHANGES.items():
        path = root / name
        if not path.exists():
            # (the image's workspace has the facade at another place)
            path = root / name.replace("rattle/compiler/antt-facade/", "facade/")
        text = path.read_text()
        for before, after in changes:
            assert text.count(before) == 1, (name, before)
            text = text.replace(before, after)
        path.write_text(text)


if __name__ == "__main__":
    install(Path(sys.argv[1]))
