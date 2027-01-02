# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Review even a new derived field. See project/question.rs for the list of omissions."""

import re
import unittest
from pathlib import Path

FACADE = Path(__file__).resolve().parents[2] / "rattle/compiler/antt-facade/src"
FIELDS = {
    "project.Project": (
        "folders hashed whole axioms caches interfaces looking_for_damage shared passed_on records "
        "libraries exports held_back reported_alone indirect computed described handles redirects "
        "floors homes stand_in_tables typed_by greater_number has_few_mounts leaves_no_files problems"
    ),
    "project.Path": "Arc<Vec<String>>",
    "check/hashed.Hashed": "libraries changed",
    "check/hashed.Texts": "all modules",
    "library.Library": "name source roots sum_of_roots sees identities",
    "library.File": "text location_id is_lemma",
    "library.Files": "pub(crate) BTreeMap<String, Vec<File>>",
    "library.Source": "Files Module Pieces Interface",
    "module.Definition": ("name ty body opaque location_id signature numbered names_levels numbers cited snippets sum_of_terms"),
    "module.Module": (
        "path has_level instance floor has_no_line below direct cited_floors greater_number authors "
        "folders small signature imports opened used passed_on passed_on_with_no_level unfolded "
        "withheld authors_imports definitions has_wrong_parts nodes citations"
    ),
    "module.Sum": "digest length",
    "levels.Level": "is_blank constant above_logic above_further",
    "levels.Parameter": "name key least",
    "levels.Signature": "further least is_optional may_be_empty has_no_level has_no_instance",
    "levels.Levels": "pub(crate) Vec<Level>",
    "imports.Imports": "written served",
    "import_line.Line": "from levels terms words generics brings",
    "import_line.Level": "constant above",
    "import_line.Brings": "Module Items Nothing",
    "floors.Floor": "keys least numbers takes_no_level",
    "floors.Floors": "Map<Vec<String>, Map<String, Floor>>",
    "floors.TypedBy": "written generated suffix",
    "term.Term": (
        "Global GlobalAt Local Innermost Variable Number Apply Lambda Pi Let LetInstance RecordType "
        "Telescope Record Project Pair OrElse Snippet Tactic Cases Universe UniverseAboveLevel "
        "UniverseAt LevelNumber UniverseOfBody OwnUniverse UniverseAboveBothLevels InstancePi Opened "
        "Data Declared Missing"
    ),
    "term.Snippet": "text column location_id level",
    "term.Fields": "pub(crate) Vec<(String, Term)>",
    "packed.Packed": "nodes order",
    "packed.Order": "Narrow Middle Wide",
    "records.Records": "pub(crate) BTreeSet<Vec<u8>>",
    "handles.Handles": "taken written",
    "pieces/homes.Homes": "BTreeMap<String, Listed>",
    "pieces/homes.Listed": "modules lines starts table",
    "interface.Head": "places body sums hash verified",
    "interface.Interface": "head body",
    "interface.Stored": "file start length",
    "interface.Body": "Whole ByNeed",
    "report.Accepted": "interface computed described",
}


def layout(source, name):
    decl = re.search(r"\b(?:struct|enum) " + name + r"(?:\(([^\n]+)\);| \{([\s\S]*?)\n\})", source)
    if decl[1]:
        return decl[1]
    lines = re.sub(r"//[^\n]*|pub(?:\(crate\))? |#\[default\]", "", decl[2])
    # Skip type parameters and tuples, including nested ones, then split at each field boundary.
    while re.search(r"<[^<>]*>|\([^()]*\)", lines):
        lines = re.sub(r"<[^<>]*>|\([^()]*\)", "", lines)
    return " ".join(field.partition(":")[0].strip() for field in lines.split(",") if field.strip())


class Question(unittest.TestCase):
    def test_review_each_field_before_it_can_supply_a_proof(self):
        for key, expected in FIELDS.items():
            with self.subTest(key=key):
                file, name = key.split(".")
                source = (FACADE / (file + ".rs")).read_text(encoding="utf-8")
                self.assertEqual(layout(source, name), expected)

    def test_adding_a_field_to_a_derived_index_is_seen_too(self):
        original = (FACADE / "pieces/homes.rs").read_text(encoding="utf-8")
        planted = original.replace("struct Listed {", "struct Listed { new: usize,")
        self.assertNotEqual(layout(planted, "Listed"), FIELDS["pieces/homes.Listed"])
