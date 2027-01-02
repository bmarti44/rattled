// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Changes each field alone, from a project down to a level, and shows what that does to a question. The writer and the sum name
//! every field, or they wouldn't compile. This shows that both also heed it.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::collections::HashSet;
use std::fs;
use std::hash::Hash;
use std::sync::Arc;

use antt_elab::artifact::kernel_id;
use antt_text::checksum::Xxh64;

use crate::check::filed;
use crate::check::hashed::Texts;
use crate::check::question::FORMAT;
use crate::check::question::Places;
use crate::check::question::Question;
use crate::check::question::bytes::AsBytes;
use crate::check::question::bytes::Reader;
use crate::check::question::bytes::Writer;
use crate::check::question::fixed::Fixed;
use crate::check::question::folder::list;
use crate::check::question::own::Own;
use crate::check::question::sum::sum;
use crate::check::question::tests::Build;
use crate::check::question::tests::path;
use crate::check::question::variable;
use crate::floors::Floor;
use crate::floors::Floors;
use crate::floors::TypedBy;
use crate::handles::Handles;
use crate::import_line;
use crate::import_line::Brings;
use crate::import_line::Line;
use crate::imports::Imports;
use crate::interface::Part;
use crate::interface::encode_interface;
use crate::levels::Level;
use crate::levels::Levels;
use crate::levels::Parameter;
use crate::levels::Signature;
use crate::library::File;
use crate::library::Files;
use crate::library::Source;
use crate::module::Module;
use crate::packed::Packed;
use crate::pieces::homes::Homes;
use crate::pieces::homes::Listed;
use crate::project::Project;
use crate::records::IN_CACHE;
use crate::records::Records;
use crate::records::records_length;
use crate::term::Fields;
use crate::term::Snippet;
use crate::term::Term;

/// With what it changes.
type Change<T> = (&'static str, fn(&mut T));

fn written(value: &impl AsBytes) -> (Vec<u8>, Vec<u32>) {
    let mut to = Writer::default();
    value.write(&mut to);
    (to.bytes, to.location_ids)
}

/// Nothing if some of the bytes are left.
fn read<T: AsBytes>(bytes: &[u8]) -> Option<T> {
    let mut from = Reader::new(bytes, Vec::new());
    T::read(&mut from).filter(|_| from.rest.is_empty())
}

/// Each change shows in the bytes and in the sum, and the value that is read has both again. Bytes that are cut short say nothing.
fn each_counts<T: AsBytes + Hash>(value: impl Fn() -> T, changes: &[Change<T>]) {
    let (mut all, mut sums) = (BTreeSet::new(), BTreeSet::new());
    let unchanged: Change<T> = ("nothing", |_| {});
    for (what, change) in [&unchanged].into_iter().chain(changes) {
        let mut value = value();
        change(&mut value);
        let (bytes, _) = written(&value);
        assert!(all.insert(bytes.clone()) && sums.insert(sum(&value)), "{what}");

        let again = read::<T>(&bytes).unwrap();
        assert_eq!((sum(&again), written(&again).0), (sum(&value), bytes.clone()), "{what}");
        assert!((0..bytes.len()).all(|end| read::<T>(&bytes[..end]).is_none()), "{what}");
    }
}

const SNIPPET: u32 = 70;
const IMPORT: u32 = 71;

fn level() -> Level {
    let mut level = Level::number(5);
    level.raise_to_logic(1);
    level.raise_to_further(3, 2);
    level
}

fn parameter() -> Parameter {
    Parameter { name: "m".to_string(), key: 7, least: level() }
}

fn signature() -> Signature {
    Signature { further: vec![parameter()], least: level(), ..Signature::default() }
}

fn floor() -> Floor {
    Floor { keys: vec![7], least: level(), numbers: BTreeMap::from([(0, "m".to_string())]), takes_no_level: false }
}

fn snippet() -> Snippet {
    Snippet { text: "here m".to_string(), column: 4, location_id: SNIPPET, level: "m".to_string() }
}

fn line() -> Line {
    Line {
        from: path("Low"),
        levels: vec![import_line::Level { constant: 1, above: BTreeMap::from([("m".to_string(), 2)]) }],
        terms: Some(snippet()),
        words: BTreeSet::from(["m".to_string()]),
        generics: vec!["m".to_string()],
        brings: Brings::Items(vec![("item".to_string(), "other".to_string())]),
    }
}

fn imports() -> Imports {
    Imports { written: BTreeMap::from([(IMPORT, line())]), served: BTreeMap::from([(SNIPPET, vec![IMPORT])]) }
}

fn typed_by() -> TypedBy {
    TypedBy { written: path("Own"), generated: path("Low"), suffix: "-type".to_string() }
}

fn records() -> Records {
    Records(BTreeSet::from([b"{}".to_vec()]))
}

#[test]
fn each_field_of_a_level_a_floor_and_an_import_counts() {
    each_counts(
        level,
        &[
            ("is_blank", |it| it.is_blank = true),
            ("constant", |it| it.constant += 1),
            ("above_logic", |it| it.above_logic = None),
            ("above_further", |it| it.above_further.clear()),
        ],
    );
    each_counts(
        parameter,
        &[
            ("name", |it| it.name.push('n')),
            ("key", |it| it.key += 1),
            ("least", |it| it.least = Level::blank()),
        ],
    );
    each_counts(
        signature,
        &[
            ("further", |it| it.further.clear()),
            ("least", |it| it.least = Level::blank()),
            ("is_optional", |it| it.is_optional = true),
            ("may_be_empty", |it| it.may_be_empty = true),
            ("has_no_level", |it| it.has_no_level = true),
            ("has_no_instance", |it| it.has_no_instance = true),
        ],
    );
    each_counts(
        floor,
        &[
            ("keys", |it| it.keys.push(8)),
            ("least", |it| it.least = Level::blank()),
            ("numbers", |it| it.numbers.clear()),
            ("takes_no_level", |it| it.takes_no_level = true),
        ],
    );
    each_counts(
        snippet,
        &[
            ("text", |it| it.text.push(' ')),
            ("column", |it| it.column += 1),
            ("location_id", |it| it.location_id += 1),
            ("level", |it| it.level.clear()),
        ],
    );
    each_counts(
        line,
        &[
            ("from", |it| it.from.push("Part")),
            ("levels", |it| it.levels.clear()),
            ("a level's constant", |it| it.levels[0].constant += 1),
            ("what a level is above", |it| it.levels[0].above.clear()),
            ("terms", |it| it.terms = None),
            ("words", |it| it.words.clear()),
            ("generics", |it| it.generics.clear()),
            ("no item", |it| it.brings = Brings::Items(Vec::new())),
            ("the module", |it| it.brings = Brings::Module("Low".to_string())),
            ("nothing", |it| it.brings = Brings::Nothing),
        ],
    );
    each_counts(imports, &[("written", |it| it.written.clear()), ("served", |it| it.served.clear())]);
    each_counts(
        typed_by,
        &[
            ("written", |it| it.written.push("Part")),
            ("generated", |it| it.generated.push("Part")),
            ("suffix", |it| it.suffix.clear()),
        ],
    );
    each_counts(records, &[("all", |it| it.0.clear())]);
}

/// One of each form, in the order of their numbers.
fn terms() -> Vec<Term> {
    let name = || "name".to_string();
    let (a, b) = (|| Box::new(Term::Local(1)), || Box::new(Term::Variable("b".to_string())));
    let fields = || Fields(vec![("a".to_string(), *a()), ("b".to_string(), *b())]);
    vec![
        Term::Global(path("Low.Part"), name()),
        Term::GlobalAt(path("Low.Part"), name(), Levels(vec![level(), Level::blank()])),
        Term::Local(4),
        Term::Innermost(4),
        Term::Variable(name()),
        Term::Number(u128::MAX - 1),
        Term::Apply(a(), b()),
        Term::Lambda(name(), a()),
        Term::Pi(name(), a(), b()),
        Term::Let(name(), a(), b()),
        Term::LetInstance(a(), b()),
        Term::RecordType(fields()),
        Term::Telescope(fields()),
        Term::Record(fields()),
        Term::Project(a(), name()),
        Term::Pair(a(), b()),
        Term::OrElse(a(), b()),
        Term::Snippet(snippet()),
        Term::Tactic(name(), fields()),
        Term::Cases(path("Low"), fields()),
        Term::Universe(4),
        Term::UniverseAboveLevel(4),
        Term::UniverseAt(level()),
        Term::LevelNumber(level()),
        Term::InstancePi(name(), a(), b()),
        Term::Opened(a()),
        Term::Data(fields()),
        Term::Declared(fields()),
        Term::UniverseOfBody,
        Term::OwnUniverse,
        Term::UniverseAboveBothLevels,
        Term::Missing,
    ]
}

#[test]
fn each_form_of_a_term_is_read_as_it_was_written() {
    let count = terms().len() as u8;
    for (number, term) in (0..).zip(terms()) {
        let (bytes, _) = written(&term);
        assert_eq!(bytes[0], number);
        assert!(read::<Term>(&bytes).unwrap() == term, "{number}");
        assert!((0..bytes.len()).all(|end| read::<Term>(&bytes[..end]).is_none()), "{number}");
    }
    assert!((count..=u8::MAX).all(|number| Term::read(&mut Reader::new(&[number; 99], Vec::new())).is_none()));
}

#[test]
fn a_term_keeps_each_place_however_many_nodes_it_has() {
    for count in [0, 1, 0x100, 0x101, 0x1_0000, 0x1_0001] {
        let nodes = (0..count).map(|it| Arc::new(Term::Local(it))).collect();
        let term = Packed::new(nodes, &Vec::from_iter((0..count as u32).rev().chain(0..count as u32)));
        let again = read::<Packed>(&written(&term).0).unwrap();
        assert!(again.nodes_and_order() == term.nodes_and_order(), "{count}");
    }

    let (mut bytes, _) = written(&Packed::new(vec![Arc::new(Term::Missing)], &[0]));
    assert!(read::<Packed>(&bytes).is_some());
    *bytes.last_mut().unwrap() = 1;
    assert!(read::<Packed>(&bytes).is_none(), "there is no second node");
}

/// It has something in each field.
fn module() -> Module {
    let mut module = Module {
        floor: 2,
        has_no_line: true,
        below: BTreeMap::from([("Low".to_string(), vec!["item".to_string()])]),
        direct: BTreeMap::from([((path("Low"), "item".to_string()), "Low-1".to_string())]),
        cited_floors: BTreeMap::from([((path("Low"), "item".to_string()), floor())]),
        authors: BTreeSet::from([path("Written")]),
        folders: BTreeSet::from([path("Logic")]),
        small: BTreeSet::from([path("Low")]),
        passed_on_with_no_level: BTreeSet::from(["item".to_string()]),
        ..Module::default()
    };
    module.take_level();
    module.take_instance(path("Low"), "Setting");
    module.open(path("Low"));
    module.use_module(path("Low"));
    module.pass_on(path("Low"), "item");
    module.unfold(path("Low"), "item");
    module.withhold(SNIPPET, "hidden");
    module.set_signature(signature());
    for name in ["first", "second"] {
        let low = Term::global(path("Low"), "item");
        let numbered = Term::apply(low, Term::LevelNumber(level()));
        module.define(name, numbered, Term::Snippet(snippet()), true, 3);
        module.definitions.last_mut().unwrap().numbers.insert(0, "m".to_string());
    }
    module.import_line(SNIPPET, "from Low use item", "m", IMPORT);
    module
}

const MODULE: &[Change<Module>] = &[
    ("path", |it| it.path.push("Part")),
    ("has_level", |it| it.has_level = false),
    ("instance", |it| it.instance = None),
    ("floor", |it| it.floor += 1),
    ("has_no_line", |it| it.has_no_line = false),
    ("below", |it| it.below.clear()),
    ("direct", |it| it.direct.clear()),
    ("cited_floors", |it| it.cited_floors.clear()),
    ("greater_number", |it| it.greater_number = None),
    ("authors", |it| it.authors.clear()),
    ("folders", |it| it.folders.clear()),
    ("small", |it| it.small.clear()),
    ("signature", |it| it.signature = Signature::default()),
    ("imports", |it| _ = it.imports.pop_first()),
    ("opened", |it| it.opened.clear()),
    ("used", |it| it.used.clear()),
    ("passed_on", |it| it.passed_on.clear()),
    ("passed_on_with_no_level", |it| it.passed_on_with_no_level.clear()),
    ("unfolded", |it| it.unfolded.clear()),
    ("withheld", |it| it.withheld.clear()),
    ("the snippet that a name is withheld from", |it| {
        let withheld = std::mem::take(&mut it.withheld);
        it.withheld = withheld.into_iter().map(|(id, name)| (id + 1, name)).collect();
    }),
    ("authors_imports", |it| it.authors_imports = Arc::default()),
    ("the snippet that an import serves", |it| {
        let served = &mut Arc::make_mut(&mut it.authors_imports).served;
        *served = std::mem::take(served).into_iter().map(|(id, all)| (id + 1, all)).collect();
    }),
    ("definitions", |it| _ = it.definitions.pop()),
    ("their order", |it| it.definitions.swap(0, 1)),
    ("has_wrong_parts", |it| it.has_wrong_parts = true),
    // Those of a definition.
    ("name", |it| it.definitions[0].name.push('s')),
    ("ty", |it| it.definitions[0].ty = Packed::new(vec![Arc::new(Term::Universe(0))], &[0])),
    ("body", |it| it.definitions[0].body = Packed::new(vec![Arc::new(Term::Universe(0))], &[0])),
    ("opaque", |it| it.definitions[0].opaque = false),
    ("location_id", |it| it.definitions[0].location_id += 1),
    ("a definition's signature", |it| it.definitions[0].signature = Signature::default()),
    ("numbered", |it| it.definitions[0].numbered.clear()),
    ("names_levels", |it| it.definitions[0].names_levels = false),
    ("numbers", |it| it.definitions[0].numbers.clear()),
    ("cited", |it| it.definitions[0].cited = Box::default()),
    ("snippets", |it| it.definitions[0].snippets.clear()),
    ("the place of a snippet", |it| _ = it.definitions[0].body.relocate_snippets(|id| id + 1)),
    ("the places of two nodes", |it| {
        let ty = &mut it.definitions[0].ty;
        let (nodes, mut order) = ty.nodes_and_order();
        let nodes = nodes.to_vec();
        order.swap(1, 2);
        *ty = Packed::new(nodes, &order);
    }),
];

/// An interface of one library.
fn interface(library: &str, part: &str, item: &str, home: &str) -> Vec<u8> {
    let parts = BTreeMap::from([(library.to_string(), Part::Written(part.as_bytes().to_vec()))]);
    let floors = Floors::decode(&format!("2 1 7 2 m {item} {library}\n")).unwrap();
    let mut homes = Homes::default();
    homes.insert(library, Listed::new(library, &[(home.to_string(), "item".to_string(), true)], &HashSet::new()));
    encode_interface(parts, (&floors, &homes.encode(|_| true)), |_| b"{\"of\":\"Low\"}\n".to_vec())
}

fn put_first(project: &mut Project, interface: &[u8]) {
    let mut other = Project::default();
    other.add_interface(interface);
    project.interfaces[0].0 = other.interfaces.remove(0).0;
}

/// Changes the homes in one place.
fn edit_homes(project: &mut Project, old: &str, new: &str) {
    let text = project.homes.encode(|_| true);
    assert_eq!(text.matches(old).count(), 1, "{text:?}");
    project.homes = Homes::decode(&text.replace(old, new)).unwrap();
}

/// It has something in each field.
fn project(build: &Build) -> Project {
    let mut project = Project::default();
    project.add_folder("Logic", "/somewhere/logic");
    project.hold_folder("Logic", "Child.antt Lib.antt", b"child\0text\0");
    project.check_whole("Logic");
    project.add_cache(&build.folder("checked"));
    project.add_interface(&interface("Low", "part", "item", "Home"));
    project.add_interface(&interface("Beside", "part", "item", "Home"));
    project.redirect(path("Low"), path("Low.New"));
    project.number_greater_level_by(path("Low"), "greater");
    project.type_by(path("Written"), path("Low"), "-type");
    project.add_module(&path("Own"), module());
    let mut files = Files::default();
    files.add("Lib.antt", "text", 5);
    files.add("../lemmas/More.antt", "lemma", 6);
    project.add_files(&path("Written"), files);
    project.export(&path("Own"));
    project.hold_back(&path("Low"), &path("item"));
    project.report_alone(&path("Own"));
    project.mark_indirect(&path("Low"));
    project.compute(&path("Own"), "first");
    project.describe(&path("Own"), "second");
    project.shared.insert("Low".to_string());
    project.passed_on.insert("Low".to_string());
    project.stand_in_tables.push(b"table".to_vec());
    assert_eq!(project.problems, Vec::<String>::new());
    project
}

fn own_module(project: &mut Project) -> &mut Module {
    let mut modules = project.libraries.iter_mut().filter_map(|it| match &mut it.source {
        Source::Module(module) => Some(module),
        _ => None,
    });
    modules.next().unwrap()
}

fn files(project: &mut Project) -> &mut BTreeMap<String, Vec<File>> {
    let mut files = project.libraries.iter_mut().filter_map(|it| match &mut it.source {
        Source::Files(Files(files)) => Some(files),
        _ => None,
    });
    files.next().unwrap()
}

fn file(project: &mut Project) -> &mut File {
    &mut files(project).get_mut("").unwrap()[0]
}

/// The table of what a question has. Each change has the field of the project in which the sums then differ, or nothing if the
/// question stays the same.
const PROJECT: &[(Option<&str>, &str, fn(&mut Project))] = &[
    (Some("folders"), "a folder's library", |it| it.folders[0].0.push('s')),
    (None, "where a folder is", |it| it.folders[0].1 = "/elsewhere".into()),
    (Some("texts"), "a text in a folder", |it| it.hold_folder("Logic", "Child.antt Lib.antt", b"child\0test\0")),
    (Some("texts"), "a file's name", |it| it.hold_folder("Logic", "Other.antt Lib.antt", b"child\0text\0")),
    (Some("texts"), "a new file", |it| it.hold_folder("Logic", "Child.antt Lib.antt More.antt", b"child\0text\0\0")),
    (Some("whole"), "what is checked whole", |it| _ = it.whole.pop()),
    (None, "where a checked folder is", |it| it.caches[0].set_file_name("copy")),
    (Some("caches"), "a checked folder", |it| it.caches[0].set_file_name("other")),
    (Some("caches"), "whether it has a list", |it| it.caches[0].set_file_name("unlisted")),
    (Some("caches"), "a checked folder less", |it| _ = it.caches.pop()),
    (Some("interfaces"), "the interfaces' order", |it| it.interfaces.swap(0, 1)),
    (Some("interfaces"), "whether one is passed on", |it| it.interfaces[0].1 = true),
    (Some("interfaces"), "an interface less", |it| _ = it.interfaces.pop()),
    (Some("interfaces"), "a part", |it| put_first(it, &interface("Low", "port", "item", "Home"))),
    (Some("interfaces"), "a floor in an interface", |it| put_first(it, &interface("Low", "part", "other", "Home"))),
    (Some("interfaces"), "a home in an interface", |it| put_first(it, &interface("Low", "part", "item", "Away"))),
    (Some("shared"), "what is shared", |it| it.shared.clear()),
    (Some("passed_on"), "what is passed on", |it| it.passed_on.clear()),
    (None, "the records below", |it| _ = it.records.0.pop_first()),
    (Some("libraries"), "a text", |it| file(it).text.push('s')),
    (Some("libraries"), "whether a file is a lemma's", |it| file(it).is_lemma = true),
    (Some("libraries"), "a file less", |it| _ = files(it).pop_last()),
    (None, "a file's location id", |it| file(it).location_id += 1),
    (Some("libraries"), "a library's name", |it| it.libraries[0].name.push('s')),
    (Some("libraries"), "the libraries' order", |it| it.libraries.swap(0, 1)),
    (Some("libraries"), "a library less", |it| _ = it.libraries.pop()),
    (Some("exports"), "what is exported", |it| _ = it.exports.insert("Written".to_string())),
    (Some("held_back"), "what is held back", |it| it.held_back.clear()),
    (Some("held_back"), "what is let through", |it| it.held_back.values_mut().for_each(|it| it.clear())),
    (Some("reported_alone"), "what is reported alone", |it| it.reported_alone.clear()),
    (Some("indirect"), "what no author may name", |it| it.indirect.clear()),
    (Some("computed"), "what is computed", |it| it.computed.clear()),
    (Some("described"), "what is described", |it| it.described.clear()),
    (None, "the host's location ids", |it| it.handles = Handles::default()),
    (Some("redirects"), "a redirect", |it| it.redirects.clear()),
    (Some("floors"), "the floors", |it| it.floors = Floors::default()),
    (Some("homes"), "the homes", |it| it.homes = Homes::default()),
    (Some("homes"), "a module's homes less", |it| _ = it.homes.0.pop_last()),
    (Some("homes"), "whose homes they are", |it| edit_homes(it, "\u{1}Low ", "\u{1}Lower ")),
    (Some("homes"), "an item's home", |it| edit_homes(it, "\u{1}Low Home\n", "\u{1}Low Away\n")),
    (Some("homes"), "what an item's home says of it", |it| edit_homes(it, "\u{1}Low Home\nitem 0 1\n", "\u{1}Low Home\nitem 0 2\n")),
    (Some("homes"), "antt's own table of homes", |it| edit_homes(it, "\titem\tLow\t", "\titem\tLaw\t")),
    (Some("stand_in_tables"), "a table", |it| it.stand_in_tables.clear()),
    (Some("typed_by"), "what types an item", |it| it.typed_by.clear()),
    (Some("greater_number"), "the greater number", |it| it.greater_number = None),
    (Some("has_few_mounts"), "whether it has few mounts", |it| it.has_few_mounts = true),
    (Some("leaves_no_files"), "whether it leaves no files", |it| it.leaves_no_files = true),
];

/// The folder `checked` with a list, a copy of it, one that has another record, and one with no list.
fn with_checked_folders(test: &str) -> Build {
    let build = Build::new(test);
    for name in ["checked", "copy", "other", "unlisted"] {
        let folder = build.place(name);
        fs::create_dir_all(&folder).unwrap();
        let record = if name == "other" { "{\"of\":\"Other\"}\n" } else { "{\"of\":\"Logic\"}\n" };
        fs::write(folder.join(IN_CACHE), record).unwrap();
        fs::write(folder.join(filed::LIST), "Logic\n.\n").unwrap();
        if name != "unlisted" {
            list(&folder).unwrap();
        }
    }
    build
}

fn taken_apart(project: &Project) -> (Question, Places) {
    Question::of(project, &Own::Nothing).unwrap()
}

/// `field` is where the two sums have to differ.
fn is_another(question: Question, changed: &Project, field: &str, what: &str) {
    let (other, places) = taken_apart(changed);
    assert!(question.name != other.name, "{what}");
    // A writer that lost just this would be found out.
    let lost = Question { bytes: other.bytes, ..question };
    let expected = format!("the bytes of a question lack some of the project's `{field}`");
    assert_eq!(lost.project(places).err(), Some(expected), "{what}");
}

#[test]
fn each_field_of_a_project_makes_another_question_or_is_listed_as_none_of_its() {
    let build = with_checked_folders("fields");
    for (field, what, change) in PROJECT {
        let (question, places) = taken_apart(&project(&build));
        assert_eq!((&question.unnamed, question.project(places).err()), (&None, None));

        let mut changed = project(&build);
        change(&mut changed);
        if let Some(field) = field {
            is_another(question, &changed, field, what);
            continue;
        }
        let (other, places) = taken_apart(&changed);
        assert!((question.name, &question.bytes) == (other.name, &other.bytes), "{what}");
        assert_eq!(question.project(places).err(), None, "{what}");
    }

    // A check that leaves nothing links a build, and goes by its records.
    let linking = |records: &[u8]| {
        let mut project = project(&build);
        (project.exports, project.whole) = (BTreeSet::new(), Vec::new());
        project.records.take_from(records);
        project
    };
    is_another(taken_apart(&linking(b"")).0, &linking(b"{\"of\":\"More\"}\n"), "records", "the records that link a build");
}

#[test]
fn each_field_of_a_module_makes_another_question() {
    let build = with_checked_folders("module");
    for (what, change) in MODULE {
        let mut changed = project(&build);
        change(own_module(&mut changed));
        is_another(taken_apart(&project(&build)).0, &changed, "libraries", what);
    }
}

/// The check itself sets these fields. The writer leaves them out, so a project that has something there already is refused.
#[test]
fn what_only_a_check_sets_is_not_set_before() {
    let build = with_checked_folders("early");
    let changes: [fn(&mut Project); 3] = [
        |it| it.libraries[0].roots = Arc::new(BTreeMap::from([("Own".to_string(), BTreeSet::new())])),
        |it| it.libraries[0].sum_of_roots = crate::module::Sum::of(&1),
        |it| _ = it.libraries[0].sees.insert("Low".to_string()),
    ];
    for change in changes {
        let mut project = project(&build);
        change(&mut project);
        let (question, places) = taken_apart(&project);
        let why = question.project(places).err().unwrap();
        assert!(why.ends_with("lack some of the project's `libraries`"), "{why}");
    }
}

/// The bytes have only the sums of these values.
#[test]
fn a_value_that_does_not_fit_its_sum_is_refused() {
    fn others() -> Arc<Fixed<Texts>> {
        Arc::new(Texts::new("Logic", "Child.antt Lib.antt", b"child\0test\0").unwrap().into())
    }
    let build = with_checked_folders("values");
    let changes: [(&str, fn(&mut Places)); 4] = [
        ("lack some of the project's `texts`", |it| it.texts[0] = others()),
        ("can't be read", |it| it.texts.clear()),
        ("lack some of the project's `homes`", |it| it.homes.swap(0, 1)),
        ("can't be read", |it| _ = it.homes.pop()),
    ];
    for (expected, change) in changes {
        let (question, mut places) = taken_apart(&project(&build));
        change(&mut places);
        assert_eq!(question.project(places).err(), Some(format!("the bytes of a question {expected}")));
    }
}

/// An interface with another home. It still states its hash from before, and its checksum is right.
fn with_another_home(interface: &[u8]) -> Vec<u8> {
    let mut all = interface.to_vec();
    let home = b"\x01Low Home\n";
    let at = all.windows(home.len()).position(|it| it == home).unwrap();
    all[at..at + home.len()].copy_from_slice(b"\x01Low Away\n");

    let (sum, rest) = all[records_length(interface)..].split_at_mut(16);
    let length = usize::from_str_radix(str::from_utf8(&rest[..16]).unwrap(), 16).unwrap();
    let mut right = Xxh64::new();
    [&rest[..16 + length], &rest[rest.len() - 32..]].iter().for_each(|it| right.update(it));
    sum.copy_from_slice(format!("{:016x}", right.finish()).as_bytes());
    all
}

/// Nobody has compared that hash with the interface.
#[test]
fn homes_go_by_what_was_read_and_not_by_the_hash_that_their_interface_states() {
    let over = |interface: &[u8]| {
        let mut project = Project::default();
        project.add_interface(interface);
        assert_eq!(project.problems, Vec::<String>::new());
        project
    };
    let interface = interface("Low", "part", "item", "Home");
    let (one, other) = (over(&interface), over(&with_another_home(&interface)));
    let [hash, others] = [&one, &other].map(|it| it.interfaces[0].0.stated_hash());
    assert!(hash == others);
    is_another(taken_apart(&one).0, &other, "homes", "another home behind the same hash");
}

/// A question that had anything of its process in it, like an address, would seldom find its answer.
#[test]
fn a_question_is_the_same_in_each_process_and_on_each_machine() {
    let question = taken_apart(&project(&with_checked_folders("one-form"))).0;
    let after_antts_id = size_of_val(&FORMAT) + size_of::<u64>() + kernel_id().len();
    let found = sum(&(&question.bytes[after_antts_id..], question.sums.whole())).to_hex();
    assert_eq!(
        (FORMAT, &*found),
        (1, "fc2591d715f92beb7c89b1cfdfef7f405a135846cc70b65fd96a408494398e90"),
        "did the bytes or the sums change their form? Then raise FORMAT"
    );

    let homes = |libraries: [&str; 2]| {
        let mut project = Project::default();
        libraries.iter().for_each(|it| project.add_interface(&interface(it, "part", "item", "Home")));
        sum(&project.homes.0)
    };
    assert!(homes(["Low", "Beside"]) == homes(["Beside", "Low"]));
}

#[test]
fn a_new_project_shares_what_the_old_one_shared() {
    let build = with_checked_folders("shares");
    let (question, places) = taken_apart(&project(&build));
    let mut project = question.project(places).ok().unwrap();
    let [first, second] = &own_module(&mut project).definitions[..] else { panic!("it has two") };
    let (one, other) = (first.ty.nodes_and_order().0, second.ty.nodes_and_order().0);
    assert!(one.len() == other.len() && one.iter().zip(other).all(|(one, other)| Arc::ptr_eq(one, other)));
    assert!(Arc::ptr_eq(&first.cited[0], &second.cited[0]));
}

/// Each is a reason to keep no answer, and the check still goes both ways.
#[test]
fn a_question_says_what_it_does_not_name() {
    let build = with_checked_folders("unnamed");
    let unnamed = |change: fn(&mut Project), own: Own| {
        let mut project = project(&build);
        change(&mut project);
        Question::of(&project, &own).unwrap().0.unnamed.unwrap_or_default()
    };
    assert_eq!(unnamed(|_| {}, Own::Nothing), "");
    assert_eq!(unnamed(|it| it.hashed.libraries.clear(), Own::Nothing), "the files of Logic");
    let unlisted = unnamed(|it| it.caches[0].set_file_name("unlisted"), Own::Nothing);
    assert!(unlisted.starts_with("the files of a checked folder: files-by-sum: "), "{unlisted}");
    assert_eq!(unnamed(|it| it.records = Records::default(), Own::Nothing), "a checked folder's records");
    assert_eq!(unnamed(|_| {}, Own::Unknown), "what the step's own folder has");
    fs::write(build.place("checked").join(IN_CACHE), "{\"of\":\"Changed\"}\n").unwrap();
    assert_eq!(unnamed(|_| {}, Own::Nothing), "a checked folder's records");

    let variable = |names: &[&str]| variable(names.iter().map(|it| it.into()));
    assert_eq!(variable(&["PATH", "ANTT_TWO", "ANTT_ONE", "RUST_ANTT_ZERO"]), Some("the variable ANTT_ONE".to_string()));
    assert_eq!(variable(&["PATH", "RUST_ANTT"]), None);
}

#[test]
fn some_projects_make_no_question() {
    let build = with_checked_folders("none");
    let changes: [(&str, fn(&mut Project)); 4] = [
        ("it has a problem already", |it| it.problems.push("one".to_string())),
        ("it has a problem already", |it| it.hold_folder("Logic", "A.antt A/Lib.antt", b"\0\0")),
        ("it may rest on an axiom", |it| it.accept_axiom("Prim.Axiom.lem")),
        ("it is divided already", |it| it.libraries[0].divide(crate::pieces::Pieces::passing_on(Vec::new()))),
    ];
    for (expected, change) in changes {
        let mut project = project(&build);
        change(&mut project);
        assert_eq!(Question::of(&project, &Own::Nothing).err().as_deref(), Some(expected));
    }
}
