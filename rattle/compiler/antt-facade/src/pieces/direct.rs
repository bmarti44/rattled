// Copyright 2026 The Rattled project
// SPDX-License-Identifier: Apache-2.0

//! Has generated modules take items from the pieces that declare them.
//!
//! antt opens a module with all that it imports. A divided module passes on the items of all its pieces, so
//! whoever took one item from it had each piece opened, and an edit of one function reached them all.

use std::collections::BTreeMap;
use std::collections::BTreeSet;
use std::collections::HashMap;

use crate::library::Library;
use crate::library::Source;
use crate::module::Definition;
use crate::module::Module;
use crate::pieces::Pieces;
use crate::pieces::layers::is_set_apart;
use crate::pieces::layers::layers_of;
use crate::project::Project;

/// By library of a private module's pieces and by item, the piece. It is `None` where two declare the name, as
/// constructors may.
type PieceOf = BTreeMap<String, HashMap<String, Option<String>>>;

/// Exported libraries keep their original imports. So do libraries with an author's text, since the text
/// could name any piece that the library may see.
pub(crate) fn take_items_directly(project: &mut Project) {
    let piece_of = piece_of(project);
    if piece_of.is_empty() {
        return;
    }
    for library in &mut project.libraries {
        if project.exports.contains(&library.name) || !library.has_no_text() {
            continue;
        }
        let modules: Vec<&mut Module> = match &mut library.source {
            Source::Module(module) => vec![module],
            Source::Pieces(Pieces { all, .. }) => all.values_mut().collect(),
            Source::Files(_) | Source::Interface => continue,
        };
        let sees = Vec::from_iter(modules.into_iter().flat_map(|it| take_directly(it, &piece_of)));
        library.sees.extend(sees);
    }
}

fn piece_of(project: &Project) -> PieceOf {
    let is_private = |it: &&Library| is_set_apart(&it.name) && !project.exports.contains(&it.name);
    let mut found = PieceOf::new();
    for library in project.libraries.iter().filter(is_private) {
        let all = found.entry(library.name.clone()).or_default();
        for (piece, module) in library.generated() {
            for item in module.definitions.iter().flat_map(Definition::names) {
                let home = all.entry(item.clone()).or_insert_with(|| Some(piece.to_string()));
                if home.as_deref() != Some(piece) {
                    *home = None;
                }
            }
        }
    }
    found
}

/// Returns the libraries of the pieces that the module imports now.
fn take_directly(module: &mut Module, piece_of: &PieceOf) -> BTreeSet<String> {
    let apart = |name: &String| Some(layers_of(name)).filter(|it| piece_of.contains_key(it));
    let divided = module.imports.iter().filter_map(|(path, name)| Some((path.clone(), apart(name)?)));
    let mut divided = BTreeMap::from_iter(divided);

    // Only an author's text could use what these bring into scope.
    module.opened.retain(|it| !divided.contains_key(it));
    module.used.retain(|it| !divided.contains_key(it));
    let lines = module.instance.iter().chain(&module.greater_number);
    let lines = lines.chain(&module.unfolded).chain(&module.passed_on);
    lines.for_each(|(path, _)| _ = divided.remove(path));

    let (mut direct, mut whole, mut sees) = (BTreeMap::new(), BTreeSet::new(), BTreeSet::new());
    for (path, item, _) in module.definitions.iter().flat_map(Definition::cited) {
        let Some(apart) = divided.get(path) else {
            continue;
        };
        if let Some(Some(piece)) = piece_of[apart].get(item) {
            direct.insert((path.clone(), item.clone()), piece.clone());
            sees.insert(apart.clone());
        } else {
            whole.insert(path.clone());
        }
    }
    module.imports.retain(|path, _| !divided.contains_key(path) || whole.contains(path));
    module.direct = direct;
    sees
}
