# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""All targets but x86-64 Linux, whose files are the shared crates' own.

A new target adds its folder here, with a table in it (table.bzl), and its line to each of the two lists below. No BUILD file
of a shared crate names it.
"""

load("//targets/aarch64-linux:table.bzl", "AARCH64_LINUX")
load("//targets/aarch64-macos:table.bzl", "AARCH64_MACOS")

TARGETS = [
    AARCH64_LINUX,
    AARCH64_MACOS,
]

# Each target needs files of its own for these. One that has none can't be built, instead of taking x86-64 Linux's.
NEVER_SHARED = [Label("//compiler/proving/prover")] # each target has a record of its own for its theorems

# All shared crates that a table names.
CRATES = {crate: None for it in TARGETS for crate in it.files | it.files_where_it_runs | it.deps}.keys()

# The files of the crates that lie in the targets' folders.
CRATE_FILES = {file: None for it in TARGETS for file in it.sources}.keys()

def for_targets(value, other):
    """`value` of the chosen target, and `other` for x86-64 Linux."""
    return select({it.setting: value(it) for it in TARGETS} | {"//conditions:default": other})

def where_it_runs(value, other):
    """`value` of the target whose system the code being built runs on, and `other` on Linux."""
    return select({it.runs_on: value(it) for it in TARGETS if it.runs_on} | {"//conditions:default": other})

def where_it_is_made(value, other):
    """`value` of the target whose system the code being built runs on, if that system builds it too, and `other` elsewhere."""
    return select({it.made_on: value(it) for it in TARGETS if it.made_on} | {"//conditions:default": other})

# What only the target has in the logic of the compiler's own proofs, for its system and for its processor.
LOGIC_OF_ITS_SYSTEM = for_targets(lambda it: it.logic, {})
LOGIC_OF_ITS_PROCESSOR = for_targets(lambda it: it.processor_logic, {})

# The target's name, and the files of its library RattleTarget, of which x86-64 Linux has none. For libraries_test, since a BUILD
# file can't define what `for_targets` takes.
NAME = for_targets(lambda it: [it.name], ["x86_64-linux"])
RECORD = for_targets(lambda it: [Label("//targets/%s:src/%s.antt" % (it.name, name)) for name in ("Lib", "Target")], [])
