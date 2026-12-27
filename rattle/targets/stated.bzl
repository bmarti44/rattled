# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What a theorem about a program for the chosen target is stated with, beside what all targets share."""

# A theorem names the record of its target. x86-64's is in the shared semantics, and each other target's in its own
# library. Only the compiler's own proofs take that library on x86-64.
# Don't join this with `//logic/system:stated.bzl`: these come last in the logic, where any compiler takes more libraries.
# Those come before what imports them, so they go by the system of the compiler at work.
STATED = select({
    Label("//targets:x86_64_linux"): {},
    "//conditions:default": {Label("//targets:chosen"): "RattleTarget"},
})
