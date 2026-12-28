# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: some machines take only one value, a value can need one of another choice, and a choice other targets.

"""A `--define` that takes only the listed values, so that a misspelled one doesn't build the default."""

def _choice_impl(ctx):
    only = ctx.attr.only_on.get(ctx.var["TARGET_CPU"])
    values = [only] if only else ctx.attr.values
    value = ctx.var.get(ctx.label.name, values[0])
    if value not in values:
        fail("--define=%s=%s is unknown. The values are: %s" % (ctx.label.name, value, ", ".join(values)))
    needed = ctx.attr.needs.get(value)
    if needed:
        name, _, other = needed.partition("=")
        if ctx.var.get(name) != other:
            fail("--define=%s=%s needs --define=%s" % (ctx.label.name, value, needed))
    return config_common.FeatureFlagInfo(value = value)

choice = rule(
    doc = "Reads `--define=NAME=VALUE`, for a `config_setting`'s `flag_values`. The first value is the default.",
    implementation = _choice_impl,
    attrs = {
        "exist": attr.label_list(doc = "Targets without which no build works, whatever it chooses."),
        "needs": attr.string_dict(doc = "The `NAME=VALUE` of another `--define` that a value can't do without."),
        "only_on": attr.string_dict(doc = "The one value that a machine takes, by Bazel's name for its processor."),
        "values": attr.string_list(mandatory = True, allow_empty = False),
    },
)
