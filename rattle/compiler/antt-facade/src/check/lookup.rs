// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Look up the same reports many times when collecting a check's answers.
//! Always visit the roots and the pieces of a module in their original order.

use std::collections::HashMap;

use antt_elab::session::ModuleReport;

use crate::pieces::without_pieces;

/// Match LibraryChecked::module, which uses the first report with that name.
fn first(modules: &[ModuleReport]) -> HashMap<&str, &ModuleReport> {
    let mut found = HashMap::with_capacity(modules.len());
    for report in modules {
        found.entry(report.name.as_str()).or_insert(report);
    }
    found
}

/// Look each name up once. Both checks need the very same reports, even when a name is missing or repeated.
/// A few linear scans cost less than hashing all the names.
pub(super) fn roots<'m, 'r>(
    modules: &'m [ModuleReport],
    names: impl Iterator<Item = &'r str>,
) -> Vec<(&'r str, Option<&'m ModuleReport>)> {
    let index = (names.size_hint().0 >= 64).then(|| first(modules));
    names
        .map(|name| {
            let report = match &index {
                Some(all) => all.get(name).copied(),
                None => modules.iter().find(|it| it.name == name),
            };
            (name, report)
        })
        .collect()
}

/// Keep every candidate. Two pieces with the requested item still count as ambiguous.
pub(super) fn pieces(modules: &[ModuleReport]) -> HashMap<String, Vec<&str>> {
    let mut found = HashMap::<_, Vec<_>>::new();
    for report in modules {
        found
            .entry(without_pieces(&report.name))
            .or_default()
            .push(report.name.as_str());
    }
    found
}

/// A computed value is available from a piece only when exactly one candidate has the name.
pub(super) fn unique(parts: &[&str], item: &str, known: impl Fn(&str) -> bool) -> Option<String> {
    let mut names = parts
        .iter()
        .map(|part| format!("{part}.{item}"))
        .filter(|name| known(name));
    let name = names.next()?;
    names.next().is_none().then_some(name)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_computed_item_must_be_unique_across_the_pieces() {
        let parts = ["M.piece'1", "M.piece'2", "M"];
        assert_eq!(unique(&parts, "it", |_| false), None);
        assert_eq!(unique(&parts, "it", |s| s.starts_with("M.piece")), None);
        let found = unique(&parts, "it", |s| s == "M.piece'2.it");
        assert_eq!(found.as_deref(), Some("M.piece'2.it"));
    }

    #[test]
    fn both_paths_keep_the_same_roots_and_axioms() {
        use antt_elab::session::{RestedOn, axioms_rested_on};

        let mut modules =
            ["b", "a", "b", "a.child", "unused"].map(|name| ModuleReport::new(name.into()));
        for (i, module) in modules.iter_mut().enumerate() {
            module.rests_on.push(RestedOn {
                module: "A".into(),
                name: format!("lemma{i}"),
            });
        }
        for count in [63, 64] {
            let mut names = vec!["a"; count - 3];
            names.extend(["absent", "a.child", "b"]);
            let found = roots(&modules, names.iter().copied());
            assert_eq!(found.len(), count);
            for (expected, (name, report)) in names.into_iter().zip(&found) {
                assert_eq!(*name, expected);
                let linear = modules.iter().find(|it| it.name == expected);
                assert_eq!(
                    linear.map(std::ptr::from_ref),
                    report.map(std::ptr::from_ref)
                );
            }
            let used = axioms_rested_on(found.into_iter().filter_map(|(_, it)| it));
            let axioms = used.iter().map(|it| it.whole_name()).collect::<Vec<_>>();
            assert_eq!(axioms, ["A.lemma0", "A.lemma1", "A.lemma3"]);
        }
    }

    #[test]
    fn grouping_pieces_preserves_order_and_multiplicity() {
        let modules = ["A.piece'2", "B", "A-'.piece'1_2", "A", "A.piece'2", "B.x"]
            .map(|name| ModuleReport::new(name.into()));
        let grouped = pieces(&modules);
        for name in ["A", "B", "B.x", "B.y"] {
            let old: Vec<_> = modules
                .iter()
                .filter(|m| without_pieces(&m.name) == name)
                .map(|m| m.name.as_str())
                .collect();
            assert_eq!(grouped.get(name).map_or(&[][..], Vec::as_slice), old);
        }
        assert_eq!(grouped["A"].len(), 4);
    }
}
