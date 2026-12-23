# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Stands for a C compiler that adds no stack probes by itself, as Ubuntu's does."""

load("@rules_cc//cc/common:cc_common.bzl", "cc_common")
load("@rules_cc//cc/common:cc_info.bzl", "CcInfo")

_COPT = "//command_line_option:copt"

def _without_probes_impl(settings, _):
    # The compiler heeds the last such option, so one that is there already wins.
    return {_COPT: ["-fno-stack-clash-protection"] + settings[_COPT]}

_without_probes = transition(implementation = _without_probes_impl, inputs = [_COPT], outputs = [_COPT])

def _unprobed_impl(ctx):
    return [cc_common.merge_cc_infos(cc_infos = [dep[CcInfo] for dep in ctx.attr.deps])]

unprobed = rule(
    implementation = _unprobed_impl,
    attrs = {"deps": attr.label_list(cfg = _without_probes, providers = [CcInfo])},
)
