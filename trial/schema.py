# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0
"""Fixed record schema shared by the generator and reader."""
VERSION = "grind-work-v1"
MODES = ("ground", "full", "subsearch")
FOCUS = ("product-qf", "product-grind", "product-search", "product-other", "variants", "sharing", "capture")
PHASES = ("mark", "back", "settle", "follow", "round", "fit", "read_miss", "take")
COUNTERS = (
    "mark_words", "mark_capacity", "add", "added", "see", "seen", "file", "join", "join_one",
    "class", "class_one", "class_terms", "read", "read_direct", "read_more", "node", "node_new",
    "spine", "spine_nonempty", "spine_args", "pairs", "pairs_small", "pairs_total",
    "comparisons", "forms", "forms_one", "ways", "ways_one", "signatures", "signatures_nonempty",
    "fresh_fits", "substitution", "substitution_parts",
)
COLUMNS = ("runs", "run_ns") + tuple(item for key in PHASES for item in (key, key + "_ns")) + COUNTERS
