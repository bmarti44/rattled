// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Asks antt both ways. Most tests change one thing, and show what comes of it.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::fs;
use std::io::Read;
use std::os::unix::fs::PermissionsExt;
use std::path::Path;
use std::path::PathBuf;
use std::sync::Arc;

use antt_elab::session::Archive;
use antt_elab::session::FileBelow;
use antt_terms::StackBudget;
use antt_text::hash::Digest;

use crate::check::FAULT;
use crate::check::Leaves;
use crate::check::question::Places;
use crate::check::question::Question;
use crate::check::question::answer;
use crate::check::question::answer::said;
use crate::check::question::both::ask;
use crate::check::question::both::both_ways;
use crate::check::question::both::compared;
use crate::check::question::both::difference;
use crate::check::question::folder::LIST;
use crate::check::question::marks::Mark;
use crate::check::question::own::Own;
use crate::check::question::sum::start_of;
use crate::check::question::sum::sum;
use crate::check::question::tests::Build;
use crate::check::question::tests::IS_SMALL;
use crate::check::question::tests::path;
use crate::check::report_of;
use crate::check::run;
use crate::interface::Head;
use crate::interface::Stored;
use crate::library::Files;
use crate::module::Module;
use crate::project::Project;
use crate::records::IN_CACHE;
use crate::records::Records;
use crate::report::Accepted;
use crate::report::Error;
use crate::report::Report;
use crate::term::Term;

const IS_BELOW: &str = "from Logic.Limit use limit
from Prim.Native.Nat use ◌≤◌
pub is_below : limit ≤ 0
is_below = omega
";

fn with_logic(test: &str) -> Build {
    let build = Build::new(test);
    build.set_limit(1);
    build.check_logic("checked");
    build
}

/// An exported library of one text, which others can build on.
fn interface_of(build: &Build, text: &str, own: &str) -> Vec<u8> {
    build.check(build.over("checked", text), own).unwrap()
}

fn add_library(project: &mut Project, name: &str, text: &str, location_id: u32) {
    let mut files = Files::default();
    files.add("Lib.antt", text, location_id);
    project.add_files(&path(name), files);
}

fn taken_apart(project: &Project) -> (Question, Places) {
    Question::of(project, &Own::Nothing).unwrap()
}

/// Asks both ways, and leaves no mark.
fn unmarked(project: Project, folder: &Path, threads: usize, by_bytes_first: bool) -> Result<Report, String> {
    both_ways(project, folder, threads, None, |_| by_bytes_first)
}

/// Asks one project as today, and another question by its bytes.
fn against(build: &Build, project: Project, question: (Question, Places), own: &str) -> Result<Report, String> {
    let (folder, second) = (build.place(own), build.place(&format!("{own}-second")));
    fs::create_dir_all(&second).unwrap();
    compared(project, question, (&folder, &second), 2, own.ends_with("first"), &mut Vec::new()).map_err(|it| it.why)
}

fn first_error(report: &Report) -> (u32, &str) {
    let error = &report.0.as_ref().err().unwrap()[0];
    (error.location_id(), error.message())
}

/// A step over an interface that comes in a file, with so many wrong bytes at its end.
fn over_stored(build: &Build, low: &[u8], wrong: usize) -> Project {
    let start = crate::records::records_length(low);
    let file = build.place(&format!("low-{wrong}"));
    // The last bytes of its parts come before the hash.
    let end = low.len() - 32;
    fs::write(&file, [&low[..end - wrong], &vec![b'~'; wrong], &low[end..]].concat()).unwrap();
    let mut project = build.with_logic();
    project.add_cache(&build.folder("checked"));
    let length = (low.len() - start) as u64;
    project.add_stored_interface(&low[..start], file.to_str().unwrap(), start as u64, length, &low[start..start + 16], false, false);
    add_library(&mut project, "Last", "from Own use is_small\nfrom Prim.Native.Nat use ◌≤◌\npub one : 1 ≤ 2\none = omega\n", 3);
    project
}

/// The one in which the bytes' way writes, while antt is asked both ways.
fn second_folder(build: &Build, own: &str) -> PathBuf {
    let mut beside = build.place("").read_dir().unwrap().map(|it| it.unwrap().path());
    beside.find(|it| it.to_str().unwrap().contains(&format!("{own}.by-bytes-"))).unwrap()
}

/// Whoever sets the variable by accident gets the answer and the files as ever, and nothing beside them.
#[test]
fn asking_both_ways_changes_neither_the_answer_nor_the_files() {
    let build = with_logic("unchanged");
    let low = interface_of(&build, IS_SMALL, "low");
    // An older compiler carried nothing for the next step, and listed no files.
    copy(&build.place("checked"), &build.place("older"));
    fs::remove_dir_all(build.place("older/carried")).unwrap();
    fs::remove_file(build.place("older").join(LIST)).unwrap();
    let without_texts = || {
        let mut project = build.over("checked", IS_SMALL);
        project.hashed.libraries.clear();
        project
    };
    let with_axiom = || {
        let mut project = build.over("checked", IS_SMALL);
        project.accept_axiom("Prim.Axiom.lem");
        project
    };
    let with_problem = || {
        let mut project = build.over("checked", IS_SMALL);
        project.check_whole("Missing");
        project
    };
    let without_files = || {
        let mut project = build.over("checked", IS_SMALL);
        project.leave_no_files();
        project
    };
    let cases: [(&str, &dyn Fn() -> Project, bool); 11] = [
        ("accepted", &|| build.over("checked", IS_SMALL), true),
        ("refused", &|| build.over("checked", IS_BELOW), false),
        ("unread", &|| build.over("checked", "nonsense"), false),
        ("without-texts", &without_texts, true),
        ("with-an-axiom", &with_axiom, true),
        ("with-a-problem", &with_problem, false),
        ("over-an-interface", &|| over_stored(&build, &low, 0), true),
        ("over-a-damaged-one", &|| over_stored(&build, &low, 1), false),
        ("over-an-older-folder", &|| build.over("older", IS_SMALL), true),
        ("without-a-checked-folder", &|| build.over("nowhere", IS_SMALL), true),
        ("without-module-files", &without_files, true),
    ];
    for (name, project, is_accepted) in cases {
        let today = ask(project(), &build.place(name), 2);
        assert_eq!(today.is_accepted(), is_accepted, "{name}: {:?}", today.0.as_ref().err());
        for first in [false, true] {
            let own = format!("{name}-{first}");
            let report = unmarked(project(), &build.place(&own), 2, first).unwrap();
            assert_eq!(difference(&today, &report, (&build.place(name), &build.place(&own))), None, "{own}");
            assert!(build.files_in(name) == build.files_in(&own), "{own}");
        }
    }

    let count = |own| build.files_in(own).keys().filter(|it| it.extension().is_some_and(|it| it == "oantt")).count();
    assert!(count("accepted-true") > 0);
    assert_eq!(count("without-module-files-true"), 0);

    // It can't always write beside the step's folder.
    let closed = build.place("closed");
    fs::create_dir_all(closed.join("own")).unwrap();
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o555)).unwrap();
    let report = unmarked(build.over("checked", IS_SMALL), &closed.join("own"), 2, false);
    fs::set_permissions(&closed, fs::Permissions::from_mode(0o755)).unwrap();
    assert!(report.unwrap().is_accepted());

    // To open a pipe or a device could do anything.
    let odd = build.place("odd");
    fs::create_dir_all(&odd).unwrap();
    std::os::unix::fs::symlink("/dev/null", odd.join("device")).unwrap();
    assert!(unmarked(build.over("checked", IS_SMALL), &odd, 2, false).unwrap().is_accepted());

    let left = build.place("").read_dir().unwrap().map(|it| it.unwrap().file_name().into_string().unwrap());
    assert_eq!(left.filter(|it| it.contains("by-bytes")).count(), 0);
}

fn copy(from: &Path, to: &Path) {
    fs::create_dir_all(to).unwrap();
    for entry in from.read_dir().unwrap() {
        let entry = entry.unwrap();
        let to = to.join(entry.file_name());
        match entry.path().is_dir() {
            true => copy(&entry.path(), &to),
            false => _ = fs::copy(entry.path(), to).unwrap(),
        }
    }
}

/// The same files in other folders and with other location ids make the same question. An error is where the host put the file.
#[test]
fn another_place_changes_no_question_and_still_places_its_errors() {
    let (one, other) = (with_logic("one-place"), Build::new("other-place"));
    other.set_limit(1);
    copy(&one.place("checked"), &other.place("checked"));
    let mut names = Vec::new();
    for (build, location_id) in [(&one, 4), (&other, 9)] {
        let project = || {
            let mut project = build.over("checked", IS_SMALL);
            add_library(&mut project, "Above", IS_BELOW, location_id);
            project
        };
        let (question, _) = taken_apart(&project());
        assert_eq!(question.unnamed, None);
        names.push(question.name);
        for first in [false, true] {
            let report = unmarked(project(), &build.place(&format!("above-{first}")), 2, first).unwrap();
            let (at, message) = first_error(&report);
            assert_eq!(at, location_id);
            assert!(message.contains("omega"), "{message}");
        }
    }
    assert_eq!(names[0], names[1]);
}

#[test]
fn a_text_is_another_question_as_a_lemma_and_only_a_lemma_may_choose() {
    let build = Build::new("lemma");
    let project = |folder: &str| {
        let (mut project, mut files) = <(Project, Files)>::default();
        files.add("Lib.antt", "pub mod Lemmas\n", 1);
        files.add("Lemmas.antt", "pub mod Use\n", 2);
        files.add(&format!("{folder}/Use.antt"), "pub same : Type 0 → Type 0\nsame A = search\n", 3);
        project.add_files(&path("Rattle.host.specs"), files);
        project
    };
    let (lemma, spec) = ("../lemmas", "Lemmas");
    assert!(taken_apart(&project(lemma)).0.name != taken_apart(&project(spec)).0.name);
    for first in [false, true] {
        assert!(unmarked(project(lemma), &build.place(&format!("lemma-{first}")), 2, first).unwrap().is_accepted());
        let refused = unmarked(project(spec), &build.place(&format!("spec-{first}")), 2, first).unwrap();
        assert!(first_error(&refused).1.contains("chooses a value that others read"));
    }
}

/// Each writer loses something on which a no hangs. The sums show it. If they had lost it too, the answers would differ.
#[test]
fn a_writer_that_loses_what_a_no_hangs_on_is_found_out() {
    let build = with_logic("lossy");
    let over = |change: fn(&mut Project)| {
        let mut project = build.over("checked", IS_SMALL);
        change(&mut project);
        project
    };
    // Each with what such a writer would leave of it.
    let losses: [(&str, &str, fn(&mut Project), fn(&mut Project)); 5] = [
        ("library", "libraries", |it| add_library(it, "False", IS_BELOW, 2), |_| {}),
        ("held-back", "held_back", |it| it.hold_back(&path("Own"), &path("other")), |_| {}),
        ("indirect", "indirect", |it| (add_above(it), it.mark_indirect(&path("Own"))).1, add_above),
        ("import", "libraries", |it| add_snippets(it, SECOND, FIRST), |it| add_snippets(it, FIRST, FIRST)),
        ("withheld", "libraries", |it| add_snippets(it, FIRST, SECOND), |it| add_snippets(it, FIRST, FIRST)),
    ];
    for (name, field, whole, less) in losses {
        for order in ["last", "first"] {
            let (question, places) = taken_apart(&over(less));
            let lost = Question { bytes: question.bytes, ..taken_apart(&over(whole)).0 };
            let why = against(&build, over(whole), (lost, places), &format!("{name}-sums-{order}")).err().unwrap();
            assert_eq!(why, format!("the bytes of a question lack some of the project's `{field}`"));

            let why = against(&build, over(whole), taken_apart(&over(less)), &format!("{name}-{order}")).err().unwrap();
            assert!(why.contains("differently: it accepts the bytes, and refuses the check with"), "{why}");
        }
    }
}

fn add_above(project: &mut Project) {
    add_library(project, "Above", "pub from Own use is_small\n", 2);
}

const FIRST: u32 = 7;
const SECOND: u32 = 8;

/// What a snippet may name hangs on its place alone. The first needs the import, and the second the name that one of them lacks.
fn add_snippets(project: &mut Project, imports: u32, lacks: u32) {
    add_library(project, "Beside", "pub Any : Type 1\nAny = Type 0\n", 2);
    add_library(project, "Open", "pub Some : Type 1\nSome = Type 0\n", 3);
    let mut module = Module::default();
    module.open(path("Open"));
    for (name, snippet, text) in [("first", FIRST, "Any"), ("second", SECOND, "Some")] {
        module.define(name, Term::Universe(1), Term::snippet(text, 0, snippet, ""), false, 4);
    }
    module.import_line(imports, "from Beside use Any", "", 9);
    module.withhold(lacks, "Some");
    project.add_module(&path("Generated"), module);
}

/// A no by the bytes alone is as bad as a yes.
#[test]
fn any_difference_is_an_error() {
    let build = with_logic("differs");
    let of = |text: &str| taken_apart(&build.over("checked", text));
    let differs = |text: &str, other: &str, own: &str, expected: &str| {
        let why = against(&build, build.over("checked", text), of(other), own).err().unwrap();
        assert!(why.contains(expected), "{why}");
    };
    differs(IS_SMALL, IS_BELOW, "no", "it accepts the check, and refuses the bytes with");
    differs(IS_BELOW, "nonsense", "errors", "it refuses both, the check with");
    let other = IS_SMALL.replace("is_small", "is_little");
    differs(IS_SMALL, &other, "interface", "it accepts both, with other interface");
    // An opaque proof is no part of an interface, but the checked file has it.
    let longer = IS_SMALL.replace("= omega", "= let it : limit ≤ 1 = omega in it");
    differs(IS_SMALL, &longer, "files", "they leave different files Own.oantt");
}

/// An error can name the folder in which the step writes, and each way has its own. Nothing else in it may differ.
#[test]
fn each_way_may_name_its_own_folder_and_no_other() {
    let build = with_logic("named");
    for first in [false, true] {
        let own = build.place(&format!("own-{first}"));
        fs::create_dir_all(&own).unwrap();
        fs::write(own.join(FAULT), "").unwrap();
        let report = unmarked(build.over("checked", IS_SMALL), &own, 2, first).unwrap();
        assert!(first_error(&report).1.ends_with(&format!("; remove {}", own.display())));
    }

    let folders = (Path::new("out/x.cache"), Path::new("out/x.cache.by-bytes-7-0"));
    let refused = |error: Error| Report(Err(vec![error]));
    let today = refused(Error::without_location("can't use out/x.cache/run-0: no room".to_string()));
    let is_same = |other: Error| difference(&today, &refused(other), folders).is_none();
    assert!(is_same(Error::without_location("can't use out/x.cache.by-bytes-7-0/run-0: no room".to_string())));
    for other in [
        "can't use out/x.cache.by-bytes-7-0/run-0: no rooms",
        "can't see out/x.cache.by-bytes-7-0/run-0: no room",
        "can't use out/x.cache.by-bytes-7-0/run-1: no room",
        "can't use out/x.cache.by-bytes-7-1/run-0: no room",
        "can't use out/y.cache/run-0: no room",
        "can't use /run-0: no room",
        "can't use run-0: no room in out/x.cache.by-bytes-7-0",
    ] {
        assert!(!is_same(Error::without_location(other.to_string())), "{other}");
    }
    assert!(!is_same(Error::in_file(1, 0..1, "can't use out/x.cache.by-bytes-7-0/run-0: no room")));
}

/// Today antt trusts a checked file whose own sums are right, and one that isn't right it checks again.
#[test]
fn a_checked_folder_that_is_not_as_listed_makes_the_two_differ() {
    let build = with_logic("changed-folder");
    let kept = build.place("kept");
    copy(&build.place("checked"), &kept);
    // The usual way takes this from a forged file, though the library's text says otherwise.
    let false_claim = IS_SMALL.replace("limit ≤ 1", "2 ≤ limit");
    let changes: [(&str, &str, &dyn Fn(&Path)); 7] = [
        ("forged", &false_claim, &|_| build.forge_limit("checked")),
        ("missing", IS_SMALL, &|it| fs::remove_file(it.join("Logic.Limit.oantt")).unwrap()),
        ("damaged", IS_SMALL, &|it| fs::write(it.join("Logic.Limit.oantt"), "nothing").unwrap()),
        ("carries-nothing", IS_SMALL, &|it| fs::remove_dir_all(it.join("carried")).unwrap()),
        ("records", IS_SMALL, &|it| fs::write(it.join(IN_CACHE), "{\"of\":\"Other\"}\n").unwrap()),
        ("sum", IS_SMALL, &|it| {
            let mut sum = fs::read(it.join("carried/sum")).unwrap();
            sum[0] ^= 1;
            fs::write(it.join("carried/sum"), sum).unwrap();
        }),
        ("list", IS_SMALL, &|it| {
            let list = fs::read_to_string(it.join(LIST)).unwrap();
            let line = list.lines().find(|it| it.ends_with("  Logic.Limit.oantt")).unwrap();
            let changed = list.replace(line, &format!("{}  Logic.Limit.oantt", "0".repeat(64)));
            fs::write(it.join(LIST), changed).unwrap();
        }),
    ];
    for (name, text, change) in changes {
        for first in [false, true] {
            fs::remove_dir_all(build.place("checked")).unwrap();
            copy(&kept, &build.place("checked"));
            change(&build.place("checked"));
            let why = unmarked(build.over("checked", text), &build.place(&format!("{name}-{first}")), 2, first);
            let why = why.err().unwrap();
            assert!(why.contains("accepts the check, and refuses the bytes") && why.contains("isn't the file that"), "{why}");
        }
    }

    // Nobody listed this file, so nobody reads it.
    fs::remove_dir_all(build.place("checked")).unwrap();
    copy(&kept, &build.place("checked"));
    fs::write(build.place("checked").join("Logic.Stray.oantt"), "nothing").unwrap();
    assert!(unmarked(build.over("checked", IS_SMALL), &build.place("stray"), 2, false).unwrap().is_accepted());
}

/// The bytes name each interface by its hash and its place in the order.
#[test]
fn an_interface_in_anothers_place_is_found_out() {
    let build = with_logic("swapped");
    let of = |own: &str, text: &str| {
        let mut project = Project::default();
        add_library(&mut project, own, text, 1);
        project.export(&path(own));
        build.check(project, own).unwrap()
    };
    let (one, other) = (of("One", "pub T : Type 1\nT = Type 0\n"), of("Two", "pub T : Type 1\nT = Type 0\n"));
    let project = || {
        let mut project = Project::default();
        project.add_interface(&one);
        project.add_interface(&other);
        add_library(&mut project, "Last", "from One use T\nabbrev pub it : Type 1\nit = T\n", 2);
        project
    };
    let (question, mut places) = taken_apart(&project());
    places.interfaces.swap(0, 1);
    let why = against(&build, project(), (question, places), "last").err().unwrap();
    assert_eq!(why, "the bytes of a question lack some of the project's `interfaces`");
}

/// Those who look for damage read all of it once. What others read counts apart, and without the variable nobody takes the time.
#[test]
fn an_interface_knows_what_was_read_of_it() {
    let build = with_logic("times");
    let bytes = interface_of(&build, IS_SMALL, "low");
    let file = build.place("low-file");
    fs::write(&file, &bytes).unwrap();
    let start = crate::records::records_length(&bytes);
    let opened = |is_timed: bool| {
        let stored = Stored::open(file.to_str().unwrap(), start as u64, (bytes.len() - start) as u64, is_timed).unwrap();
        let (head, ..) = Head::read(&stored, None).unwrap();
        Arc::new(head.over(stored))
    };
    assert!(opened(false).times().is_none());

    let interface = opened(true);
    interface.look_for_damage().unwrap().join().unwrap();
    let modules = Vec::from_iter(interface.parts().map(|it| it.0));
    let length = |module: &String| interface.open(FileBelow::Part(module)).unwrap().0;
    let all = modules.iter().map(length).sum::<u64>();
    let [looking, reading] = interface.times().unwrap().so_far();
    assert_eq!((looking[0], reading), (all, [0; 3]));
    assert!(looking[1] > 0 && looking[2] > 0);

    interface.open(FileBelow::Part(&modules[0])).unwrap().1.read_to_end(&mut Vec::new()).unwrap();
    let [again, reading] = interface.times().unwrap().so_far();
    assert_eq!(again, looking);
    assert!(reading[0] >= length(&modules[0]) && reading[1] > 0 && reading[2] > 0);
}

/// They change no question. With a small stack, antt may reach its limit, but then it does so both ways.
#[test]
fn threads_and_stacks_change_no_yes() {
    let build = with_logic("threads");
    let of_one = build.check(build.over("checked", IS_SMALL), "one").unwrap();
    for threads in [1, 4, 12] {
        let own = format!("threads-{threads}");
        let report = unmarked(build.over("checked", IS_SMALL), &build.place(&own), threads, threads == 4).unwrap();
        assert_eq!(report.interface(), of_one);
        assert!(build.files_in("one") == build.files_in(&own), "{threads}");
    }

    let deep = format!("from Prim.Native.Nat use ℕ, ◌+◌\nabbrev pub deep : ℕ\ndeep = {}1{}\n", "(1 + ".repeat(3000), ")".repeat(3000));
    let with_stack = |project: Project, own: &str, bytes: usize| {
        let folder = build.place(own);
        report_of(move |_| run(project, folder, 2, StackBudget::at_thread_entry(bytes)))
    };
    let mut accepted = Vec::new();
    for size in [2, 3, 4, 8, 16, 64] {
        let (question, places) = taken_apart(&build.over("checked", &deep));
        let today = with_stack(build.over("checked", &deep), &format!("stack-{size}"), size << 20);
        let by_bytes = with_stack(question.project(places).ok().unwrap(), &format!("stack-{size}-bytes"), size << 20);
        assert_eq!(difference(&today, &by_bytes, (&build.place(""), &build.place(""))), None, "{size}");
        accepted.push(today.is_accepted());
    }
    assert!(accepted.is_sorted() && accepted[5], "{accepted:?}");
}

/// A name stands for all that antt read, so it has to change with what is in the step's own folder.
#[test]
fn what_a_steps_own_folder_has_is_part_of_its_question() {
    let build = with_logic("own-folder");
    let own = build.place("own");
    let named = |text: &str| {
        let own = Own::of(&own, &Leaves::Interface(String::new())).unwrap();
        let (question, _) = Question::of(&build.over("checked", text), &own).unwrap();
        (own.to_string(), question.unnamed.is_none().then_some(question.name))
    };
    let both = |text: &str| unmarked(build.over("checked", text), &own, 2, false).unwrap();

    let (state, first) = named(IS_SMALL);
    assert_eq!(state, "nothing");
    assert!(both(IS_SMALL).is_accepted());
    let (state, second) = named(IS_SMALL);
    assert_eq!(state, format!("after {} ", first.unwrap().to_hex()));
    assert!(second.is_some() && second != first);
    // The same process goes on in the folder, and antt finds its own files there.
    assert!(both(IS_SMALL).is_accepted());
    let (state, third) = named(IS_SMALL);
    assert_eq!(state, format!("after {} after {} ", first.unwrap().to_hex(), second.unwrap().to_hex()));
    assert!(third.is_some() && third != second);

    // After a no, nobody can say what is there.
    assert!(!both(IS_BELOW).is_accepted());
    assert_eq!(named(IS_SMALL), ("unknown".to_string(), None));
    assert!(both(IS_SMALL).is_accepted());
    fs::remove_dir_all(&own).unwrap();
    assert_eq!(named(IS_SMALL).0, "nothing");
    fs::create_dir_all(&own).unwrap();
    assert_eq!(named(IS_SMALL), ("nothing".to_string(), first));
    fs::write(own.join("stray"), "something").unwrap();
    assert_eq!(named(IS_SMALL), ("unknown".to_string(), None));
}

/// What a check left there names the folder only until somebody changes it.
#[test]
fn a_folder_that_changed_after_its_last_check_has_no_name() {
    let build = with_logic("changed-own-folder");
    let changes: [(&str, bool, fn(&Path)); 5] = [
        ("fault", true, |own| fs::write(own.join(FAULT), "").unwrap()),
        ("without-files", true, |own| fs::write(own.join("no-module-files"), "").unwrap()),
        ("longer", false, |own| fs::write(own.join("Own.oantt"), "nothing that antt could read").unwrap()),
        ("fewer", false, |own| fs::remove_file(own.join("Last.oantt")).unwrap()),
        ("folder", false, |own| fs::create_dir(own.join("empty")).unwrap()),
    ];
    for (name, is_refused, change) in changes {
        let own = build.place(name);
        let state = || Own::of(&own, &Leaves::Interface(String::new())).unwrap().to_string();
        let asked = || {
            let mut project = build.over("checked", IS_SMALL);
            add_library(&mut project, "Last", IS_SMALL, 3);
            unmarked(project, &own, 2, false).unwrap().is_accepted()
        };
        assert!(asked() && state().starts_with("after "), "{name}");
        change(&own);
        assert_eq!(state(), "unknown", "{name}");
        assert_eq!(asked(), !is_refused, "{name}");
        // Nor does that check give it one.
        assert_eq!(state(), "unknown", "{name}");
    }
}

/// The host says in the folder of a logic what it began. In that of any other check this is a stray file like all others. Such a
/// check can leave other files then, and one that is to leave no files of modules refuses anything but an empty folder.
#[test]
fn what_the_host_began_counts_as_nothing_only_in_the_folder_of_a_logic() {
    let build = with_logic("begun-folder");
    let asked = |own: &str| {
        let own = build.place(own);
        let mut project = build.over("checked", IS_SMALL);
        project.leave_no_files();
        let state = Own::of(&own, &Leaves::of(&project)).unwrap();
        let (question, _) = Question::of(&project, &state).unwrap();
        let name = question.unnamed.is_none().then_some(question.name);
        (name, unmarked(project, &own, 2, false).unwrap().is_accepted())
    };
    let (name, is_accepted) = asked("bare");
    assert!(name.is_some() && is_accepted);

    fs::create_dir_all(build.place("begun")).unwrap();
    fs::write(build.place("begun/begun"), "now").unwrap();
    assert_eq!(asked("begun"), (None, false));
    assert_eq!(Own::of(&build.place("begun"), &Leaves::Cache).unwrap().to_string(), "nothing");

    fs::create_dir_all(build.place("holds-a-folder/empty")).unwrap();
    let state = Own::of(&build.place("holds-a-folder"), &Leaves::Interface(String::new())).unwrap();
    assert_eq!(state.to_string(), "unknown");
}

/// A check refuses a checked folder whose step left no files of modules, though its list and its records are the same.
#[test]
fn a_question_over_a_folder_without_module_files_has_no_name() {
    let build = with_logic("without-files");
    let asked = |own: &str| {
        let (question, _) = taken_apart(&build.over("checked", IS_SMALL));
        let report = unmarked(build.over("checked", IS_SMALL), &build.place(own), 2, own == "after").unwrap();
        (question.unnamed.is_none().then_some(question.name), report)
    };
    let (name, report) = asked("before");
    assert!(name.is_some() && report.is_accepted());
    fs::write(build.place("checked/no-module-files"), "").unwrap();
    let (name, report) = asked("after");
    assert_eq!(name, None);
    assert!(first_error(&report).1.contains("has no module files"));
}

/// A logic that adds to another begins with a copy of that one's checked folder.
#[test]
fn a_folder_that_an_earlier_step_listed_is_named_by_its_list() {
    let build = with_logic("copied");
    copy(&build.place("checked"), &build.place("more"));
    let more = build.place("more");
    let state = || Own::of(&more, &Leaves::Cache).unwrap().to_string();
    let listed = state();
    assert!(listed.starts_with("listed "), "{listed}");
    fs::write(more.join("begun"), "now").unwrap();
    assert_eq!(state(), listed);
    let whole = || {
        let mut project = build.over("checked", IS_SMALL);
        (project.libraries, project.exports, project.caches) = Default::default();
        project.records = Default::default();
        project.check_whole("Logic");
        project
    };
    assert!(unmarked(whole(), &more, 2, true).unwrap().is_accepted());

    for change in ["stray", "Logic.Limit.oantt"] {
        fs::remove_dir_all(&more).unwrap();
        copy(&build.place("checked"), &more);
        fs::write(more.join(change), "something").unwrap();
        assert_eq!(state(), "unknown", "{change}");
    }
}

/// What each mark in a folder says, after the file's name without what makes it the only one of its name.
fn marks_in(folder: &Path) -> Vec<(String, Vec<String>)> {
    let all = folder.read_dir().unwrap().map(|it| it.unwrap().path());
    let mut found = Vec::from_iter(all.filter(|it| !it.ends_with("differs")).map(|it| {
        let name = it.file_name().unwrap().to_str().unwrap();
        let (name, rest) = name.split_once('.').unwrap();
        let (_, ending) = rest.split_at_checked(8).unwrap();
        (format!("{name}{ending}"), fs::read_to_string(&it).unwrap().lines().map(String::from).collect())
    }));
    found.sort();
    found
}

fn line_of<'a>(lines: &'a [String], word: &str) -> &'a str {
    lines.iter().find(|it| it.split(' ').next() == Some(word)).unwrap()
}

/// What is under each name in a line of the form `word name=sum name=sum`.
fn named_in(line: &str) -> BTreeMap<String, String> {
    line.split(' ').skip(1).map(|it| it.split_once('=').unwrap()).map(|(name, sum)| (name.to_string(), sum.to_string())).collect()
}

/// The names under which two such lines differ.
fn differing(one: &str, other: &str) -> Vec<String> {
    let (one, other) = (named_in(one), named_in(other));
    assert!(one.keys().eq(other.keys()));
    one.into_iter().filter(|(name, sum)| other[name] != *sum).map(|it| it.0).collect()
}

/// What the mark of a check that antt accepts says, by the line's first word. `name` has the file's name.
fn told(build: &Build, project: Project, own: &str, threads: usize) -> BTreeMap<String, String> {
    let marks = build.place(&format!("marks-{own}"));
    fs::create_dir(&marks).unwrap();
    assert!(both_ways(project, &build.place(own), threads, Some(&marks), |_| threads == 1).unwrap().is_accepted());
    let [(name, lines)] = marks_in(&marks).try_into().unwrap();
    let lines = lines[2..].iter().map(|it| (it.split(' ').next().unwrap().to_string(), it.clone()));
    lines.chain([("name".to_string(), name)]).collect()
}

/// A kept answer would go to another step with the same question. So nothing in it may hang on where that was asked, on the
/// host's ids, on the threads, or on what the step only hands on.
#[test]
fn the_same_question_gets_the_same_answer_wherever_it_is_asked() {
    let (one, other) = (with_logic("one-answer"), Build::new("other-answer"));
    other.set_limit(1);
    copy(&one.place("checked"), &other.place("checked"));
    let step = |build: &Build, location_id: u32| {
        let mut project = build.over("checked", IS_SMALL);
        add_library(&mut project, "Above", "pub from Own use is_small\n", location_id);
        project
    };
    let mut handing_on = step(&other, 9);
    handing_on.records.0.insert(b"{\"of\":\"Other\"}".to_vec());
    let whole = |build: &Build| {
        let mut project = build.with_logic();
        project.check_whole("Logic");
        project
    };
    let steps = [(step(&one, 4), handing_on), (whole(&one), whole(&other))];
    for (number, (here, there)) in (0..).zip(steps) {
        let own = format!("own-{number}");
        let (here, there) = (told(&one, here, &own, 1), told(&other, there, &own, 6));
        for what in ["name", "sums", "answer"] {
            assert_eq!(here[what], there[what]);
        }
        assert_ne!(here["name"], "none.ended");
        assert_eq!(here.get("opened"), there.get("opened"));
        assert_eq!(here.contains_key("opened"), number == 0);
    }
    // The second of the two first steps did hand on more.
    let interface = |build: &Build, project: Project| build.check(project, "again").unwrap();
    let mut handing_on = step(&other, 9);
    handing_on.records.0.insert(b"{\"of\":\"Other\"}".to_vec());
    assert_ne!(interface(&one, step(&one, 4)), interface(&other, handing_on));
}

/// Each part of an answer shows by itself. What a step only hands on doesn't, and a no has no parts.
#[test]
fn an_answer_is_told_part_by_part() {
    let build = Build::new("part-by-part");
    let told = |change: fn(&mut Accepted, &mut Records, &mut Digest)| {
        let mut accepted = Accepted {
            interface: b"{\"of\":\"Low\"}\n{\"of\":\"Own\"}\n0123".to_vec(),
            computed: vec![b"code".to_vec()],
            described: vec!["it : Type 0".to_string()],
        };
        let (mut others, mut files) = (Records(BTreeSet::from([b"{\"of\":\"Low\"}".to_vec()])), sum(&1));
        change(&mut accepted, &mut others, &mut files);
        said(&Report(Ok(accepted)), &others, &build.place("nowhere"), files)
    };
    let before = told(|_, _, _| {});
    assert_eq!(Vec::from_iter(named_in(&before).into_keys()), ["computed", "described", "files", "interface", "record"]);
    let changes: [(&[&str], fn(&mut Accepted, &mut Records, &mut Digest)); 8] = [
        (&["interface"], |it, _, _| it.interface.push(b'4')),
        (&["computed"], |it, _, _| it.computed[0].push(b'!')),
        (&["computed"], |it, _, _| it.computed.push(Vec::new())),
        (&["described"], |it, _, _| it.described[0].push('!')),
        (&["files"], |_, _, files| *files = sum(&2)),
        // One of the crates below, here and in what the check was given.
        (&[], |it, others, _| {
            it.interface.splice(7..10, *b"Mid");
            others.0 = BTreeSet::from([b"{\"of\":\"Mid\"}".to_vec()]);
        }),
        (&["record"], |it, _, _| _ = it.interface.splice(7..10, *b"Mid")),
        (&["record"], |_, others, _| others.0.clear()),
    ];
    for (number, (parts, change)) in (0..).zip(changes) {
        assert_eq!(differing(&before, &told(change)), parts, "{number}");
    }
    let refused = Report(Err(vec![Error::without_location("no".to_string())]));
    assert_eq!(said(&refused, &Records::default(), &build.place("nowhere"), sum(&1)), "answer no");

    // That of a checked logic lies in its folder, among those of others.
    let own = build.place("own");
    fs::create_dir_all(&own).unwrap();
    let whole = || Report(Ok(Accepted { interface: b"0123".to_vec(), ..Accepted::default() }));
    let mut others = Records::default();
    others.take_from(b"{\"of\":\"Low\"}\n");
    let mut answers = Vec::new();
    for records in ["", "{\"of\":\"Low\"}\n", "{\"of\":\"Low\"}\n{\"of\":\"Own\"}\n"] {
        fs::write(own.join(IN_CACHE), records).unwrap();
        answers.push(said(&whole(), &others, &own, sum(&1)));
    }
    assert_eq!((differing(&answers[0], &answers[1]), differing(&answers[1], &answers[2])), (vec![], vec!["record".to_string()]));
}

/// The sum over a step's folder has each file's place and bytes, but for three files. Two ways that differ in one of those differ.
#[test]
fn all_that_antt_leaves_is_in_the_answer() {
    let build = Build::new("left-behind");
    let mut number = 0;
    let mut left = |one: &[(&str, &str)], other: &[(&str, &str)]| {
        number += 1;
        let folders = [("one", one), ("other", other)].map(|(name, files)| {
            let folder = build.place(&format!("{name}-{number}"));
            for (place, text) in files {
                fs::create_dir_all(folder.join(place).parent().unwrap()).unwrap();
                fs::write(folder.join(place), text).unwrap();
            }
            folder
        });
        answer::compared(&folders[0], &folders[1]).unwrap()
    };
    let (one, other) = (("Logic/Low.oantt", "low"), ("Logic/Own.oantt", "own"));
    let before = left(&[one, other], &[one, other]);
    assert!(before.is_ok());
    let changed: [&[(&str, &str)]; 7] = [
        &[(one.0, "Low"), other],
        &[one, (other.0, "Own")],
        &[("Logic/Lo.oantt", one.1), other],
        &[one, ("Logic/Own2.oantt", other.1)],
        &[(one.0, other.1), (other.0, one.1)],
        &[one],
        &[one, other, ("Empty.oantt", "")],
    ];
    for files in changed {
        let after = left(files, files);
        assert!(after.is_ok() && after != before, "{files:?}");
        assert!(left(&[one, other], files).is_err() && left(files, &[one, other]).is_err(), "{files:?}");
    }
    for place in [IN_CACHE, LIST, "begun"] {
        let apart = (place, "of others");
        assert_eq!(left(&[one, other, apart], &[one, other, apart]), before, "{place}");
        assert_eq!(left(&[one, apart], &[one, (place, "")]), Err(format!("they leave different files {place}")));
        assert_eq!(left(&[one, apart], &[one]), Err(format!("only one of them leaves the file {place}")));
        // That name means something only at the top.
        let below = (&*format!("Logic/{place}"), "its own");
        assert_ne!(left(&[one, other, below], &[one, other, below]), before, "{place}");
    }
}

/// The sum over what was opened only changes with that, and the other sums show what else did.
#[test]
fn a_mark_tells_which_part_of_a_question_is_another() {
    let build = with_logic("told-apart");
    let mut number = 0;
    let mut told_of = |project: Project| {
        number += 1;
        told(&build, project, &format!("own-{number}"), 2)
    };
    let before = told_of(build.over("checked", IS_SMALL));
    let fields = named_in(&before["sums"]);
    assert!(fields.len() == 25 && fields.values().all(|it| it.len() == 16), "{fields:?}");

    // A text and a checked file of which antt has no need.
    let mut more_text = build.over("checked", IS_SMALL);
    let text = |name: &str| fs::read_to_string(build.place("src").join(name)).unwrap() + "\0";
    more_text.hold_folder("Logic", "Lib.antt Limit.antt More.antt", (text("Lib.antt") + &text("Limit.antt") + "\0").as_bytes());
    let after = told_of(more_text);
    assert_eq!((differing(&before["sums"], &after["sums"]), &after["opened"]), (vec!["texts".to_string()], &before["opened"]));
    assert!(after["name"] != before["name"] && after["answer"] == before["answer"]);

    copy(&build.place("checked"), &build.place("longer"));
    fs::write(build.place("longer/Logic.More.oantt"), "more").unwrap();
    let list = fs::read_to_string(build.place("longer").join(LIST)).unwrap();
    let line = format!("{}  Logic.More.oantt\n", antt_text::hash::Sha256::digest(b"more").to_hex());
    fs::write(build.place("longer").join(LIST), list + &line).unwrap();
    let after = told_of(build.over("longer", IS_SMALL));
    assert_eq!((differing(&before["sums"], &after["sums"]), &after["opened"]), (vec!["caches".to_string()], &before["opened"]));
    assert!(after["name"] != before["name"] && after["answer"] == before["answer"]);

    // The same limit, in a text that says more. Its checked file names the text.
    let limit = fs::read_to_string(build.place("src/Limit.antt")).unwrap();
    fs::write(build.place("src/Limit.antt"), format!("-- a limit\n{limit}")).unwrap();
    build.check_logic("again");
    let after = told_of(build.over("again", IS_SMALL));
    assert_eq!(differing(&before["sums"], &after["sums"]), ["caches", "texts"]);
    assert_ne!(after["opened"], before["opened"]);

    // All of the question but the logic is in that sum.
    fs::write(build.place("src/Limit.antt"), limit).unwrap();
    let mut exporting = build.over("checked", IS_SMALL);
    exporting.describe(&path("Own"), "is_small");
    let after = told_of(exporting);
    assert_eq!(differing(&before["sums"], &after["sums"]), ["described"]);
    assert!(after["opened"] != before["opened"] && differing(&before["answer"], &after["answer"]).contains(&"described".to_string()));
    assert_eq!(fields["described"], start_of(sum(&Vec::<(String, String)>::new())));
}

/// tools/ci/both_ways.py counts by these whether each check was compared, so none may look like another.
#[test]
fn a_mark_says_how_a_check_was_answered_and_what_that_took() {
    let build = with_logic("marks");
    let marks = build.place("marks");
    let only_mark = |project: Project, own: &str, first: bool| {
        _ = fs::remove_dir_all(&marks);
        fs::create_dir(&marks).unwrap();
        let report = both_ways(project, &build.place(own), 2, Some(&marks), |_| first).unwrap();
        let [(name, lines)] = marks_in(&marks).try_into().unwrap();
        assert_eq!(lines[0], build.folder(own));
        (report.is_accepted(), name, lines[1..].to_vec())
    };
    let first_words = |lines: &[String]| {
        let words = Vec::from_iter(lines.iter().map(|it| it.split(' ').next().unwrap().to_string()));
        Vec::from_iter(words.into_iter().filter(|it| !it.ends_with("-kb")))
    };
    for (own, text, is_accepted) in [("yes", IS_SMALL, true), ("no", IS_BELOW, false)] {
        let question = taken_apart(&build.over("checked", text)).0;
        for (first, order) in [(false, "both, by the bytes last"), (true, "both, by the bytes first")] {
            let (accepted, name, lines) = only_mark(build.over("checked", text), &format!("{own}-{first}"), first);
            assert_eq!((accepted, name), (is_accepted, format!("{}.ended", question.name.to_hex())));
            assert_eq!((lines[0].as_str(), &lines[2]), (order, &format!("bytes {}", question.bytes.len())));
            let (before, after) =
                (["question-us", "bytes", "sums", "today-us"], ["project-us", "by-bytes-us", "compared", "opened", "answer"]);
            assert_eq!(first_words(&lines[1..]), [&before[..], &after].concat());
            assert_eq!(lines.last().unwrap() == "answer no", !is_accepted);
            let words = Vec::from_iter(line_of(&lines, "compared").split(' '));
            let [_, bytes, "bytes", "of", "a", "checked", "folder", "in", took, "us"] = words[..] else { panic!("{lines:?}") };
            assert!(bytes.parse::<u64>().unwrap() > 0 && took.parse::<u64>().is_ok());
        }
    }

    // No name stands for all that these read. They're compared all the same.
    let (accepted, name, lines) = only_mark(build.over("nowhere", IS_SMALL), "unlisted", false);
    assert_eq!((accepted, name.as_str()), (true, "none.ended"));
    assert!(lines[0] == "both, by the bytes last" && lines[1].starts_with("unnamed the files of a checked folder: "), "{lines:?}");

    // And these aren't.
    let mut assuming = build.over("checked", IS_SMALL);
    assuming.accept_axiom("Prim.Axiom.lem");
    let expected = ["today", "why it may rest on an axiom"].map(String::from).to_vec();
    assert_eq!(only_mark(assuming, "assuming", false), (true, "none.ended".to_string(), expected));

    // Only the usual way waits for whoever looks for damage, and it says so itself. So there is nothing to compare.
    let low = interface_of(&build, IS_SMALL, "low");
    for first in [false, true] {
        let (accepted, name, lines) = only_mark(over_stored(&build, &low, 1), &format!("damaged-{first}"), first);
        assert!(!accepted && name != "none.ended");
        assert_eq!(lines.last(), Some(&"uncompared an interface is damaged".to_string()));
    }

    // Nor can files be compared that can't be read.
    fs::remove_dir_all(&marks).unwrap();
    fs::create_dir(&marks).unwrap();
    let disturbed = |_: &Question| {
        std::os::unix::fs::symlink("/dev/null", second_folder(&build, "odd").join("device")).unwrap();
        false
    };
    assert!(both_ways(build.over("checked", IS_SMALL), &build.place("odd"), 2, Some(&marks), disturbed).unwrap().is_accepted());
    let [(_, lines)] = marks_in(&marks).try_into().unwrap();
    assert!(lines.last().unwrap().starts_with(&format!("uncompared can't compare {}", build.folder("odd"))), "{lines:?}");

    // A step that can't say how it was answered doesn't end well.
    fs::remove_dir_all(&marks).unwrap();
    for name in ["checked", "nowhere"] {
        let why = both_ways(build.over(name, IS_SMALL), &build.place("markless"), 2, Some(&marks), |_| false);
        assert!(why.err().unwrap().starts_with("can't leave a mark: "));
    }
}

/// The mark names what differs, and both outputs are beside it, since Bazel deletes those of a step that fails.
#[test]
fn a_mark_says_that_the_two_ways_differ() {
    let build = with_logic("faults");
    for (case, first, text) in [("last", false, IS_SMALL), ("first", true, IS_SMALL), ("refused", true, IS_BELOW)] {
        let (own, marks) = (format!("own-{case}"), build.place(&format!("marks-{case}")));
        fs::create_dir(&marks).unwrap();
        // Something writes beside antt, but only in the second folder.
        let disturbed = |_: &Question| {
            fs::write(second_folder(&build, &own).join("stray"), "").unwrap();
            first
        };
        let why = both_ways(build.over("checked", text), &build.place(&own), 2, Some(&marks), disturbed).err().unwrap();
        let (why, kept) = why.strip_suffix(')').unwrap().split_once(" (see ").unwrap();
        assert!(why.ends_with("differently: only one of them leaves the file stray"), "{why}");
        let [(name, lines)] = marks_in(&marks).try_into().unwrap();
        assert!(name.ends_with(".ended"));
        assert_eq!(lines.last(), Some(&format!("fault {why}")));
        // Its numbers are there too, and the step's own folder stays as it is.
        assert!(lines.iter().any(|it| it.starts_with("by-bytes-us ")) && lines[0] == build.folder(&own));

        let kept = Path::new(kept);
        assert_eq!(kept.parent().unwrap(), marks.join("differs"));
        assert!(kept.file_name().unwrap().to_str().unwrap().starts_with(name.strip_suffix(".ended").unwrap()));
        let files = |way: &str| build.files_in(kept.join(way).strip_prefix(build.place("")).unwrap().to_str().unwrap());
        let (usual, by_bytes) = (files("usual"), files("by-bytes"));
        let names = |of: &BTreeMap<PathBuf, Vec<u8>>| Vec::from_iter(of.keys().filter(|it| !it.starts_with("files")).cloned());
        let own = build.files_in(&own);
        assert!(own.iter().all(|(place, bytes)| usual[&Path::new("files").join(place)] == *bytes));
        if text == IS_SMALL {
            assert_eq!(names(&usual), ["computed", "described", "interface"].map(PathBuf::from));
            assert_eq!(usual.len(), own.len() + 3);
            assert_eq!(usual[Path::new("interface")], build.check(build.over("checked", text), &format!("again-{case}")).unwrap());
        } else {
            assert_eq!(names(&usual), ["errors"].map(PathBuf::from));
            assert!(String::from_utf8_lossy(&usual[Path::new("errors")]).contains("omega"));
        }
        assert_eq!(by_bytes.len(), usual.len() + 1);
        assert!(by_bytes.contains_key(Path::new("files/stray")));
    }
}

/// One fault of ours could fill the disk, and take every other result with it.
#[test]
fn only_a_few_of_those_that_differ_are_kept_and_all_are_told() {
    let build = with_logic("many-faults");
    let marks = build.place("marks");
    fs::create_dir(&marks).unwrap();
    let changed = || {
        let mut project = build.over("checked", IS_SMALL);
        project.caches = vec![build.place("other")];
        project
    };
    copy(&build.place("checked"), &build.place("other"));
    fs::write(build.place("other").join("Logic.Limit.oantt"), "nothing").unwrap();
    let mut places = Vec::new();
    for number in 0..5 {
        let own = build.place(&format!("own-{number}"));
        let why = both_ways(changed(), &own, 2, Some(&marks), |_| number % 2 == 0).err().unwrap();
        let place = why.strip_suffix(')').unwrap().split_once(" (see ").unwrap().1.to_string();
        places.push(Path::new(&place).starts_with(marks.join("differs")));
    }
    assert_eq!(places, [true, true, true, false, false]);
    assert_eq!(marks_in(&marks).iter().filter(|it| it.1.last().unwrap().starts_with("fault antt answers")).count(), 5);

    // Without a place, the mark says why, and the fault stays what it is.
    let closed = build.place("closed");
    fs::create_dir(&closed).unwrap();
    fs::write(closed.join("differs"), "a file").unwrap();
    let why = both_ways(changed(), &build.place("last"), 2, Some(&closed), |_| false).err().unwrap();
    assert!(why.contains("differently: ") && why.contains("last.by-bytes-"), "{why}");
    let [(_, lines)] = marks_in(&closed).try_into().unwrap();
    assert!(lines.last().unwrap().starts_with("unkept "), "{lines:?}");
}

/// Nobody can say more of a process that was stopped.
#[test]
fn a_mark_is_there_before_the_answer_and_beside_others_of_its_name() {
    let build = Build::new("two-marks");
    let marks = build.place("marks");
    fs::create_dir(&marks).unwrap();
    let begin = |line: &str| Mark::begin(Some(&marks), None, &[line.to_string()]).unwrap();
    let (stopped, ended) = (begin("one"), begin("two"));
    let lines = |of: &[&str]| Vec::from_iter(of.iter().map(|it| it.to_string()));
    assert_eq!(marks_in(&marks), [("none".to_string(), lines(&["one"])), ("none".to_string(), lines(&["two"]))]);
    ended.end(&["three\nand four".to_string()]).unwrap();
    drop(stopped);
    assert_eq!(marks_in(&marks), [("none".to_string(), lines(&["one"])), ("none.ended".to_string(), lines(&["two", "three and four"]))]);
}
