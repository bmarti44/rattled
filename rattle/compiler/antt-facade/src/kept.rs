// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Keeps a definition for a later check of the same process, so that a host needn't send its terms again.

use std::collections::BTreeMap;

use crate::module::Definition;
use crate::module::Module;
use crate::module::arithmetic_module;
use crate::module::tactics_module;
use crate::outline::Names;
use crate::packed::Packed;
use crate::report::NO_LOCATION;
use crate::term::Term;

/// A copy of a definition, without its location. A definition that can't be kept leaves it empty.
///
/// Its nodes are shared with the module that it is from, but not that module's pools, which would grow
/// from check to check.
pub struct Kept(Option<Definition>);

/// The host shares it between threads.
const _: fn() = || {
    fn is_shareable<T: Send + Sync>() {}
    is_shareable::<Kept>();
};

impl Module {
    /// Keeps the last definition. Only a new module or part will do, since a project changes the
    /// definitions that it gets. One with a snippet can't be kept: what that says depends on its place.
    pub fn keep_last(&self) -> Kept {
        let last = self.definitions.last();
        let is_as_sent =
            |it: &&Definition| it.numbers.is_empty() && it.snippet_ids().next().is_none();
        Kept(last.filter(is_as_sent).map(|it| it.copy(NO_LOCATION)))
    }
}

impl Kept {
    pub fn is_empty(&self) -> bool {
        self.0.is_none()
    }

    /// Whether antt would get the same from both. It says nothing of what they cite.
    pub fn is_same_as(&self, other: &Kept) -> bool {
        match (&self.0, &other.0) {
            (Some(one), Some(other)) => one.is_same_as(other),
            _ => false,
        }
    }

    /// The names of the items that it cites, from any module.
    pub fn cited_names(&self) -> Names {
        let cited = self.0.iter().flat_map(Definition::cited);
        Names(cited.map(|(_, item, _)| item.clone()).collect())
    }

    /// Defines it again, as if its terms were sent. An empty one makes a check refuse the module.
    pub fn define_in(&self, module: &mut Module, location_id: u32) {
        let Some(definition) = &self.0 else {
            module.has_wrong_parts = true;
            return;
        };

        module.set_signature(definition.signature.clone());
        for (path, ..) in definition.cited() {
            module.import(path);
        }
        let calls_tactic = |term: &Packed| term.nodes().any(|it| matches!(it, Term::Tactic(..)));
        if calls_tactic(&definition.ty) || calls_tactic(&definition.body) {
            module.import(&tactics_module());
            module.import(&arithmetic_module());
        }
        module.definitions.push(definition.copy(location_id));
    }
}

impl Definition {
    /// It has no snippets and no numbers.
    fn copy(&self, location_id: u32) -> Definition {
        let Definition {
            name,
            ty,
            body,
            opaque,
            location_id: _,
            signature,
            numbered,
            names_levels,
            numbers: _,
            cited,
            snippets: _,
            sum_of_terms,
        } = self;
        Definition {
            name: name.clone(),
            ty: ty.clone(),
            body: body.clone(),
            opaque: *opaque,
            location_id,
            signature: signature.clone(),
            numbered: numbered.clone(),
            names_levels: *names_levels,
            numbers: BTreeMap::new(),
            cited: cited.clone(),
            snippets: Vec::new(),
            sum_of_terms: sum_of_terms.clone(),
        }
    }
}
