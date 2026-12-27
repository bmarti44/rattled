# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What `RattleSystem` imports of the logic beside what all targets have."""

# Linux's table and signatures are in every target's logic, since others import them too.
_OF_MACOS = {
    Label("//logic/macos/calls"): "RattleMacos",
    Label("//logic/macos/signatures"): "RattleMacosSignatures",
}

# Don't join these with what a target only adds to the logic: that comes last, and these come before what imports them.

# For the proofs of a build, which the compiler at work checks. It takes only the logic that it was built with.
OF_THE_SYSTEM = select({
    Label("//targets:runs_on_macos"): _OF_MACOS,
    "//conditions:default": {},
})

# For the compiler being built: all that has to stand in the place of Linux's `RattleSystem`, and that at last.
OF_THE_TARGET = select({
    Label("//targets:macos"): _OF_MACOS | {Label("//targets/os/macos/calls"): "RattleSystem"},
    "//conditions:default": {},
})
