// Copyright 2026 Anthropic PBC
// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: read and write the bounds one module at a time.

//! Finds each generated definition's lower bound on the logic's level.
//!
//! A definition has the greatest bound among its own and those of the items that it cites, so that it can
//! pass them its own level. A type's values take no level at all, unless they need one.

use std::collections::BTreeMap;
use std::collections::HashMap;
use std::collections::hash_map::Entry;
use std::fmt::Write;

use antt_terms::store::FixedState;

use crate::levels::Level;
use crate::module::Definition;
use crate::module::Module;
use crate::project::Path;

/// What a citation has to know of an item.
#[derive(Clone, Debug, Default, Hash)]
pub(crate) struct Floor {
    /// Of its further levels.
    pub(crate) keys: Vec<u64>,
    pub(crate) least: Level,
    /// The variable of each whose number it takes, by its index.
    pub(crate) numbers: BTreeMap<u32, String>,
    pub(crate) takes_no_level: bool,
}

/// In place of an item's constant, when floors are encoded.
const NO_LEVEL: &str = "none";

/// Only the items that have a bound, a further level or no level, by module and then by name.
#[derive(Debug, Default)]
pub(crate) struct Floors(Map<Vec<String>, Map<String, Floor>>);

type Map<K, V> = HashMap<K, V, FixedState>;

/// An author's item `f` in the first library has the type `f` + suffix in the second.
#[derive(Hash)]
pub(crate) struct TypedBy {
    pub(crate) written: Path,
    pub(crate) generated: Path,
    pub(crate) suffix: String,
}

impl Floors {
    fn of(&self, module: &Path, item: &str) -> Option<&Floor> {
        self.0.get(module.names())?.get(item)
    }

    fn insert(&mut self, module: &[String], item: &str, floor: Floor) {
        match self.0.get_mut(module) {
            Some(items) => _ = items.insert(item.to_string(), floor),
            None => _ = self.0.insert(module.to_vec(), Map::from_iter([(item.to_string(), floor)])),
        }
    }

    /// Gives the module's definitions their bounds, given those of the modules that it imports.
    pub(crate) fn add(&mut self, module: &mut Module, typed_by: &[TypedBy], threads: usize) {
        for (from, item) in &module.passed_on {
            if let Some(floor) = self.of(from, item).cloned() {
                if floor.takes_no_level {
                    module.passed_on_with_no_level.insert(item.clone());
                }
                self.insert(module.path.names(), item, floor);
            }
        }
        if !module.has_level {
            return;
        }

        let mut found = Map::default();
        let generated = |path: &Path| module.is_generated(path);
        let by_name = module.by_name();
        for cycle in module.groups(threads) {
            let (mut floor, mut uses_levels) = (Floor::default(), false);
            if self.needs_no_level(module, &by_name, &cycle) {
                floor.takes_no_level = true;
                for name in cycle.iter().map(|it| &it.name) {
                    self.insert(module.path.names(), name, floor.clone());
                }
                continue;
            }

            for definition in &cycle {
                uses_levels |=
                    self.raise(&mut floor, definition, (typed_by, &generated), &mut found);
            }
            if !uses_levels {
                floor.least.above_further.clear();
            }

            for definition in cycle {
                let further = definition.signature.further.iter().filter(|_| uses_levels);
                floor.keys = Vec::from_iter(further.map(|it| it.key));
                if floor.least != Level::default() {
                    for name in definition.names() {
                        self.insert(module.path.names(), name, floor.clone());
                    }
                }
            }
        }

        let owned = |((from, item), floor): ((&Path, &String), _)| ((from.clone(), item.clone()), floor);
        module.cited_floors = found.into_iter().map(owned).collect();
        for definition in &mut module.definitions {
            let floor = self.of(&module.path, &definition.name);
            let floor = floor.cloned().unwrap_or_default();
            definition.signature.further.truncate(floor.keys.len());
            definition.signature.least = floor.least;
            definition.numbers = floor.numbers;
            definition.signature.has_no_level |= floor.takes_no_level;
        }
    }

    /// Whether these may go with no level, name none, and cite only items that take none. A folder's
    /// item counts as one of those unless the citation writes its level.
    fn needs_no_level(
        &self,
        module: &Module,
        by_name: &Map<&String, Vec<usize>>,
        cycle: &[&Definition],
    ) -> bool {
        let is_marked =
            |from: &Path, item: &str| self.of(from, item).is_some_and(|it| it.takes_no_level);

        // A constructor counts only if every type that has one of its name takes no level.
        let is_own = |item: &String| {
            let by_its_definition =
                |&index: &usize| is_marked(&module.path, &module.definitions[index].name);
            cycle.iter().any(|it| it.name == *item)
                || by_name
                    .get(item)
                    .is_some_and(|all| all.iter().all(by_its_definition))
        };
        let takes_none = |from: &Path, item: &String| {
            module.folders.contains(from)
                || is_marked(from, item)
                || *from == module.path && is_own(item)
        };

        cycle.iter().all(|it| {
            let mut cited = it.cited();
            it.signature.may_be_empty
                && !it.names_a_level(&module.authors_imports)
                && cited.all(|(from, item, written)| written.is_none() && takes_none(from, item))
        })
    }

    /// Returns whether it uses its further levels, and notes each cited item that has some.
    fn raise<'a>(
        &self,
        own: &mut Floor,
        definition: &'a Definition,
        (typed_by, generated): (&[TypedBy], &impl Fn(&Path) -> bool),
        found: &mut Map<(&'a Path, &'a String), Floor>,
    ) -> bool {
        let mut numbered = definition.numbered.clone();
        let mut uses_levels = definition.names_levels || !definition.signature.is_optional;
        own.least.raise_to(&definition.signature.least, 0);
        for (from, item, written) in definition.cited() {
            let floor = match typed_by.iter().find(|it| it.written == *from) {
                Some(it) => self.of(&it.generated, &format!("{item}{}", it.suffix)),
                None => self.of(from, item),
            };
            let Some(floor) = floor else {
                let mut written = written.iter().flat_map(|levels| &levels.0);
                uses_levels |= !generated(from) && written.any(|it| !it.above_further.is_empty());
                continue;
            };

            if !floor.keys.is_empty() {
                found.insert((from, item), floor.clone());
            }
            let passed = match written {
                Some(levels) => levels.0.clone(),
                None => definition.signature.passes_for(&floor.keys),
            };
            uses_levels |= !floor.keys.is_empty()
                && passed
                    .iter()
                    .any(|it| !it.above_further.is_empty() || it.is_blank);
            own.least.raise_to(&floor.least.at(&passed), 0);
            let taken = floor
                .numbers
                .keys()
                .filter_map(|&it| passed.get(it as usize));
            numbered.extend(taken.flat_map(|level| level.above_further.keys()));
        }

        for index in numbered {
            if let Some(parameter) = definition.signature.further.get(index as usize) {
                own.numbers
                    .insert(index, format!("{}-number", parameter.name));
            }
        }

        // A bound on the logic's level can't name that level, so antt refuses a citation above it.
        own.least.above_logic = None;
        uses_levels
    }

    pub(crate) fn extend(&mut self, other: Floors) {
        for (module, items) in other.0 {
            match self.0.entry(module) {
                Entry::Vacant(free) => _ = free.insert(items),
                Entry::Occupied(mut known) => known.get_mut().extend(items),
            }
        }
    }

    pub(crate) fn retain(&mut self, keeps: impl Fn(&[String]) -> bool) {
        self.0.retain(|module, _| keeps(module));
    }

    /// A line for each item. It has the constant, each key with what is added to that level and its
    /// number's variable or `_`, the item's name and its module's names. No name has white space.
    pub(crate) fn encode(&self) -> String {
        let mut text = String::new();
        let mut modules = Vec::from_iter(&self.0);
        modules.sort_unstable_by_key(|it| it.0);
        for (module, items) in modules {
            let module = module.join(" ");
            let mut items = Vec::from_iter(items);
            items.sort_unstable_by_key(|it| it.0);
            for (item, floor) in items {
                if floor.takes_no_level {
                    text.push_str(NO_LEVEL);
                    text.push_str(" 0");
                } else {
                    write!(text, "{} {}", floor.least.constant, floor.keys.len()).expect("writing to a string");
                }
                for (index, key) in (0..).zip(&floor.keys) {
                    let steps = floor.least.above_further.get(&index).unwrap_or(&0);
                    let number = floor.numbers.get(&index).map_or("_", String::as_str);
                    write!(text, " {key} {steps} {number}").expect("writing to a string");
                }
                writeln!(text, " {item} {module}").expect("writing to a string");
            }
        }
        text
    }

    pub(crate) fn decode(text: &str) -> Option<Floors> {
        let (mut floors, mut module) = (Floors::default(), Vec::<String>::new());
        let mut items = Map::default();
        for line in text.lines() {
            let (mut words, mut floor) = (line.split(' '), Floor::default());
            match words.next()? {
                NO_LEVEL => floor.takes_no_level = true,
                constant => floor.least = Level::number(constant.parse().ok()?),
            }
            for index in 0..words.next()?.parse().ok()? {
                floor.keys.push(words.next()?.parse().ok()?);
                let steps = words.next()?.parse().ok()?;
                floor.least.raise_to_further(index, steps);
                let number = Some(words.next()?).filter(|it| *it != "_");
                floor
                    .numbers
                    .extend(number.map(|it| (index, it.to_string())));
            }

            let item = words.next()?;
            if !words.clone().eq(&module) {
                if !items.is_empty() {
                    floors.0.insert(module, items);
                }
                module = words.map(str::to_string).collect();
                // Also accept interleaved modules. A later bound for the same item still wins.
                items = floors.0.remove(&module).unwrap_or_default();
            }
            items.insert(item.to_string(), floor);
        }
        if !items.is_empty() {
            floors.0.insert(module, items);
        }
        Some(floors)
    }
}

#[cfg(test)]
mod tests {
    use super::Floors;

    #[test]
    fn bounds_survive_interleaved_modules_and_repeated_items() {
        let text = "0 0 b X Y\nnone 0 a X\n2 1 7 3 _ c X Y\n1 2 5 0 x 9 2 _ b X Y\n";
        // Each constant is raised to at least the largest step of its further levels.
        let sorted = "none 0 a X\n2 2 5 0 x 9 2 _ b X Y\n3 1 7 3 _ c X Y\n";
        assert_eq!(Floors::decode(text).unwrap().encode(), sorted);
        assert_eq!(Floors::decode(sorted).unwrap().encode(), sorted);
        assert_eq!(Floors::decode("").unwrap().encode(), "");
        assert!(Floors::decode("none 0 a X\n0 1 7").is_none());
        assert!(Floors::decode("none 0 a X\n1 1 7 x _ a X").is_none());
    }
}

impl std::hash::Hash for Floors {
    fn hash<H: std::hash::Hasher>(&self, state: &mut H) {
        use std::collections::BTreeMap;
        let sorted = self.0.iter().map(|(names, items)| (names, BTreeMap::from_iter(items)));
        BTreeMap::from_iter(sorted).hash(state);
    }
}
