# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Use the compiler's incremental theorem step while a local project is edited."""

def wants_worker(ctx, step):
    # Only the main project of a build using Rattle as a module. A test harness may exit immediately
    # with an empty theorem, which gives no incremental answers. Keep release and verdict steps as they are.
    if step != "theorem" or ctx.label.repo_name or not Label("//bazel:rattle").repo_name:
        return False
    if getattr(ctx.attr, "keeps_tests", False):
        return False
    mode = ctx.var.get("proof_worker", "off")
    if mode not in ("on", "off", "report"):
        fail("--define proof_worker takes on, off or report")
    if mode == "off":
        return False

    # The worker protocol passes one argument per line. If a setting contains a line break, use the usual action.
    settings = getattr(ctx.attr, "crate_env", {})
    for word in settings.keys() + settings.values() + getattr(ctx.attr, "crate_features", []):
        if "\n" in word or "\r" in word:
            return False
    return True

def run_worker(ctx, action):
    # The last Args holds the files of the crate. Everything before it belongs to the common arguments.
    words = action["arguments"]
    common = words[0]
    common.add_all(words[1:-1])
    files = [args.use_param_file("@%s", use_always = True).set_param_file_format("multiline") for args in [common, words[-1]]]
    action["arguments"] = [ctx.executable._rattle.path] + files
    action["mnemonic"] = "RattleEdits"
    action["execution_requirements"] = action["execution_requirements"] | {
        "no-remote": "1",
        "requires-worker-protocol": "json",
        "supports-workers": "1",
    }
    if ctx.var.get("proof_worker") == "report":
        action["env"] = action["env"] | {"RATTLE_EDIT_COUNTS": "1"}
    ctx.actions.run(
        executable = ctx.file._edit_worker,
        tools = [ctx.attr._rattle[DefaultInfo].files_to_run],
        **action
    )
