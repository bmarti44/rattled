// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! The builder and printer drive thousands of files each through a fresh entry. They compare the groups,
//! records and prints of the files. Only the fixed library Prim.Derive can come from a checked file.
//! Each entry still elaborates Prim, derives its definitions, checks every loaded item in its own kernel
//! and opens the imports as before. No session state or writable directory goes from one file to another.

use crate::artifact::BuiltIn;
use crate::session::{Cache, CheckOptions, NoModules, check_with};
use antt_terms::StackBudget;
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};

thread_local! {
    // Set only on the new thread that drives a file. It ends with that file, also on a panic.
    static FROM: std::cell::RefCell<Option<PathBuf>> = const { std::cell::RefCell::new(None) };
}

pub(crate) fn for_check(opts: &CheckOptions, reads: bool) -> Option<BuiltIn> {
    FROM.with_borrow(|path| {
        let path = path.as_ref()?;
        let stack = opts.limits.stack;
        if !reads
            || opts.cache.is_some()
            || opts.record_info
            || opts.kernel.is_some()
            || !opts.natives.registry().names().is_empty()
            || stack.bytes() != antt_terms::STACK_BYTES
            || opts.limits != antt_terms::store::Limits::on(stack)
        {
            return None;
        }
        // No added native extensions. The file is read-only and the normal build and text keys apply.
        Some(BuiltIn::open(path, "", true, false))
    })
}

/// One writer before the workers start. The caller holds the folder until every drive has ended.
pub(super) struct ForFiles(Option<PathBuf>);

impl ForFiles {
    pub(super) fn new(wanted: bool) -> Self {
        if !wanted || !crate::artifact::build_is_identified() {
            return Self(None);
        }
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let number = NEXT.fetch_add(1, Ordering::Relaxed);
        let dir = std::env::temp_dir().join(format!("antt-derive-{}-{number}", std::process::id()));
        std::fs::create_dir(&dir).expect("a new folder for Prim.Derive");
        let owner = Self(Some(dir.clone()));
        antt_terms::with_large_stack(move |stack| {
            let opts = CheckOptions {
                cache: Some(Cache { dir, threads: 0 }),
                ..CheckOptions::on(stack)
            };
            let fresh = check_with("", "Main", &mut NoModules, opts);
            assert!(fresh.stopped.is_none());
            assert!(fresh.elaboration_from_cache().is_empty());
        });
        owner
    }

    pub(super) fn drive<T: Send + 'static>(
        &self,
        run: impl FnOnce(StackBudget) -> T + Send + 'static,
    ) -> T {
        let dir = self.0.clone();
        antt_terms::with_large_stack(move |stack| {
            FROM.set(dir);
            run(stack)
        })
    }
}

impl Drop for ForFiles {
    fn drop(&mut self) {
        if let Some(dir) = &self.0 {
            let _ = std::fs::remove_dir_all(dir);
        }
    }
}

#[test]
fn the_drivers_load_the_same_prelude_that_a_fresh_session_elaborates() {
    let check = |stack| {
        let c = check_with("", "Main", &mut NoModules, CheckOptions::on(stack));
        assert!(c.stopped.is_none());
        assert!(c.globals.trust_report().on_trust.is_empty());
        let loaded = c.elaboration_from_cache().join(" ");
        let table = c.table.left_behind(&c.globals);
        (loaded, (table, super::entry::items_of(&c.globals)))
    };
    let (loaded, expected) = antt_terms::with_large_stack(check);
    assert!(loaded.is_empty());
    let files = ForFiles::new(true);
    for _ in 0..2 {
        let (loaded, actual) = files.drive(check);
        assert_eq!(loaded, if files.0.is_some() { "Prim.Derive" } else { "" });
        assert_eq!(actual, expected);
    }
    // Exercise both full drivers from source too, including the builder's record comparisons
    // and the printed text's second reading. Neither driver gets a cache for imports.
    let run = |stack| {
        let file = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../fixtures/surface/accept/opaque/AMutualBlockUnfoldsAsAWhole.antt");
        let src = std::fs::read_to_string(&file).expect("fixture");
        let (groups, driven) = super::entry::replayed_through_the_builder(&file, &src, stack, None);
        assert!(driven && groups >= 10);
        let places = super::print::held(&file, stack, None)
            .expect("read back")
            .expect("driven");
        (groups, places)
    };
    let fresh = antt_terms::with_large_stack(run);
    assert_eq!(files.drive(run), fresh);
}
