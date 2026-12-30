// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! A check that loads the lower steps' modules first, and only then asks what it is to check. For a host that forks in between:
//! the parent never gets an answer, and each child goes on with a job of its own, as if it had loaded all of that itself.
//!
//! **Until then nothing of a program is here.** The host begins it with a project and with options that name none, no root,
//! and an empty cache directory that nobody else uses. So what somebody forgets to make anew for a job is empty, and not another
//! program's. Three things hold a job to that:
//! - [`Checking::what_is_left`] and its like go through every field, by patterns without `..`. A new field doesn't compile
//!   until it is in one of three groups: the lower steps' (it stays), empty (looked at before the host is asked), or the
//!   job's (made anew in [`Checking::takes`]).
//! - [`differ`] does the same for the options. What isn't the job's own has to be equal.
//! - The prelude's questions about the job's project and its lower steps are asked again, by the function that a check begins
//!   with ([`super::super::prelude::asked`]). So a module of the job's that has the name of one that is loaded is noticed there.
//!
//! In doubt the job is not served ([`Served::OnItsOwn`]), and the host has it checked in a process of its own.
//!
//! What a check says must not go by what else its session holds (docs/packaging.md). A child holds more than its program reaches.

use super::*;
use crate::plugin::WithPlugins;
use antt_terms::globals::ItemRef;

/// What is to be loaded before a job is known, by its names. It is a hint: what is missing is loaded when a job wants it. An item
/// that no module has is passed over, and for a module that nobody has no job is served.
#[derive(Clone, Debug, Default)]
pub struct ToLoad {
    pub modules: Vec<String>,
    /// those of them that are opened
    pub opened: Vec<String>,
    /// their kernel items, each with its module
    pub items: Vec<(String, String)>,
    /// and the definitions among those whose bodies come too
    pub bodies: Vec<String>,
}

/// What a host wants checked, once it has been asked.
pub struct Job {
    /// by their whole names
    pub roots: Vec<String>,
    pub options: CheckOptions,
    pub resolver: WithPlugins<'static>,
}

/// What became of a job.
pub enum Served {
    Checked(Box<LibraryChecked>),
    /// It has to be checked in a process of its own, for this reason. That says nothing of what it is.
    OnItsOwn(String),
}

/// The state of such a check ([`Road::Parked`]).
pub(in crate::session) struct Parked {
    pub(in crate::session) held: ToLoad,
    started_in: Option<std::path::PathBuf>,
    next: std::cell::RefCell<std::pin::Pin<Box<dyn Future<Output = Job>>>>,
    job: std::cell::OnceCell<(Vec<String>, CheckOptions, usize)>,
    refused: std::cell::OnceCell<String>,
}

impl Parked {
    /// The new roots and options, and how many modules were here before them.
    pub(in crate::session) fn job(&self) -> Option<(&[String], &CheckOptions, usize)> {
        self.job
            .get()
            .map(|(roots, options, loaded)| (&roots[..], options, *loaded))
    }

    /// No attempt is made again, since that would begin with what the host gave at first.
    pub(in crate::session) fn starts_over(
        &self,
        module: &str,
        why: &crate::artifact::Refused,
    ) -> SessionRefused {
        let why = match why {
            crate::artifact::Refused::NothingAdmitted(why) if module.is_empty() => why.clone(),
            why => format!("the check would start over, for module {module}: {why:?}"),
        };
        _ = self.refused.set(why.clone());
        SessionRefused::NotApart(why)
    }
}

/// Loads `held`, and then checks what `next` says. If anything speaks against keeping what is loaded, `next` is never asked.
/// `opts` and `resolve` have to be those of an empty program ([`self`]). Take the resolver by value so
/// dropping the check at the question drops the texts it cached too. A job that asks for
/// an already loaded module as a root, needs to hear its progress or must carry
/// its declarations into a new interface runs on its own. The lower steps and
/// the texts and import paths of loaded modules must still be the same. A
/// check listing all the texts it reads needs a fresh record of the headers.
/// Give each check a fresh resolver. Keep the working directory, lower files, links and archives
/// fixed from the start of loading until the check is done, including the time
/// it spends waiting for the job. An archive of checked files and records must
/// be the same object. Archives of parts alone may agree by their sums.
///
/// # Errors
/// As [`check_modules`].
pub async fn check_after_loading(
    held: ToLoad,
    mut resolve: WithPlugins<'static>,
    opts: CheckOptions,
    next: impl Future<Output = Job> + 'static,
) -> Result<Served, SessionRefused> {
    let parked = Parked {
        held,
        started_in: std::env::current_dir().ok(),
        next: std::cell::RefCell::new(Box::pin(next)),
        job: Default::default(),
        refused: Default::default(),
    };
    let checked = check_until_done(&[], &mut resolve, opts, Road::Parked(&parked)).await;
    if let Some(why) = parked.refused.get() {
        return Ok(Served::OnItsOwn(why.clone()));
    }
    let checked = checked?;
    Ok(match parked.job() {
        Some(_) => Served::Checked(Box::new(checked)),
        None => Served::OnItsOwn("the lower steps' modules could not be loaded".into()),
    })
}

/// The first option in which a job differs from what the lower steps' modules were loaded under, if it isn't one of a job's own.
fn differ(held: &CheckOptions, job: &CheckOptions) -> Option<&'static str> {
    let CheckOptions {
        // ---- a job's own: whoever asks one of these asks the options in hand
        passes: _,
        keeps_records: _,
        keeps_files: _,
        shows_goals: _,
        lists_tactics: _,
        progress: _,
        places: _,
        tells_what_came: _,
        folds: _,
        heads: _,
        read_by_others: _,
        no_advice: _,
        // (what it shows is the job's; that it writes an interface is settled as the check begins)
        carry,
        // The cache the job writes can move. The graph still has the old lookup
        // order and name filters. Only the interfaces have sums (see `takes`).
        cache,
        cache_below,
        // ---- and these have to be equal
        limits,
        natives,
        axioms,
        interfaces,
        // (always antt's own, but in its tests of the encoder, which hold nothing)
        item_encoder: _,
        by_statement,
        allow_holes,
        kernel,
        // ---- what only an editor or a host that keeps the session asks for: nobody may
        record_info,
        for_a_report,
        implicits_shown,
        parts_of_the_goal,
        whole_types,
        types_within,
        computed_types,
        normal_form_of,
        session_wanted,
    } = job;
    let interface = |it: &Option<Own>| it.as_ref().map(|own| (own.interface, own.hands_back));
    let taken = |it: &crate::interface::Taken| format!("{it:?}");
    let is_asked = *record_info
        || *for_a_report
        || *implicits_shown
        || !parts_of_the_goal.is_empty()
        || whole_types.is_some()
        || types_within.is_some()
        || *computed_types
        || normal_form_of.is_some()
        || *session_wanted;
    let all = [
        (
            "limits",
            format!("{limits:?}") != format!("{:?}", held.limits),
        ),
        (
            "native extensions",
            files::added_natives(*natives) != files::added_natives(held.natives),
        ),
        ("accepted axioms", *axioms != held.axioms),
        (
            "way to take interfaces",
            taken(interfaces) != taken(&held.interfaces),
        ),
        ("order of loading", *by_statement != held.by_statement),
        ("leave to have holes", *allow_holes != held.allow_holes),
        (
            "kernel",
            kernel.map(|it| it.name) != held.kernel.map(|it| it.name),
        ),
        ("output", interface(carry) != interface(&held.carry)),
        ("use of a cache", cache.is_some() != held.cache.is_some()),
        (
            "number of lower steps",
            cache_below.len() != held.cache_below.len(),
        ),
        (
            "lower steps",
            cache_below.iter().zip(&held.cache_below).any(|(a, b)| {
                a.dir.as_os_str() != b.dir.as_os_str()
                    || a.modules != b.modules
                    || a.under != b.under
                    || a.archive.is_some() != b.archive.is_some()
            }),
        ),
        ("wish to be told more", is_asked),
    ];
    all.into_iter().find(|it| it.1).map(|it| it.0)
}

/// A step's sum covers the parts and what they rest on. It says nothing
/// about the checked files or records that a provider might also return.
fn same_archives(
    held: &CheckOptions,
    job: &CheckOptions,
    sums: &[(std::path::PathBuf, String)],
) -> bool {
    held.cache_below
        .iter()
        .zip(&job.cache_below)
        .all(|(a, b)| match (&a.archive, &b.archive) {
            (Some(was), Some(now)) => {
                std::sync::Arc::ptr_eq(was, now)
                    || (a.modules.is_empty()
                        && a.under.is_empty()
                        && sums
                            .iter()
                            .any(|(dir, _)| dir.as_os_str() == a.dir.as_os_str()))
            }
            (None, None) => true,
            _ => false,
        })
}

#[test]
fn only_the_output_cache_can_move() {
    use crate::session::{Below, Cache};

    let below = |name: &str| Below {
        dir: name.into(),
        modules: ["Lib".into()].into(),
        under: vec!["Lib.".into()],
        archive: None,
    };
    let held = CheckOptions {
        session_wanted: false,
        cache: Some(Cache {
            dir: "loading".into(),
            threads: 0,
        }),
        cache_below: vec![below("one"), below("two")],
        ..CheckOptions::on(antt_terms::StackBudget::UNLIMITED)
    };
    let mut job = held.clone();
    job.cache = Some(Cache {
        dir: "output".into(),
        threads: 2,
    });
    assert_eq!(differ(&held, &job), None);
    let mut changed = job.clone();
    changed.cache_below.swap(0, 1);
    assert_eq!(differ(&held, &changed), Some("lower steps"));
    let mut changed = job.clone();
    changed.cache_below[0].modules.clear();
    assert_eq!(differ(&held, &changed), Some("lower steps"));
    let mut changed = job.clone();
    changed.cache_below[0].under.clear();
    assert_eq!(differ(&held, &changed), Some("lower steps"));
    job.cache = None;
    assert_eq!(differ(&held, &job), Some("use of a cache"));
}

#[test]
fn a_sum_identifies_an_archive_of_parts_alone() {
    use crate::session::{Archive, Below, FileBelow};
    #[derive(Debug)]
    struct Parts;
    impl Archive for Parts {
        fn open(&self, _: FileBelow<'_>) -> std::io::Result<(u64, Box<dyn std::io::Read + '_>)> {
            unreachable!()
        }
        fn parts(&self) -> Vec<String> {
            Vec::new()
        }
    }
    let options = |modules| CheckOptions {
        cache_below: vec![Below {
            dir: "below".into(),
            modules,
            under: Vec::new(),
            archive: Some(std::sync::Arc::new(Parts)),
        }],
        ..CheckOptions::on(antt_terms::StackBudget::UNLIMITED)
    };
    let held = options(Default::default());
    assert!(same_archives(&held, &held.clone(), &[]));
    let other = options(Default::default());
    assert!(!same_archives(&held, &other, &[]));
    let sums = [("below".into(), "sum".into())];
    assert!(same_archives(&held, &other, &sums));
    let with_files = || options(["Lib".into()].into());
    assert!(!same_archives(&with_files(), &with_files(), &sums));
}

#[test]
fn a_readable_module_can_be_out_of_reach_as_a_root() {
    use crate::session::{MemoryModules, ModuleText, Modules, check_modules};

    // As with a project that has the library Other but does not depend on it.
    struct Hidden(MemoryModules);
    impl Modules for Hidden {
        fn resolve(&mut self, from: Option<&str>, name: &str) -> Result<String, String> {
            if from.is_none() && name == "Other" {
                return Err("not a dependency".into());
            }
            self.0.resolve(from, name)
        }

        fn read(&mut self, name: &str) -> Result<ModuleText, String> {
            self.0.read(name)
        }
    }
    antt_terms::with_large_stack(|stack| {
        let resolver = || {
            let texts = [(
                "Other".to_string(),
                "pub A : Type 1\nA = Type 0\n".to_string(),
            )];
            let modules = Hidden(MemoryModules(texts.into_iter().collect()));
            WithPlugins::new(Box::new(modules), Default::default()).expect("no plug-ins")
        };
        let options = CheckOptions {
            session_wanted: false,
            ..CheckOptions::on(stack)
        };
        let roots = vec!["Other".into()];
        let fresh = check_modules(&roots, &mut resolver(), options.clone()).expect("checked");
        assert!(!fresh.accepted());
        let job = Job {
            roots,
            options: options.clone(),
            resolver: resolver(),
        };
        let answer = now(check_after_loading(
            ToLoad::default(),
            resolver(),
            options,
            std::future::ready(job),
        ))
        .expect("checked");
        match answer {
            Served::Checked(it) => assert!(!it.accepted()),
            Served::OnItsOwn(why) => assert!(why.contains("Other"), "{why}"),
        }
    });
}

#[test]
fn a_loaded_import_must_still_have_the_same_text_and_visibility() {
    use crate::session::{Below, Cache, MemoryModules, check_modules};

    antt_terms::with_large_stack(|stack| {
        struct Scratch(std::path::PathBuf);
        impl Drop for Scratch {
            fn drop(&mut self) {
                _ = std::fs::remove_dir_all(&self.0);
            }
        }
        let dir = std::env::temp_dir().join(format!(
            "antt-resume-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos(),
        ));
        std::fs::create_dir(&dir).expect("new temporary folder");
        let scratch = Scratch(dir);
        let dir = &scratch.0;
        let cache = |name: &str| Cache {
            dir: dir.join(name),
            threads: 0,
        };
        let options = |name: &str| CheckOptions {
            session_wanted: false,
            cache: Some(cache(name)),
            ..CheckOptions::on(stack)
        };
        let public = Some("pub mod Sub\n");
        let resolver = |lower: &str, header: Option<&str>| {
            let texts = [
                ("Lib.Sub".to_string(), lower.to_string()),
                (
                    "Main".to_string(),
                    "from Lib.Sub use T\npub mine : Type 1\nmine = T\n".to_string(),
                ),
            ];
            let mut modules = MemoryModules(texts.into_iter().collect());
            if let Some(src) = header {
                modules.0.insert("Lib".into(), src.to_string());
            }
            WithPlugins::new(Box::new(modules), Default::default()).expect("no plug-ins")
        };
        let lower = "pub T : Type 1\nT = Type 0\n";
        let checked = check_modules(
            &["Lib.Sub".into()],
            &mut resolver(lower, public),
            options("below"),
        )
        .expect("checked");
        assert!(checked.accepted());
        let over = |name: &str| CheckOptions {
            cache_below: vec![Below {
                dir: cache("below").dir,
                modules: ["Lib.Sub".into()].into(),
                under: vec![],
                archive: None,
            }],
            ..options(name)
        };
        let ask = |src: &str, header: Option<&str>, name: &str| {
            let job = Job {
                roots: vec!["Main".into()],
                options: over(name),
                resolver: resolver(src, header),
            };
            let hint = ToLoad {
                modules: vec!["Lib.Sub".into()],
                ..Default::default()
            };
            now(check_after_loading(
                hint,
                resolver(lower, public),
                over("loaded"),
                std::future::ready(job),
            ))
            .expect("checked")
        };
        match ask(lower, public, "same") {
            Served::Checked(it) => {
                assert!(it.accepted());
                let fresh = check_modules(
                    &["Main".into()],
                    &mut resolver(lower, public),
                    over("separate"),
                )
                .expect("checked");
                assert!(fresh.accepted());
                assert!(it.imports == fresh.imports);
            }
            Served::OnItsOwn(why) => panic!("{why}"),
        }
        let changed = "pub U : Type 1\nU = Type 0\n";
        // The job has its own checked file of this module, older than the
        // file below. A fresh check gets to see that file first.
        assert!(
            check_modules(
                &["Lib.Sub".into()],
                &mut resolver(changed, public),
                options("override")
            )
            .expect("checked")
            .accepted()
        );
        let own = cache("override").path_of("Lib.Sub");
        let earlier = std::fs::read(&own).expect("job's earlier file");
        match ask(lower, public, "override") {
            Served::OnItsOwn(why) => assert!(why.contains("cache"), "{why}"),
            Served::Checked(_) => panic!("missed the job's checked file"),
        }
        assert!(
            check_modules(
                &["Main".into()],
                &mut resolver(lower, public),
                over("override")
            )
            .expect("checked")
            .accepted()
        );
        assert_ne!(earlier, std::fs::read(own).expect("updated file"));
        assert!(
            !check_modules(
                &["Main".into()],
                &mut resolver(changed, public),
                over("cold")
            )
            .expect("checked")
            .accepted()
        );
        let answer = ask(changed, public, "changed");
        match answer {
            Served::OnItsOwn(why) => assert!(why.contains("Lib.Sub"), "{why}"),
            Served::Checked(it) => panic!("used the old text, accepted: {}", it.accepted()),
        }
        let private = Some("mod Sub\n");
        assert!(
            !check_modules(
                &["Main".into()],
                &mut resolver(lower, private),
                over("private")
            )
            .expect("checked")
            .accepted()
        );
        for (header, name) in [(private, "hidden"), (None, "given")] {
            match ask(lower, header, name) {
                Served::OnItsOwn(why) => assert!(why.contains("header"), "{why}"),
                Served::Checked(it) => panic!("used the old header, accepted: {}", it.accepted()),
            }
        }
        // Put two different checked files of Lib.Sub below an empty preload.
        // When a library goes missing, a step's files go before plain files.
        // The new lookup order must take effect even for an unrelated library.
        use crate::plugin::Plugins;
        let plain = cache("plain");
        std::fs::create_dir(&plain.dir).unwrap();
        std::fs::write(plain.path_of("Lib.Sub"), &earlier).unwrap();
        let step = cache("below");
        assert_ne!(earlier, std::fs::read(step.path_of("Lib.Sub")).unwrap());
        std::fs::create_dir(step.dir.join(crate::session::below::CARRIED)).unwrap();
        let both = |name| {
            let mut opts = over(name);
            let mut first = opts.cache_below[0].clone();
            first.dir = plain.dir.clone();
            opts.cache_below.insert(0, first);
            opts
        };
        let with = |plugins| {
            WithPlugins::new(Box::new(resolver(lower, public)), plugins).expect("in memory")
        };
        let absent = Plugins::none_over(Vec::new(), ["Other".to_string()].into());
        for (loaded, later) in [
            (Plugins::default(), absent.clone()),
            (absent, Plugins::default()),
        ] {
            let job = Job {
                roots: vec!["Main".into()],
                options: both("own"),
                resolver: with(later),
            };
            let answer = now(check_after_loading(
                ToLoad::default(),
                with(loaded),
                both("empty"),
                std::future::ready(job),
            ))
            .expect("checked");
            match answer {
                Served::Checked(_) => panic!("changed the libraries given by parts"),
                Served::OnItsOwn(why) => assert!(why.contains("parts"), "{why}"),
            }
        }
    });
}

impl<'a> Checking<'a, '_> {
    /// All that the host named comes in. Then it is asked, and the check goes on with what it says.
    pub(super) async fn parks(&mut self, graph: &mut DepGraph, parked: &'a Parked) -> Goes<()> {
        self.holds(graph, &parked.held)?;
        if let Some(what) = self.what_is_left(graph).or_else(|| graph.what_is_left()) {
            return Err(self.is_not_served(format!(
                "something of a program was there before a job: {what}"
            )));
        }
        // This is the one place where the host may take the check back before it ends.
        // Leave no borrow of the slot active while the host has it.
        let job = std::future::poll_fn(|cx| parked.next.borrow_mut().as_mut().poll(cx)).await;
        if !std::env::current_dir().is_ok_and(|now| Some(&now) == parked.started_in.as_ref()) {
            return Err(self.is_not_served("the job moved between directories".into()));
        }
        self.takes(graph, parked, job)
    }

    fn is_not_served(&mut self, why: String) -> Stop {
        self.start_over = Some((
            String::new(),
            crate::artifact::Refused::NothingAdmitted(why),
        ));
        Stop::TheLoop
    }

    fn holds(&mut self, graph: &mut DepGraph, held: &ToLoad) -> Goes<()> {
        let Some(&last) = graph.order.last() else {
            return Ok(());
        };
        // (nothing imports these modules here, so nobody else hands them to the loader)
        self.open_what_it_reaches(graph, last, Opens::OF_ALL)?;
        let place = |it: &String| graph.index.get(it).copied();
        let opened = Vec::from_iter(held.opened.iter().filter_map(place));
        self.enter_by_need(graph, last, Vec::new(), opened.into_iter())?;
        let items = {
            let by_need = self.table.by_need();
            let known = held
                .items
                .iter()
                .filter(|(module, _)| graph.index.contains_key(module));
            Vec::from_iter(known.filter_map(|(module, name)| by_need.item(module, name)))
        };
        self.enter_by_need(graph, last, items, std::iter::empty())?;
        if let Some(loader) = &mut self.loader {
            #[expect(
                clippy::disallowed_methods,
                reason = "this only preloads bodies of the lower steps before the host gives us a job. No module is being elaborated or recorded yet"
            )]
            let named = held.bodies.iter().filter_map(|it| self.globals.lookup(it));
            let bodies = Vec::from_iter(named.filter(|d| loader.withholds(*d)));
            let index = self.row_index.get_mut();
            let rows = Some((&mut *self.scope_globals, index, &mut self.opened_late));
            let its = (&[][..], &bodies[..]);
            let came = loader.open_under(&mut self.globals, &mut self.table, its, rows);
            self.take_what_was_opened_late(graph);
            if let Err((module, why)) = came {
                return Err(self.refused_by_need(graph, module, why));
            }
        }
        Ok(())
    }

    /// Of what is empty as long as nothing but whole files of lower steps has come: the first that isn't.
    fn what_is_left(&self, graph: &DepGraph) -> Option<&'static str> {
        let Checking {
            // ---- the lower steps': the session, and how far the loop has come
            scope_globals: _,
            globals: _,
            table: _,
            prim: _,
            builtins: _,
            prim_exports: _,
            row_index: _,
            homes: _,
            rests_on_holes: _,
            turn_before: _,
            turn_began: _,
            looked_at_for_holes: _,
            loaded_texts: _,
            done: _,
            artifact_hash: _,
            unopened: _,
            export_hash: _,
            taken: _,
            in_turn: _,
            to_come: _,
            dropped: _,
            runs_before: _,
            by_need_over_parts: _,
            meant: _,
            all_enters: _,
            opens_late: _,
            only_holds: _,
            importers_to_come: _,
            left_with_items: _,
            reports_of_unopened: _,
            views: _,
            opened_late: _,
            unfolded_above: _,
            cache_debug: _,
            edges_moved: _,
            hands: _,
            had_in_hand: _,
            keeps_the_loader_till: _,
            held_to: _,
            some_are_held_late: _,
            all_is_opened: _,
            out_of_order: _,
            there_before: _,
            next: _,
            in_hand: _,
            amiss: _,
            amiss_upto: _,
            readings: _,
            lists_owed: _,
            told: _,
            told_begun: _,
            spent: _,
            texts: _,
            fault: _,
            // ---- the job's, for `takes`
            pool: _,
            resolve: _,
            opts: _,
            all_opts: _,
            for_walks: _,
            artifacts: _,
            road: _,
            threads: _,
            walks: _,
            recording: _,
            home: _,
            ranks: _,
            room_for_files: _,
            opened_at_once: _,
            the_entrys: _,
            // ---- empty
            for_all,
            entry,
            modules,
            reach_a_hole,
            may_rest_on_a_hole,
            unwritten,
            put_at_its_place,
            left_as_it_lay,
            looked_at_when_written,
            left_for_other_limits,
            packs_unwritten,
            pack_saver,
            packs_saved,
            signatures,
            stale,
            no_file,
            again,
            start_over,
            came_upon,
            loader,
            rack,
            tasks,
            to_resume,
            wait_for_files,
            begins,
            put_untold,
            is_made,
            unwound,
            left_meanwhile,
            unforeseen,
            put_off,
            out_of_sight,
            entry_paths,
            entry_limit,
            entry_unused,
        } = self;
        let is_whole = |m: &ModuleReport| {
            m.stopped.is_none()
                && !m.file_written
                && !m.origin.wrote_its_file()
                && m.caught.is_empty()
        };
        let all = [
            ("a text apart", for_all.is_none()),
            (
                "an entry",
                entry.is_none()
                    && entry_paths.is_none()
                    && entry_limit.is_none()
                    && entry_unused.is_empty(),
            ),
            (
                "a module that is no lower step's whole file",
                modules.iter().all(is_whole),
            ),
            (
                "a hole",
                reach_a_hole.is_empty() && may_rest_on_a_hole.is_empty(),
            ),
            (
                "a file that was written",
                unwritten.is_empty()
                    && put_at_its_place.is_empty()
                    && left_as_it_lay.is_empty()
                    && looked_at_when_written.is_empty()
                    && put_untold.is_empty(),
            ),
            (
                "a record of declarations",
                packs_unwritten.is_none()
                    && pack_saver.not_read_back.is_empty()
                    && packs_saved.lock().is_ok_and(|it| it.is_empty()),
            ),
            (
                "a module for other limits",
                left_for_other_limits.is_empty(),
            ),
            ("a signature", signatures.is_empty()),
            (
                "a module to elaborate",
                ![stale, no_file, again, is_made]
                    .into_iter()
                    .flatten()
                    .any(|it| *it)
                    && *unforeseen == 0,
            ),
            (
                "a reason to start over",
                start_over.is_none() && came_upon.is_none(),
            ),
            (
                "a load that was refused",
                loader
                    .as_ref()
                    .is_some_and(crate::by_need::Loader::is_at_rest),
            ),
            (
                "a task",
                rack.is_none()
                    && tasks.is_empty()
                    && to_resume.is_empty()
                    && wait_for_files.is_empty()
                    && begins.is_none()
                    && unwound.is_empty()
                    && left_meanwhile.is_empty()
                    && put_off.is_empty()
                    && out_of_sight.is_empty(),
            ),
            (
                "a lower step's file that could not be read",
                crate::session::checks::all_was_read(&self.table, &graph.below).is_ok(),
            ),
        ];
        all.into_iter().find(|it| !it.1).map(|it| it.0)
    }

    /// What has come of the modules that this check doesn't have to make, which are the lower steps'.
    #[expect(
        clippy::disallowed_methods,
        reason = "read when the loop is over, for a hint to a later check: no answer goes by it"
    )]
    pub(super) fn what_came(&self, graph: &DepGraph) -> ToLoad {
        let plugins = self.resolve.plugins();
        let mut lower = vec![false; graph.mods.len()];
        // Dependencies come first. Asking for a module also asks for its imports, even if
        // a change to an import was small enough for the module's own file to stay good.
        for &k in &graph.order {
            let module = &graph.mods[k];
            let name = &*module.text.name;
            // A lower step can have checked only part of a folder. The rest, including
            // files written to this job's own cache, still belong to the next job.
            // A part in an interface has no file of its own. Like a lower file it has
            // a content hash once accepted. A stopped check can also ask what came.
            lower[k] = (module.is_part() || module.lies_below())
                && self.artifact_hash[k].is_some()
                && !module.was_parsed
                && module.written_at.get().is_none()
                && (plugins.of_module(name).is_none() || plugins.lack(name))
                && module.edges.iter().all(|(_, _, to)| to.is_ok())
                && graph.imports(k).all(|i| lower[i]);
        }
        let is_lower = |k: &usize| lower[*k];
        let name = |k: usize| graph.mods[k].text.name.clone();
        let by_need = self.table.by_need();
        let (opened, items) = by_need.all_that_came();
        let items = items.into_iter().filter(|it| is_lower(&it.0));
        let globals = &*self.globals;
        let given = globals.item_refs().filter(|it| {
            let ItemRef::Def(d) = it else { return false };
            let is_given = self.loader.as_ref().is_some_and(|it| !it.withholds(*d));
            is_given
                && self
                    .table
                    .whose(*it)
                    .flatten()
                    .is_some_and(|k| is_lower(&k))
        });
        ToLoad {
            modules: (graph.order.iter().filter(|k| is_lower(k)))
                .map(|k| name(*k))
                .collect(),
            opened: opened.into_iter().filter(is_lower).map(name).collect(),
            items: items.map(|it| (name(it.0), by_need.name(it))).collect(),
            bodies: given
                .map(|it| crate::artifact::item_name(globals, it).to_string())
                .collect(),
        }
    }

    /// From here on the check is the job's.
    fn takes(&mut self, graph: &mut DepGraph, parked: &'a Parked, mut job: Job) -> Goes<()> {
        let held = self.opts;
        let as_written = |it: &Resolve<'_>| !matches!(it.project(), Some((_, None)));
        let before = as_written(self.resolve);
        if let Some(kept) = job.resolver.kept() {
            kept.keeps_texts(true);
        }
        // An import already in the index will not ask the new resolver a second time.
        // Do this while the old mount table is still at hand.
        for module in &graph.mods {
            if !module.still_available(self.resolve, &mut job.resolver) {
                return Err(self.is_not_served(format!(
                    "the job has another source for {}",
                    module.text.name
                )));
            }
        }
        if !graph
            .tree
            .still_has_headers(&mut job.resolver, |name| graph.index.contains_key(name))
        {
            return Err(self.is_not_served("the job has different module headers".into()));
        }
        graph.tree.forget_paths();
        self.resolve.is_replaced_by(job.resolver);
        if as_written(self.resolve) != before {
            return Err(self.is_not_served("the job names its roots in another way".into()));
        }
        let (options, met) = match prelude::asked((&job.options, None), self.resolve) {
            Ok(it) => it,
            Err(PreludeError::Refused(why)) => return Err(self.is_not_served(why.to_string())),
            Err(PreludeError::Bug(e) | PreludeError::Project(e)) => {
                return Err(self.is_not_served(e.message.to_string()));
            }
        };
        let sums = |it: Option<&crate::interface::Met>| {
            it.map(|it| {
                (
                    it.files.clone(),
                    it.linked,
                    it.lists_texts,
                    it.by_texts.clone(),
                )
            })
        };
        let other = differ(held, &options).or_else(|| {
            let files = met.as_ref().map_or(&[][..], |it| it.files.as_slice());
            (sums(met.as_ref()) != sums(self.table.interfaces())
                || !same_archives(held, &options, files))
            .then_some("lower steps")
        });
        if let Some(what) = other {
            return Err(
                self.is_not_served(format!("the job has another {what} than what is loaded"))
            );
        }
        // lies_over orders lower caches according to the modules given by
        // parts. Replacing that list now cannot undo an earlier lookup.
        if graph.not_at_hand.iter().ne(self.resolve.plugins().absent()) {
            return Err(self.is_not_served("the job has other libraries given by parts".into()));
        }
        // A lower module's turn has already ended. Its report as an import cannot
        // answer for its axioms as a root, nor can that turn be told to a new listener.
        // take_in_late visits whole names directly. A failed lookup must never
        // turn the spelling of a root into permission to read that module.
        let mut whole = Vec::with_capacity(job.roots.len());
        for root in &job.roots {
            if before {
                let Ok(name) = self.resolve.resolve_or_why(None, root) else {
                    return Err(self.is_not_served(format!("the job cannot resolve root {root}")));
                };
                whole.push(name);
            } else {
                whole.push(root.clone());
            }
        }
        if whole.iter().any(|name| graph.index.contains_key(name)) {
            return Err(self.is_not_served("the job asks for a loaded module as a root".into()));
        }
        // read_first gives a local checked file (even a marker) priority over
        // the directories below. Moving between caches must preserve that lookup.
        if let (Some(old), Some(new)) = (&held.cache, &options.cache)
            && old.dir.as_os_str() != new.dir.as_os_str()
            && graph.mods.iter().any(|module| {
                !module.is_part()
                    && [old, new].iter().any(|cache| {
                        cache
                            .path_of(&module.text.name)
                            .try_exists()
                            .unwrap_or(true)
                    })
            })
        {
            return Err(self.is_not_served("a local cache may hide a loaded import".into()));
        }
        if !graph.mods.is_empty() && (options.progress.is_some() || held.progress.is_some()) {
            return Err(self.is_not_served("the job needs its own progress reports".into()));
        }
        if !graph.mods.is_empty() && met.as_ref().is_some_and(|it| it.lists_texts) {
            return Err(self.is_not_served("the job needs its own list of texts".into()));
        }
        _ = parked.job.set((job.roots, options, graph.mods.len()));
        let (_, opts, loaded) = parked.job().expect("just set");

        // ---- each of these is as at the beginning of a check (`elaborate_graph`, `DepGraph::lies_over`)
        self.opts = opts;
        self.all_opts = [opts; 2];
        self.for_walks = std::sync::Arc::new(opts.clone());
        self.artifacts = opts.cache.as_ref();
        self.road = Road::Alone;
        self.recording = import_recorder_for(opts).is_enabled();
        self.home = own_library(self.resolve).map(str::to_string);
        prelude::tell_the_table(&mut self.table, opts);
        graph.asks_anew_what_is_passed_on(self.resolve, opts);
        graph.tree.lines_above_the_mounted(self.resolve);
        if !self.ranks.go_on_over(graph, self.resolve) {
            return Err(
                self.is_not_served("a loaded module has another rank in the job's project".into())
            );
        }
        self.threads = self.road.places(opts);
        self.walks = self.threads.is_some();
        let workers = walks::Employed::at(self.threads.clone(), opts.limits.stack);
        let pool = walks::Pool::new(workers, self.resolve.plugins());
        if self.walks {
            graph.for_turns = Some(fetched::ForTurns::begin(graph, pool.workers()));
            if let Some(loader) = &mut self.loader {
                loader.ahead = Some(fetched::for_loads(pool.workers()));
                loader.has_hands = true;
            }
        }
        drop(self.pool.exchange(pool));

        // ---- and its modules come as those of roots that waited do
        let late = [whole.clone(), Vec::new(), Vec::new()];
        graph.take_in_late(&late, self.resolve, self.artifacts);
        if let Some(own) = &opts.carry {
            let places = whole.iter().filter_map(|it| graph.index.get(it).copied());
            graph.take_what_is_shown((own, places.collect()), self.resolve, self.artifacts);
            // ends_the_last_turn prepares the rows that go in each part. A module
            // that already had its turn as a lower step did not do this for the job.
            let shown = graph.shown_above.as_ref().ok();
            if (0..loaded).any(|k| {
                own.holds(&graph.mods[k].text.name) || shown.is_some_and(|it| it.contains_key(&k))
            }) {
                return Err(
                    self.is_not_served("the job would carry an already loaded module".into())
                );
            }
        }
        graph.asked_for = whole.into_iter().collect();
        graph.is_laid_out();
        (self.room_for_files, self.opened_at_once) = room_for(graph, self.opens_late);
        self.make_room_for_late_modules(graph, None)?;
        if self.walks {
            self.lay_out_what_is_to_come(graph);
        }
        Err(Stop::TheTurn)
    }
}

impl DepModule {
    fn still_available(&self, before: &mut Resolve<'_>, after: &mut Resolve<'_>) -> bool {
        let old = &self.text;
        let name = &old.name;
        // As in take_in_lower. A file resolver learns which library owns a
        // module when it names it. Reading the file alone does not tell it.
        if !after.named_whole(name).is_ok_and(|whole| whole == *name) {
            return false;
        }
        // A part has no text. Its interface is compared by sum in takes.
        // A new text would take precedence over the part in a fresh check.
        if self.is_part() {
            return after.plugins().lack(name)
                && after.read(name).is_err()
                && !after.wants_its_text(name)
                && before.children_given(name) == after.children_given(name);
        }
        let Ok(new) = after.read(name) else {
            return false;
        };
        // Only plain files and parts are candidates for loading ahead.
        if old.plugin.is_some()
            || new.plugin.is_some()
            || old.name != new.name
            || old.path != new.path
            || old.library != new.library
            || old.src != new.src
        {
            return false;
        }
        let roots = before.may_begin_with(name);
        roots == after.may_begin_with(name)
            && same_mounts(
                name,
                &before.mounts(name),
                &after.mounts(name),
                roots.as_deref(),
            )
            && before.children_given(name) == after.children_given(name)
    }
}

/// The table of child mounts is shared by the whole project, including the
/// library that is only being handed to the checker now. Follow the mounts
/// from the roots that the loaded module can name, even through other mounts.
fn same_mounts(
    name: &str,
    was: &antt_text::show::Mounts,
    now: &antt_text::show::Mounts,
    roots: Option<&[String]>,
) -> bool {
    use antt_text::show::first_name;

    // ProjectModules returns the empty default until there is a mount
    // anywhere in the project. The folder is still the same library.
    let owner = first_name(name);
    let from = if was.of.is_empty() { owner } else { &was.of };
    let to = if now.of.is_empty() { owner } else { &now.of };
    if from != to || was.top != now.top {
        return false;
    }
    if was.children == now.children {
        return true;
    }
    let Some(roots) = roots else { return false };
    let mut seen = std::collections::BTreeSet::from_iter(roots.iter().map(String::as_str));
    seen.insert(from);
    seen.extend(was.top.iter().map(|(_, lib)| lib.as_str()));
    loop {
        let old = seen.len();
        for (child, lib) in was.children.iter() {
            if seen.contains(first_name(child)) {
                seen.insert(lib);
            }
        }
        if old == seen.len() {
            break;
        }
    }
    let reachable = |pair: &&(String, String)| seen.contains(first_name(&pair.0));
    was.children
        .iter()
        .filter(reachable)
        .eq(now.children.iter().filter(reachable))
}

#[test]
fn only_a_mount_the_import_can_reach_matters() {
    use antt_text::show::Mounts;
    let mounts = |last: &str, to: &str| Mounts {
        of: "Lib".into(),
        children: [("Dep.Sub".into(), "Child".into()), (last.into(), to.into())].into(),
        ..Default::default()
    };
    let was = mounts("Own.Child", "Old");
    let alone = &["Lib".into()];
    assert!(same_mounts("Lib", &Mounts::default(), &was, Some(alone)));
    assert!(!same_mounts("Other", &Mounts::default(), &was, Some(alone)));
    let roots = &["Lib".into(), "Dep".into()];
    assert!(!same_mounts("Lib", &Mounts::default(), &was, Some(roots)));
    assert!(same_mounts(
        "Lib",
        &was,
        &mounts("Own.Child", "New"),
        Some(roots)
    ));
    assert!(!same_mounts("Lib", &was, &mounts("Own.Child", "New"), None));
    assert!(!same_mounts(
        "Lib",
        &was,
        &mounts("Child.Sub", "New"),
        Some(roots)
    ));
    assert!(!same_mounts(
        "Lib",
        &mounts("Child.Sub", "Old"),
        &was,
        Some(roots)
    ));
}

impl DepGraph {
    /// As [`Checking::what_is_left`].
    fn what_is_left(&self) -> Option<&'static str> {
        let DepGraph {
            // ---- the lower steps'
            allow_holes: _,
            kernel: _,
            added_natives: _,
            budget: _,
            mods,
            heads: _,
            heads_of: _,
            index: _,
            stated: _,
            outside: _,
            nodes: _,
            looks_up_late: _,
            sets_wait: _,
            settled_anew: _,
            back_to_entry: _,
            order: _,
            place: _,
            in_order: _,
            with_markers: _,
            done: _,
            artifact_hash: _,
            ranks: _,
            over_parts: _,
            leave_unopened: _,
            session_wanted: _,
            lists_were_held: _,
            over_a_part: _,
            has_second_places: _,
            goes_by_the_record: _,
            plain_below: _,
            unopened: _,
            met_for_opening: _,
            views: _,
            sets_to_come: _,
            reach_pieces: _,
            shown: _,
            lists_gone: _,
            links: _,
            by_number: _,
            export_hash: _,
            rests_on_holes: _,
            told: _,
            loader: _,
            admitted_upto: _,
            laid_out_from: _,
            order_made_anew: _,
            some_waited: _,
            kept_whole: _,
            below: _,
            // ---- the job's, for `Checking::takes`
            tree: _,
            passes: _,
            not_at_hand: _,
            asked_for,
            shown_above,
            shown_through,
            for_visits,
            workers,
            for_turns,
            // ---- empty
            entry_begins,
            entry_begins_by_lines: _,
            entry_edges,
            entry_written: _,
            lost_beneath,
            dropped,
            mentions,
            entry,
            lost_files,
            named,
            passed_over,
            front,
            rests_as_said,
            refused_late,
            heads_written,
            heads_for_an_interface,
            sums,
            stopped_by_its_text,
            left_for_other_limits,
            reach_a_hole,
            may_rest_on_a_hole,
            again,
            parked,
            asker,
        } = self;
        let is_lower = |m: &DepModule| {
            !m.was_parsed
                && m.written_at.get().is_none()
                && m.edges.iter().all(|(_, _, to)| to.is_ok())
        };
        let shows_none =
            |it: &std::collections::BTreeMap<String, Vec<String>>| it.values().all(Vec::is_empty);
        let all = [
            (
                "a module that was elaborated, or an import that failed",
                mods.iter().all(is_lower),
            ),
            ("a root", asked_for.is_empty()),
            (
                "something to show",
                shown_above.as_ref().is_ok_and(|it| it.is_empty()) && shows_none(shown_through),
            ),
            (
                "a thread",
                for_visits.is_none() && workers.is_none() && for_turns.is_none(),
            ),
            (
                "an entry of the graph",
                entry.is_none() && entry_begins.is_empty() && entry_edges.is_empty(),
            ),
            (
                "a module that is lost",
                lost_beneath.is_empty() && lost_files.is_empty() && dropped.is_empty(),
            ),
            (
                "a mention",
                mentions.is_empty() && parked.is_empty() && asker.is_none() && again.is_none(),
            ),
            ("a named text", named.is_none()),
            (
                "a file that was passed over",
                passed_over.is_empty() && refused_late.is_empty(),
            ),
            (
                "a record of what stood",
                front.is_none() && rests_as_said.is_empty() && sums.borrow().is_empty(),
            ),
            (
                "a file that the graph wrote",
                heads_written.borrow().is_empty() && heads_for_an_interface.borrow().is_empty(),
            ),
            ("a text that was refused", stopped_by_its_text.is_empty()),
            (
                "a hole in the graph",
                left_for_other_limits.is_empty()
                    && reach_a_hole.is_empty()
                    && may_rest_on_a_hole.is_empty(),
            ),
        ];
        all.into_iter().find(|it| !it.1).map(|it| it.0)
    }
}
