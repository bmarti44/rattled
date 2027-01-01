# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""The statement checker's own core. Only complete module files are for sharing."""

load("//bazel:logic.bzl", "LogicInfo")

def _case_core_impl(ctx):
    logic = ctx.attr.logic[LogicInfo]
    output = ctx.actions.declare_directory(ctx.label.name + ".modules")
    words = [ctx.executable.check.path, logic.checked.path, output.path]
    for name, root in logic.roots.items():
        words += [name, root.dirname]
    ctx.actions.run_shell(
        command = """
set -euo pipefail
export LC_ALL=C
check=$1 checked=$2 modules=$3
shift 3
cache=$(mktemp -d)
trap 'rm -rf "$cache"' EXIT
cp -RL "$checked/." "$cache"
chmod -R u+w "$cache"
mkdir -p "$modules"
accepted=$(CASE_INTERFACE="$modules/core.interface" "$check" "$cache" "$@" -- core=library/core/.)
[[ $accepted == 'core: checked' ]] || { echo "$accepted" >&2; exit 1; }
# Only the statement checker's core goes to the tests. No earlier logic,
# declaration records or smaller crates named core.
test -s "$modules/core.interface"
find "$cache" -maxdepth 1 -type f -name 'Rattle.core.*.oantt' ! -name '*.decls.oantt' -exec cp -t "$modules" {} +
cd "$modules"
sha256sum Rattle.core.*.oantt > sums
""",
        arguments = words,
        tools = [ctx.executable.check],
        inputs = depset([logic.checked] + ctx.files.srcs, transitive = [logic.sources]),
        outputs = [output],
        mnemonic = "StatementCore",
        progress_message = "Checking core for the statement cases",
        use_default_shell_env = True,
    )
    return [DefaultInfo(files = depset([output]))]

case_core = rule(
    implementation = _case_core_impl,
    attrs = {
        "check": attr.label(executable = True, cfg = "target"),
        "logic": attr.label(providers = [LogicInfo]),
        "srcs": attr.label_list(allow_files = True),
    },
)
