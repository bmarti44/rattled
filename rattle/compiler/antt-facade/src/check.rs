// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: a check can describe some of its definitions, and a name that
// `specs/` binds is a plain word. A cache can be emptied unless it is a link, and a library held back.
// One theorem step may ask for suggestions on arithmetic.

//! Runs antt on a project.

mod filed;
pub(crate) mod hashed;
mod in_place;
mod renames;

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::collections::HashSet;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::Once;

use antt_elab::artifact::Stated;
use antt_elab::artifact::sha256;
use antt_elab::carried::listed;
use antt_elab::elab::Table;
use antt_elab::interface::Taken;
use antt_elab::interface::record;
use antt_elab::items::KernelItems;
use antt_elab::panic_hook::quiet_resource_limit_unwinds;
use antt_elab::passes;
use antt_elab::plugin::Plugin;
use antt_elab::plugin::Plugins;
use antt_elab::plugin::WithPlugins;
use antt_elab::project as antt;
use antt_elab::session::Below;
use antt_elab::session::Cache;
use antt_elab::session::CheckOptions;
use antt_elab::session::HeldTexts;
use antt_elab::session::LibraryChecked;
use antt_elab::session::Own;
use antt_elab::session::ProjectModules;
use antt_elab::session::RestedOn;
use antt_elab::session::Threads;
use antt_elab::session::Verdict;
use antt_elab::session::axioms_rested_on;
use antt_elab::session::check_modules;
use antt_terms::StackBudget;
use antt_terms::native::NativeRegistry;
use antt_terms::native::NativeSet;

use crate::axioms::as_held;
use crate::check::filed::Filed;
use crate::check::renames::renamed_constructors;
use crate::compute::bytes_of;
use crate::handles::Handles;
use crate::interface::Interface;
use crate::interface::Part;
use crate::interface::Parts;
use crate::interface::encode_interface;
use crate::library::Library;
use crate::library::Source;
use crate::pieces::Pieces;
use crate::pieces::is_piece;
use crate::pieces::layers::LAYERS;
use crate::pieces::layers::is_set_apart;
use crate::pieces::stand_ins::add_stand_ins;
use crate::pieces::stand_ins::stands_in_for;
use crate::pieces::without_pieces;
use crate::project::DAMAGED;
use crate::project::JOINER;
use crate::project::Project;
use crate::records::IN_CACHE;
use crate::report::Accepted;
use crate::report::Error;
use crate::report::Origin;
use crate::report::Paths;
use crate::report::Report;
use crate::report::errors_in;

/// The root of antt's own modules. It checks them again unless a cache may hold this one.
pub(crate) const BUILT_IN: &str = "Prim";

/// What a check leaves for later ones.
enum Leaves {
    /// Of its exports. Its record is named after this library.
    Interface(String),
    /// Of whole folders.
    Cache,
    Nothing,
}

impl Leaves {
    fn of(project: &Project) -> Leaves {
        let own = project.libraries.iter().rev().filter(|it| it.at_hand());
        let mut names = own.map(|it| &it.name).chain(&project.exports);

        match names.find(|name| project.exports.contains(*name)) {
            Some(name) => Leaves::Interface(name.replace(JOINER, ".")),
            None if project.whole.is_empty() => Leaves::Nothing,
            None => Leaves::Cache,
        }
    }
}

/// Checks the project's files and modules, and whatever they import from its folders.
///
/// A check that exports a library, or checks a folder whole, assumes that its interfaces are from one
/// build. Any other makes sure of that, so only its result stands alone.
pub fn check(project: Project, cache: &str, threads: usize) -> Report {
    let cache = PathBuf::from(cache);
    report_of(move |stack| run(project, cache, threads, stack))
}

pub(crate) fn report_of(
    work: impl FnOnce(StackBudget) -> Result<Accepted, Vec<Error>> + Send + 'static,
) -> Report {
    // antt unwinds when it reaches a limit, which the usual hook would report as a panic.
    static HOOK: Once = Once::new();
    HOOK.call_once(|| {
        std::panic::set_hook(quiet_resource_limit_unwinds(std::panic::take_hook(), false));

        // antt touches its large tables sparsely, and with huge pages each touch would take 2 MiB.
        antt_process_sys::no_huge_pages();
    });

    crate::stacks::end_parsers();
    crate::stacks::watched(move |stack| Report(work(stack)))
}

/// Has antt's kernel hold some of the folders' modules, which it finds as a check would.
pub(crate) fn load(
    mut project: Project,
    modules: &[String],
    cache: PathBuf,
    threads: usize,
    stack: StackBudget,
) -> Result<LibraryChecked, String> {
    let (below, filed) = (std::iter::empty(), Filed::needed_by(&project, &cache));
    let options = CheckOptions {
        session_wanted: true,
        ..options(&project, below, &Leaves::Nothing, cache, threads, stack)
    };
    let (libraries, mut resolver) = resolver(&mut project)?;
    let loaded = check_modules(modules, &mut resolver, options);
    drop((resolver, libraries));
    project.hashed.intact()?;
    let mut loaded = loaded.map_err(|refused| refused.to_string())?;

    for report in &mut loaded.modules {
        // Nothing is proved here, so they may have any axioms.
        report.not_accepted.clear();
        if let Some(error) = errors_in(report, None, &Paths::of(std::iter::empty()), &Handles::default()).first() {
            return Err(error.message().to_string());
        }
    }
    filed?.were_taken(&loaded.modules)?;
    Ok(loaded)
}

fn run(
    mut project: Project,
    cache: PathBuf,
    threads: usize,
    stack: StackBudget,
) -> Result<Accepted, Vec<Error>> {
    let fail = |message: String| vec![Error::without_location(message)];

    if let Some(problem) = project.problems.first() {
        return Err(fail(problem.clone()));
    }
    if let Some(name) = project.held_back.keys().find(|it| !project.has_library(it)) {
        return Err(fail(format!("no library `{name}` to hold back")));
    }
    if cache.join(FAULT).exists() {
        let cache = cache.display();
        return Err(fail(format!("antt had a fault of its own in an earlier check; remove {cache}")));
    }
    if project.suggestions.is_some()
        && (!project.caches.is_empty()
            || !std::fs::symlink_metadata(&cache).is_ok_and(|file| file.is_dir())
            || !std::fs::read_dir(&cache).is_ok_and(|mut entries| entries.next().is_none()))
    {
        return Err(fail("arithmetic proofs need an empty folder and no earlier caches".to_string()));
    }
    let cache = if project.suggestions.is_some() && !project.whole.is_empty() {
        // A folder's axiom must be the one the logic step checked. Run that step now,
        // on this check's texts, without any interfaces, suggestions or earlier cache.
        // AnTT keeps the two folders disjoint, one to read and one to write.
        let fresh = || new_folder_in(&cache)
            .map_err(|error| fail(format!("can't use {}: {error}", cache.display())));
        let (folder, own) = (fresh()?, fresh()?);
        let logic = project.take_logic();
        run(logic, folder.clone(), threads, stack)?;
        project.add_cache(folder.to_str().ok_or_else(|| fail("the cache path is not text".to_string()))?);
        own
    } else {
        cache
    };
    if let Some(name) = project.find_shadowing_folder() {
        return Err(fail(format!("a library can't be named `{name}`")));
    }
    project.share_roots();
    if let Some((file, name)) = project.find_shadowing_file() {
        let message = format!("`{name}` begins a library's path, so a module can't have that name");
        return Err(vec![Error::in_file(file, 0..0, &message)]);
    }
    let mut refused = in_place::modules_in_place(&project.libraries);
    refused.extend(renamed_constructors(&project.libraries, stack));
    if !refused.is_empty() {
        return Err(refused);
    }

    let filed = Filed::needed_by(&project, &cache);
    project.stand_in_tables = add_stand_ins(&mut project.libraries, &project.homes);

    // antt wouldn't miss a lost definition that nothing cites, such as a description's check.
    let undivided = definition_count(&project.libraries);
    let floors = project.divide_by_floor(threads);
    project.divide_large_modules(threads);
    let interfaces = std::mem::take(&mut project.interfaces);
    let looking_for_damage = std::mem::take(&mut project.looking_for_damage);

    let leaves_nothing = matches!(Leaves::of(&project), Leaves::Nothing);
    project.has_few_mounts = leaves_nothing && project.libraries.iter().all(Library::has_no_text);
    let (attempts, folder) = (std::cell::Cell::new(0), std::cell::RefCell::new(cache.clone()));
    let begin = |project: &mut Project| {
        attempts.set(attempts.get() + 1);
        if definition_count(&project.libraries) != undivided {
            return Err(fail("a definition was lost in dividing its module".to_string()));
        }
        let below = interfaces.iter().map(|(it, _)| it.clone());
        let options = options(project, below, &Leaves::of(project), folder.borrow().clone(), threads, stack);
        let attempt = Attempt::new(project, options).map_err(fail)?;
        if attempt.has_fault() {
            let cannot = |error| fail(format!("can't use {}: {error}", cache.display()));
            std::fs::write(cache.join(FAULT), []).map_err(cannot)?;
        }
        Ok(attempt)
    };
    let attempt = begin(&mut project).and_then(|first| {
        if first.has_fault() || !first.errors_show_layers(&project.handles) {
            return Ok(first);
        }
        project.libraries = first.into_libraries().map_err(fail)?;
        project.rejoin_layers(threads);
        begin(&mut project)
    });

    let hashed = project.hashed.clone();
    let has_looked = looking_for_damage.into_iter().all(|it| it.join().is_ok());
    let intact = || match !has_looked || interfaces.iter().any(|(it, _)| it.was_found_damaged()) {
        true => Err(fail(DAMAGED.to_string())),
        false => hashed.intact().map_err(fail),
    };
    intact()?;
    let mut attempt = attempt?;

    if project.has_few_mounts && attempt.has_failed() && !attempt.has_fault() {
        project.libraries = attempt.into_libraries().map_err(fail)?;
        project.has_few_mounts = false;
        let again = begin(&mut project);
        intact()?;
        attempt = again?;
    }

    // An author can force another attempt, in which a definition comes out differently. So one that could take
    // an earlier attempt's files may give errors, but what it accepts is checked once more, in a new folder.
    if attempts.get() > 1 && !attempt.has_failed() && !attempt.has_fault() {
        project.libraries = attempt.into_libraries().map_err(fail)?;
        let cannot = |error| fail(format!("can't use {}: {error}", cache.display()));
        folder.replace(new_folder_in(&cache).map_err(cannot)?);
        let again = begin(&mut project);
        intact()?;
        attempt = again?;
    }

    let (leaves, homes) = (attempt.leaves, project.exported_homes());
    let (modules, names, mut held) = (attempt.modules, attempt.names, attempt.checked);

    if let Some((library, proofs)) = &project.suggestions
        && proofs.counts()[0] > 0
    {
        // No reader of an interface is to see a suggested answer.
        project.held_back.insert(library.clone(), BTreeSet::new());
    }
    let held_back = std::mem::take(&mut project.held_back);
    drop(attempt.libraries);
    let roots = Vec::from_iter(modules.keys().chain(&project.whole));
    let Some(checked) = &mut held.0 else {
        return Err(fail("antt didn't check the project".to_string()));
    };
    let Project {
        records,
        reported_alone,
        computed: wanted,
        described,
        suggestions,
        handles,
        axioms,
        ..
    } = project;

    let (mut errors, mut alone) = (Vec::new(), Vec::new());
    for report in &checked.modules {
        let file = modules.get(&report.name).copied();
        let found = errors_in(report, file, &names, &handles);
        let library = report.name.split('.').next();
        if library.is_some_and(|it| reported_alone.contains(it)) {
            alone.extend(found.iter().filter(|it| it.has_location()).cloned());
        }
        errors.extend(found);
    }
    if !alone.is_empty() {
        return Err(alone);
    }

    // An import is refused once for each snippet that it serves.
    let mut seen = HashSet::new();
    errors.retain(|it| seen.insert(it.clone()));

    // An error with no location mostly repeats an earlier one, from a module that it imports.
    if errors.iter().any(Error::has_location) {
        errors.retain(Error::has_location);
    } else {
        errors.truncate(1);
    }
    if !errors.is_empty() {
        return Err(errors);
    }

    // After a fault, antt may accept a definition and lose its warning about a pattern's variable.
    if let Some((module, fault)) = checked.all_caught().first() {
        let (name, what) = (&fault.declaration, &fault.what);
        let message = format!("antt had a fault of its own at `{name}` in `{module}`: {what}");
        return Err(fail(message));
    }

    filed.and_then(|it| it.were_taken(&checked.modules)).map_err(fail)?;

    // Only antt's verdict counts, so a failure that has no error above is still a failure.
    let used = axioms_rested_on(roots.iter().filter_map(|root| checked.module(root)));
    let are_accepted = used.iter().all(|it| axioms.contains_key(it));
    let passes = |verdict| match verdict {
        Verdict::Accepted => true,
        Verdict::AcceptedWithAxioms => are_accepted && !axioms.is_empty(),
        _ => false,
    };
    for root in roots {
        if !checked.module(root).is_some_and(|it| passes(it.verdict())) {
            return Err(fail(format!("antt didn't accept {root}")));
        }
    }
    if !checked.unusable.is_empty() || !passes(Verdict::of_file(&[], None, &checked.modules)) {
        return Err(fail("antt didn't accept the project".to_string()));
    }

    if let Some(Err(message)) = &checked.carried {
        return Err(fail(message.clone()));
    }

    let items = KernelItems::of(&checked.globals);
    let computed = wanted
        .iter()
        .map(|(module, item)| bytes_of(items, &format!("{module}.{item}")));
    let computed = computed.map(Option::unwrap_or_default).collect();
    let described = described.iter().map(|(library, item)| {
        let pieces = checked.modules.iter().filter(|it| without_pieces(&it.name) == *library);
        let names_there = pieces.map(|it| format!("{}.{item}", it.name));
        // Of an `abbrev` that leaves out some of its module's parameters, antt keeps the body in a second item.
        let both = names_there.flat_map(|name| [format!("{name}.@abbrev"), name]);
        let found = both.filter_map(|name| checked.globals.lookup(&name)).next();
        let held = as_held(&checked.globals, found.ok_or(format!("`{item}` isn't there to describe"))?, stack)?;
        Ok(names.put_in(without_pieces(&held)))
    });
    let described = described.collect::<Result<_, _>>().map_err(fail)?;

    let names = matches!(leaves, Leaves::Cache).then(|| checked.modules.iter().map(|it| it.name.clone()));
    let names = Vec::from_iter(names.into_iter().flatten());

    // What the interface doesn't need goes first, to leave room for it.
    let parts = std::mem::take(&mut checked.handed_back.parts);
    for (module, part) in &parts {
        // The library of a module's layers counts as the module's own, and so does that of their stand-ins.
        let library = module.split('.').next().unwrap_or_default().trim_end_matches(LAYERS);
        if let Some(but) = held_back.get(library)
            && let Some(name) = held_back_in(part, but).map_err(fail)?
        {
            return Err(fail(format!("held back: {}", without_pieces(&name))));
        }
    }
    let (table, rest) = held.0.take().map(|it| (it.table, (it.globals, it.modules))).unzip();
    drop(FreedAside(rest));
    let table = FreedAside(table);
    let read = table.0.as_ref().and_then(Table::interfaces);
    let read = || read.ok_or_else(|| fail("antt kept no record of the check".to_string()));
    let with_own = |name: &str, wrote: &[u8], read| records.encode_with(record(name, wrote, read));
    let interface = match leaves {
        Leaves::Interface(name) => {
            let (all, read) = (with_passed_on(parts, &interfaces).map_err(fail)?, read()?);
            encode_interface(all, (&floors, &homes), |hash| with_own(&name, hash, read))
        }
        Leaves::Cache => {
            // A build may check several sets of folders, so each is named by its sum.
            let cannot = |error| fail(format!("can't use {}: {error}", cache.display()));
            let sum = std::fs::read(cache.join("carried/sum")).map_err(cannot)?;
            let all = with_own(&format!("the folders {}", sha256(&sum)), &sum, read()?);
            std::fs::write(cache.join(IN_CACHE), all).map_err(cannot)?;
            filed::add(&cache, names).map_err(cannot)?;
            sum
        }
        Leaves::Nothing => Vec::new(),
    };

    intact()?;
    let suggestions = suggestions.map_or_else(Vec::new, |(_, proofs)| {
        let [used, refused, unused, saved] = proofs.counts();
        let note = format!("arithmetic proofs used {used}, refused {refused}, unused {unused}, available {saved}");
        vec![note, String::from_utf8(proofs.written()).expect("only numbers and words")]
    });
    Ok(Accepted {
        suggestions,
        interface,
        computed,
        described,
    })
}

fn definition_count(libraries: &[Library]) -> usize {
    let modules = libraries.iter().flat_map(|it| it.generated().into_values());
    modules.map(|it| it.definitions.len()).sum()
}

/// Finds something in a part of an interface that belongs to none of these definitions, and gives its whole name.
/// antt lists what belongs together under one key, the least of its names. That is a definition with what antt
/// derives from it under its name, since no generated definition is mutual with another.
fn held_back_in(part: &[u8], but: &BTreeSet<String>) -> Result<Option<String>, String> {
    let header = Stated::parse(part)?;
    let clusters = listed(&header, part)?;
    // Then something needs the module itself.
    if clusters.is_empty() {
        return Ok(Some(header.module));
    }
    let is_let_through = |key: &str| {
        let own = key.strip_prefix(&header.module).and_then(|it| it.strip_prefix('.'));
        own.and_then(|it| it.split('.').next()).is_some_and(|it| but.contains(it))
    };
    Ok(clusters.into_iter().map(|it| it.0).find(|key| !is_let_through(key)))
}

/// Adds the parts of the interfaces that are passed on to those that antt wrote.
fn with_passed_on(
    written: Vec<(String, Vec<u8>)>,
    interfaces: &[(Arc<Interface>, bool)],
) -> Result<Parts<'_>, String> {
    let mut all = Parts::from_iter(written.into_iter().map(|(name, it)| (name, Part::Written(it))));
    for (interface, _) in interfaces.iter().filter(|(_, is_passed_on)| *is_passed_on) {
        for (module, part) in interface.parts() {
            if all.insert(module.clone(), part).is_some() {
                return Err(format!("an interface can't have `{module}` twice"));
            }
        }
    }
    Ok(all)
}

/// Freeing a check's data takes a while, and the process can usually exit first.
struct FreedAside<T: Send + 'static>(Option<T>);

impl<T: Send + 'static> Drop for FreedAside<T> {
    fn drop(&mut self) {
        let held = self.0.take();
        let free = move || antt_terms::try_with_large_stack(move |_| drop(held));
        _ = std::thread::Builder::new().spawn(free);
    }
}

/// Returns the modules to check, each with its origin if it is a file.
fn own_modules(libraries: &[Library]) -> BTreeMap<String, Origin> {
    let mut modules = BTreeMap::new();
    for library in libraries {
        modules.extend(library.files().map(|(name, file)| (name, Origin::of(file))));
        if let Source::Pieces(_) = library.source {
            modules.insert(library.name.clone(), Origin::NONE);
        }
        for name in library.generated().into_keys() {
            modules.insert(name.to_string(), Origin::NONE);
        }
    }
    modules
}

fn options(
    project: &Project,
    interfaces: impl Iterator<Item = Arc<Interface>>,
    leaves: &Leaves,
    dir: PathBuf,
    threads: usize,
    stack: StackBudget,
) -> CheckOptions {
    let folders = || project.folders.iter().map(|(name, _)| name);
    let under_folders = || folders().map(|name| format!("{name}.")).collect();
    let caches = project.caches.iter().map(|cache| Below {
        dir: cache.clone(),
        modules: folders().cloned().chain([BUILT_IN.to_string()]).collect(),
        under: under_folders(),
        archive: None,
    });

    let interfaces = interfaces.enumerate().map(|(index, interface)| Below {
        dir: format!("/interface {index}").into(),
        modules: Default::default(),
        under: Vec::new(),
        archive: Some(interface),
    });

    let carry = match leaves {
        Leaves::Interface(_) => Some(Own {
            shows: project.exports.clone(),
            everywhere: folders().chain(&project.shared).cloned().collect(),
            interface: true,
            hands_back: true,
            ..Own::default()
        }),
        // This leaves each item's hash in the cache. Otherwise a later check has to load and hash
        // every item that its interfaces mention.
        Leaves::Cache => Some(Own {
            modules: folders().cloned().collect(),
            under: under_folders(),
            interface: true,
            ..Own::default()
        }),
        Leaves::Nothing => None,
    };
    let taken = match leaves {
        Leaves::Interface(_) | Leaves::Cache => Taken::Unlinked,
        Leaves::Nothing => Taken::LinkedBy(project.records.to_vec()),
    };

    // A build throws its cache away, so nothing gets a record until it is checked again. But a checked
    // folder is for later steps, and a check of files that leaves nothing is there to be repeated, with
    // little change to what is generated.
    let has_files = project.libraries.iter().any(|it| it.files().next().is_some());
    let keeps_records: fn(&str, bool) -> bool = match leaves {
        Leaves::Nothing if has_files => |name, was_checked| was_checked || is_piece(name),
        Leaves::Cache => |_, was_checked| was_checked,
        _ if dir.read_dir().is_ok_and(|mut it| it.next().is_some()) => |_, was_checked| was_checked,
        _ => |_, _| false,
    };

    let stand_ins = project.stand_in_tables.iter();
    let stand_ins = stand_ins.map(|it| passes::Table::Bytes(it.as_slice().into()));
    CheckOptions {
        cache: Some(Cache { dir, threads: 0 }),
        cache_below: caches.chain(interfaces).collect(),
        carry,
        interfaces: taken,
        passes: project.homes.tables().into_iter().chain(stand_ins).collect(),
        natives: NativeSet::none_of(NativeRegistry::new(antt_native::ALL)),
        places: Some(Arc::new(Threads::new(threads, || {
            antt_meter::left(u64::MAX)
        }))),
        keeps_records,
        read_by_others: Some(is_in_specs),
        session_wanted: !project.computed.is_empty() || !project.described.is_empty(),
        ..CheckOptions::on(stack)
    }
}

/// Whether the module of this name is of a crate's `specs/`, which states what its contracts mean.
/// Behind `Rattle` and the crate's name, its library's has `specs`, or `crate` and `impls` for
/// `specs/Impls.antt` and the files below it. It goes on after that for files that are for tests.
fn is_in_specs(module: &str) -> bool {
    let library = module.split('.').next().unwrap_or_default();
    let names = Vec::from_iter(library.split(JOINER).skip(2));
    names.starts_with(&["specs"]) || names.starts_with(&["crate", "impls"])
}

/// Another process can't get the same one.
fn new_folder_in(cache: &std::path::Path) -> std::io::Result<PathBuf> {
    std::fs::create_dir_all(cache)?;
    for number in 0..u32::MAX {
        let folder = cache.join(format!("run-{number}"));
        match std::fs::create_dir(&folder) {
            Err(error) if error.kind() == std::io::ErrorKind::AlreadyExists => {}
            made => return made.map(|()| folder),
        }
    }
    Err(std::io::ErrorKind::StorageFull.into())
}

/// Empties a cache, so that a check which begins again takes nothing of the attempt before and leaves nothing of
/// it there. One with a fault stays as it is, and the next check refuses it. Returns `false` if it can't be emptied,
/// also if it is a link.
pub fn empty_cache(cache: &str) -> bool {
    remove_all_in(std::path::Path::new(cache)).is_ok()
}

fn remove_all_in(folder: &std::path::Path) -> std::io::Result<()> {
    match std::fs::symlink_metadata(folder) {
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(()),
        Err(error) => return Err(error),
        Ok(found) if !found.is_dir() => return Err(std::io::ErrorKind::NotADirectory.into()),
        Ok(_) => {}
    }
    if folder.join(FAULT).try_exists()? {
        return Ok(());
    }
    for entry in std::fs::read_dir(folder)? {
        let entry = entry?;
        match entry.file_type()?.is_dir() {
            true => std::fs::remove_dir_all(entry.path())?,
            false => std::fs::remove_file(entry.path())?,
        }
    }
    Ok(())
}

/// Marks a cache in which antt may have kept what it accepted after a fault, which a later check wouldn't hear of.
const FAULT: &str = "fault";

/// An empty library.
const ABOVE_ALL: &str = "project-'";

/// One run of antt.
struct Attempt {
    leaves: Leaves,
    modules: BTreeMap<String, Origin>,
    names: Paths,
    checked: FreedAside<LibraryChecked>,
    libraries: Libraries,
}

impl Attempt {
    /// It takes the project's libraries.
    fn new(project: &mut Project, options: CheckOptions) -> Result<Attempt, String> {
        let (leaves, modules) = (Leaves::of(project), own_modules(&project.libraries));
        let roots = Vec::from_iter(modules.keys().chain(&project.whole).cloned());
        let names = Paths::of(project.libraries.iter().map(|it| &it.name));

        // antt finds the roots from the last library, so that one has to see them all.
        let apart = project.libraries.iter().filter(|it| is_set_apart(&it.name));
        let mut last = Library::new(ABOVE_ALL, Source::Pieces(Pieces::passing_on(Vec::new())));
        last.sees = apart.map(|it| it.name.clone()).collect();
        if !last.sees.is_empty() {
            project.libraries.push(last);
        }

        let (libraries, mut resolver) = resolver(project)?;
        let checked = check_modules(&roots, &mut resolver, options).map_err(|it| it.to_string())?;
        Ok(Attempt {
            leaves,
            modules,
            names,
            checked: FreedAside(Some(checked)),
            libraries,
        })
    }

    /// Whether they may read otherwise than those of whole modules. An error in a layer names its module's other
    /// items by their paths, two pieces' errors come in another order, and a module that stopped says nothing.
    fn errors_show_layers(&self, handles: &Handles) -> bool {
        let reports = || self.checked.0.iter().flat_map(|it| &it.modules);
        let failed = reports().filter(|it| it.verdict() != Verdict::Accepted);
        let in_layers = failed.filter_map(|report| {
            let (library, _) = report.name.split_once('.')?;
            let path = library.strip_suffix(LAYERS)?.replace(JOINER, ".");
            let file = self.modules.get(&report.name).copied();
            Some((path, errors_in(report, file, &self.names, handles)))
        });

        let found = Vec::from_iter(in_layers.filter(|(_, errors)| !errors.is_empty()));
        match &found[..] {
            [] => false,
            [(path, errors)] => {
                errors.iter().any(|it| it.message().contains(path) || !it.has_location())
                    || reports().any(|it| it.stopped.is_some())
            }
            _ => true,
        }
    }

    fn has_fault(&self) -> bool {
        self.checked.0.iter().any(|it| !it.all_caught().is_empty())
    }

    fn has_failed(&self) -> bool {
        let mut reports = self.checked.0.iter().flat_map(|it| &it.modules);
        reports.any(|it| !matches!(it.verdict(), Verdict::Accepted | Verdict::AcceptedWithAxioms))
    }

    fn into_libraries(mut self) -> Result<Vec<Library>, String> {
        drop(self.checked.0.take());
        let shared = self.libraries.0.take().into_iter().flatten();
        let shared = shared.filter(|it| it.name != ABOVE_ALL);
        let all = shared.map(Arc::into_inner).collect::<Option<_>>();
        all.ok_or("antt still holds a library".to_string())
    }
}

type Libraries = FreedAside<Vec<Arc<Library>>>;

/// Takes the project's libraries. They outlive the resolver, which can't be freed on another thread.
fn resolver(project: &mut Project) -> Result<(Libraries, WithPlugins<'static>), String> {
    let layout = layout(project);
    let last = layout.libraries.len().checked_sub(1);
    let all = ProjectModules::new(layout, last.ok_or("the project is empty")?);
    let mut texts = HeldTexts::new(Box::new(project.hashed.over(all)));
    for (name, file) in project.libraries.iter().flat_map(Library::files) {
        texts.hold(name, file.text.as_str(), None);
    }

    let shared = Vec::from_iter(project.libraries.drain(..).map(Arc::new));
    let plugins = shared.iter().map(|it| it.clone() as Arc<dyn Plugin>).collect();
    let libraries = FreedAside(Some(shared));
    let resolver = WithPlugins::new(Box::new(texts), Plugins::new(plugins)?)?;
    Ok((libraries, resolver))
}

/// Returns what a project file would say: what each library may import, and by which path.
fn layout(project: &Project) -> antt::Project {
    let mut libraries = Vec::<antt::Library>::new();
    let mut mounts = Vec::new();

    for (name, folder) in &project.folders {
        let earlier = (0..libraries.len()).collect();
        libraries.push(antt::Library::of_files(name, folder, earlier));
    }

    for library in &project.libraries {
        let by = libraries.len();
        let is_written = matches!(library.source, Source::Files(_));
        let may_name = |other: &usize| {
            let name = &libraries[*other].name;
            let is_open = !is_written || !project.indirect.contains(name);
            is_open && (!is_set_apart(name) || library.sees.contains(name))
        };
        let earlier = if library.at_hand() { 0..by } else { 0..0 };

        // antt finds the roots from the last one.
        let is_last = by + 1 == project.folders.len() + project.libraries.len();
        let imported = (project.has_few_mounts && !is_last).then(|| library.imported());
        let is_imported = |it: &usize| imported.as_ref().is_none_or(|all| all.contains(&libraries[*it].name));
        let deps = Vec::from_iter(earlier.filter(may_name).filter(is_imported));
        libraries.push(antt::Library {
            name: library.name.clone(),
            source: antt::Source::Plugin,
            deps: deps.clone(),
        });

        if library.at_hand() {
            let is_mounted = |it: &usize| *it >= project.folders.len() && !library.only_passes_on();
            let mounted = deps.into_iter().filter(is_mounted).chain([by]);
            let replaced = BTreeSet::from_iter(library.sees.iter().filter_map(|it| stands_in_for(it)));
            mounts.extend(mounted.filter_map(|library| {
                let name = libraries[library].name.as_str();
                let name = stands_in_for(name).or((!replaced.contains(name)).then_some(name));
                let at = name.filter(|it| !is_set_apart(it))?.replace(JOINER, ".");
                Some(antt::Mount { by, library, at })
            }));
        }
    }

    antt::Project {
        file: PathBuf::new(),
        libraries,
        native_extensions: ["nat", "char", "string"].map(String::from).to_vec(),
        axioms: project.axioms.keys().map(RestedOn::whole_name).collect(),
        mounts,
        unread: Vec::new(),
    }
}
