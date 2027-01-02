// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0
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
use crate::term::Snippet;
use crate::term::Term;
use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::collections::HashSet;
use std::fs;
use std::hash::Hash;
use std::sync::Arc;

/// With what it changes.
type Change<T> = (&'static str, fn(&mut T));

use crate::project::question::tests::{Build, path};
use crate::records::{IN_CACHE, Records};

fn each_counts<T: Hash>(value: impl Fn() -> T, changes: &[Change<T>]) {
    let mut sums = BTreeSet::new();
    let unchanged: Change<T> = ("nothing", |_| {});
    for (what, change) in [&unchanged].into_iter().chain(changes) {
        let mut value = value();
        change(&mut value);
        let mut to = super::Encoder::default();
        value.hash(&mut to);
        assert!(sums.insert(to.0.finish().to_hex()), "{what}");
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
    Parameter {
        name: "m".to_string(),
        key: 7,
        least: level(),
    }
}

fn signature() -> Signature {
    Signature {
        further: vec![parameter()],
        least: level(),
        ..Signature::default()
    }
}

fn floor() -> Floor {
    Floor {
        keys: vec![7],
        least: level(),
        numbers: BTreeMap::from([(0, "m".to_string())]),
        takes_no_level: false,
    }
}

fn snippet() -> Snippet {
    Snippet {
        text: "here m".to_string(),
        column: 4,
        location_id: SNIPPET,
        level: "m".to_string(),
    }
}

fn line() -> Line {
    Line {
        from: path("Low"),
        levels: vec![import_line::Level {
            constant: 1,
            above: BTreeMap::from([("m".to_string(), 2)]),
        }],
        terms: Some(snippet()),
        words: BTreeSet::from(["m".to_string()]),
        generics: vec!["m".to_string()],
        brings: Brings::Items(vec![("item".to_string(), "other".to_string())]),
    }
}

fn imports() -> Imports {
    Imports {
        written: BTreeMap::from([(IMPORT, line())]),
        served: BTreeMap::from([(SNIPPET, vec![IMPORT])]),
    }
}

fn typed_by() -> TypedBy {
    TypedBy {
        written: path("Own"),
        generated: path("Low"),
        suffix: "-type".to_string(),
    }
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
    each_counts(
        imports,
        &[("written", |it| it.written.clear()), ("served", |it| it.served.clear())],
    );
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
        module
            .definitions
            .last_mut()
            .unwrap()
            .numbers
            .insert(0, "m".to_string());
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
        *served = std::mem::take(served)
            .into_iter()
            .map(|(id, all)| (id + 1, all))
            .collect();
    }),
    ("definitions", |it| _ = it.definitions.pop()),
    ("their order", |it| it.definitions.swap(0, 1)),
    ("has_wrong_parts", |it| it.has_wrong_parts = true),
    // Those of a definition.
    ("name", |it| it.definitions[0].name.push('s')),
    ("ty", |it| {
        it.definitions[0].ty = Packed::new(vec![Arc::new(Term::Universe(0))], &[0])
    }),
    ("body", |it| {
        it.definitions[0].body = Packed::new(vec![Arc::new(Term::Universe(0))], &[0])
    }),
    ("opaque", |it| it.definitions[0].opaque = false),
    ("location_id", |it| it.definitions[0].location_id += 1),
    ("a definition's signature", |it| {
        it.definitions[0].signature = Signature::default()
    }),
    ("numbered", |it| it.definitions[0].numbered.clear()),
    ("names_levels", |it| it.definitions[0].names_levels = false),
    ("numbers", |it| it.definitions[0].numbers.clear()),
    ("cited", |it| it.definitions[0].cited = Box::default()),
    ("snippets", |it| it.definitions[0].snippets.clear()),
    ("the place of a snippet", |it| {
        _ = it.definitions[0].body.relocate_snippets(|id| id + 1)
    }),
    ("the places of two nodes", |it| {
        let ty = &mut it.definitions[0].ty;
        *ty = Packed::new(vec![Arc::new(Term::Universe(0))], &[0, 0]);
    }),
];

/// An interface of one library.
fn interface(library: &str, part: &str, item: &str, home: &str) -> Vec<u8> {
    let parts = BTreeMap::from([(library.to_string(), Part::Written(part.as_bytes().to_vec()))]);
    let floors = Floors::decode(&format!("2 1 7 2 m {item} {library}\n")).unwrap();
    let mut homes = Homes::default();
    homes.insert(
        library,
        Listed::new(
            library,
            &[(home.to_string(), "item".to_string(), true)],
            &HashSet::new(),
        ),
    );
    encode_interface(parts, (&floors, &homes.encode(|_| true)), |_| {
        b"{\"of\":\"Low\"}\n".to_vec()
    })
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
    project.add_folder("Logic", &build.folder("src"));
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
    (Some("folders"), "missing folder", |it| {
        it.folders[0].1 = "/elsewhere".into()
    }),
    (Some("texts"), "a text in a folder", |it| {
        it.hold_folder("Logic", "Child.antt Lib.antt", b"child\0test\0")
    }),
    (Some("texts"), "a file's name", |it| {
        it.hold_folder("Logic", "Other.antt Lib.antt", b"child\0text\0")
    }),
    (Some("texts"), "a new file", |it| {
        it.hold_folder("Logic", "Child.antt Lib.antt More.antt", b"child\0text\0\0")
    }),
    (Some("whole"), "what is checked whole", |it| _ = it.whole.pop()),
    (Some("caches"), "where a checked folder is", |it| {
        it.caches[0].set_file_name("copy")
    }),
    (Some("caches"), "a checked folder", |it| {
        it.caches[0].set_file_name("other")
    }),
    (Some("caches"), "whether it has a list", |it| {
        it.caches[0].set_file_name("unlisted")
    }),
    (Some("caches"), "a checked folder less", |it| _ = it.caches.pop()),
    (Some("interfaces"), "the interfaces' order", |it| {
        it.interfaces.swap(0, 1)
    }),
    (Some("interfaces"), "whether one is passed on", |it| {
        it.interfaces[0].1 = true
    }),
    (Some("interfaces"), "an interface less", |it| _ = it.interfaces.pop()),
    (Some("interfaces"), "a part", |it| {
        put_first(it, &interface("Low", "port", "item", "Home"))
    }),
    (Some("interfaces"), "a floor in an interface", |it| {
        put_first(it, &interface("Low", "part", "other", "Home"))
    }),
    (Some("interfaces"), "a home in an interface", |it| {
        put_first(it, &interface("Low", "part", "item", "Away"))
    }),
    (Some("shared"), "what is shared", |it| it.shared.clear()),
    (Some("passed_on"), "what is passed on", |it| it.passed_on.clear()),
    (Some("records"), "the records below", |it| _ = it.records.0.pop_first()),
    (Some("libraries"), "a text", |it| file(it).text.push('s')),
    (Some("libraries"), "whether a file is a lemma's", |it| {
        file(it).is_lemma = true
    }),
    (Some("libraries"), "a file less", |it| _ = files(it).pop_last()),
    (None, "a file's location id", |it| file(it).location_id += 1),
    (Some("libraries"), "a library's name", |it| {
        it.libraries[0].name.push('s')
    }),
    (Some("libraries"), "the libraries' order", |it| it.libraries.swap(0, 1)),
    (Some("libraries"), "a library less", |it| _ = it.libraries.pop()),
    (Some("exports"), "what is exported", |it| {
        _ = it.exports.insert("Written".to_string())
    }),
    (Some("held_back"), "what is held back", |it| it.held_back.clear()),
    (Some("held_back"), "what is let through", |it| {
        it.held_back.values_mut().for_each(|it| it.clear())
    }),
    (Some("reported_alone"), "what is reported alone", |it| {
        it.reported_alone.clear()
    }),
    (Some("indirect"), "what no author may name", |it| it.indirect.clear()),
    (Some("computed"), "what is computed", |it| it.computed.clear()),
    (Some("described"), "what is described", |it| it.described.clear()),
    (None, "the host's location ids", |it| it.handles = Handles::default()),
    (Some("redirects"), "a redirect", |it| it.redirects.clear()),
    (Some("floors"), "the floors", |it| it.floors = Floors::default()),
    (Some("homes"), "the homes", |it| it.homes = Homes::default()),
    (Some("homes"), "whose homes they are", |it| {
        edit_homes(it, "\u{1}Low ", "\u{1}Lower ")
    }),
    (Some("homes"), "an item's home", |it| {
        edit_homes(it, "\u{1}Low Home\n", "\u{1}Low Away\n")
    }),
    (Some("homes"), "what an item's home says of it", |it| {
        edit_homes(it, "\u{1}Low Home\nitem 0 1\n", "\u{1}Low Home\nitem 0 2\n")
    }),
    (Some("homes"), "antt's own table of homes", |it| {
        edit_homes(it, "\titem\tLow\t", "\titem\tLaw\t")
    }),
    (Some("stand_in_tables"), "a table", |it| it.stand_in_tables.clear()),
    (Some("typed_by"), "what types an item", |it| it.typed_by.clear()),
    (Some("greater_number"), "the greater number", |it| {
        it.greater_number = None
    }),
    (Some("has_few_mounts"), "whether it has few mounts", |it| {
        it.has_few_mounts = true
    }),
    (Some("leaves_no_files"), "whether it leaves no files", |it| {
        it.leaves_no_files = true
    }),
];

/// The folder `checked` with a list, a copy of it, one that has another record, and one with no list.
fn with_checked_folders(test: &str) -> Build {
    let build = Build::new(test);
    for name in ["checked", "copy", "other", "unlisted"] {
        let folder = build.place(name);
        fs::create_dir_all(&folder).unwrap();
        let record = if name == "other" {
            "{\"of\":\"Other\"}\n"
        } else {
            "{\"of\":\"Logic\"}\n"
        };
        fs::write(folder.join(IN_CACHE), record).unwrap();
        fs::write(folder.join("filed-modules"), "Logic\n.\n").unwrap();
        if name != "unlisted" {
            fs::write(folder.join("list"), b"x").unwrap();
        }
    }
    build
}

#[test]
fn one_change_at_a_time() {
    let b = with_checked_folders("fields");
    let name = |p: &Project| super::name(p, &b.place("out"), 2, "256");
    let original = name(&project(&b));
    assert!(original.is_some());
    assert_eq!(original, name(&project(&b)));
    for (field, what, change) in PROJECT {
        let mut changed = project(&b);
        change(&mut changed);
        assert_eq!(original != name(&changed), field.is_some(), "{what}");
    }
    for (what, change) in MODULE {
        let mut changed = project(&b);
        change(own_module(&mut changed));
        assert_ne!(original, name(&changed), "{what}");
    }
    let p = project(&b);
    assert_ne!(original, super::name(&p, &b.place("out"), 2, "128"));
    assert_ne!(original, super::name(&p, &b.place("out"), 1, "256"));
    let file = b.place("checked/list");
    fs::set_permissions(&file, std::os::unix::fs::PermissionsExt::from_mode(0o755)).unwrap();
    assert_ne!(original, name(&p));
    fs::remove_file(&file).unwrap();
    std::os::unix::fs::symlink("../copy/list", &file).unwrap();
    assert!(name(&p).is_none());
    fs::remove_file(&file).unwrap();
    fs::copy(b.place("copy/list"), &file).unwrap();
    assert_eq!(original, name(&p));
    fs::write(b.place("src/Lib.antt"), "changed").unwrap();
    assert_ne!(original, name(&p));
}
#[test]
fn some_projects_make_no_question() {
    let build = with_checked_folders("none");
    let changes: [(&str, fn(&mut Project)); 4] = [
        ("it has a problem already", |it| it.problems.push("one".to_string())),
        ("it has a problem already", |it| {
            it.hold_folder("Logic", "A.antt A/Lib.antt", b"\0\0")
        }),
        ("it may rest on an axiom", |it| it.accept_axiom("Prim.Axiom.lem")),
        ("it is divided already", |it| {
            it.libraries[0].divide(crate::pieces::Pieces::passing_on(Vec::new()))
        }),
    ];
    for (expected, change) in changes {
        let mut project = project(&build);
        change(&mut project);
        assert!(
            super::name(&project, &build.place("out"), 2, "256").is_none(),
            "{expected}"
        );
    }
}
