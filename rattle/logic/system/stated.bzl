# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What `RattleSystem` imports of the logic beside what all targets have. The tables of ../../targets say it in `calls`."""

load("//targets:all.bzl", "for_targets", "where_it_runs")

# Don't join these with what a target only adds to the logic: that comes last, and these come before what imports them.

# For the proofs of a build, which the compiler at work checks. It takes only the logic that it was built with.
SYSTEM = where_it_runs(lambda it: it.calls.library, ":linux")
OF_THE_SYSTEM = where_it_runs(lambda it: it.calls.needs, {})
HOST_OF_THE_SYSTEM = where_it_runs(lambda it: it.calls.host, {})
READ_OF_THE_SYSTEM = where_it_runs(lambda it: it.calls.read, ["logic/linux/signatures"])

# For the compiler being built: all that has to stand in the place of Linux's `RattleSystem`, and that at last.
OF_THE_TARGET = for_targets(lambda it: it.calls.needs | {it.calls.library: "RattleSystem"} if it.calls else {}, {})
