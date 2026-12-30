// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

//! Look up the same reports many times when collecting a check's answers.
//! Always visit the roots and the pieces of a module in their original order.

use std::collections::HashMap;

use antt_elab::session::ModuleReport;

use crate::pieces::without_pieces;

/// Match LibraryChecked::module, which uses the first report with that name.
pub(super) fn first(modules: &[ModuleReport]) -> HashMap<&str, &ModuleReport> {
    let mut found = HashMap::with_capacity(modules.len());
    for report in modules {
        found.entry(report.name.as_str()).or_insert(report);
    }
    found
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_first_name_wins_but_missing_roots_stay_missing() {
        let modules = ["b", "a", "b", "a.child"].map(|name| ModuleReport::new(name.into()));
        let by_name = first(&modules);
        for name in ["a", "b", "absent", "a.child", "a"] {
            let linear = modules.iter().find(|report| report.name == name);
            let indexed = by_name.get(name).copied();
            assert_eq!(
                linear.map(std::ptr::from_ref),
                indexed.map(std::ptr::from_ref)
            );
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
