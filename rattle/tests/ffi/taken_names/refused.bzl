# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Checks that a crate can't be joined to an image, or that it can where only some targets refuse it."""

load("//bazel:limits.bzl", "LIMIT_ATTRIBUTES", "limit_words")
load("//bazel:rules.bzl", "CrateInfo")

def _refused_join_test_impl(ctx):
    rattle, image, objects = ctx.executable._rattle, ctx.executable.image, ctx.attr.crate[CrateInfo].objects.to_list()
    end = "[ $status = 0 ] && $TEST_TMPDIR/program"
    if ctx.attr.message:
        end = "[ $status = 1 ] && [ ! -e $TEST_TMPDIR/program ] && grep -qF '%s' $TEST_TMPDIR/errors" % ctx.attr.message.replace("'", "'\\''")
    text = """#!/bin/sh
{rattle} link --crate-name {name} --output $TEST_TMPDIR/program --unproved {limits} --image {image} {objects} 2> $TEST_TMPDIR/errors
status=$?
cat $TEST_TMPDIR/errors
{end}
""".format(
        rattle = rattle.short_path,
        name = ctx.attr.crate.label.name.split(".")[0],
        limits = " ".join(limit_words(ctx)),
        image = image.short_path,
        objects = " ".join([file.short_path for file in objects]),
        end = end,
    )
    script = ctx.actions.declare_file(ctx.label.name + ".sh")
    ctx.actions.write(script, text, is_executable = True)
    return [DefaultInfo(executable = script, runfiles = ctx.runfiles([rattle, image] + objects))]

refused_join_test = rule(
    implementation = _refused_join_test_impl,
    attrs = LIMIT_ATTRIBUTES | {
        "crate": attr.label(providers = [CrateInfo]),
        "image": attr.label(executable = True, cfg = "target"),
        "message": attr.string(doc = "What the error says. If it is empty, the program has to link, and to end with status 0."),
        "_rattle": attr.label(default = "//bazel:rattle", executable = True, cfg = "target"),
    },
    test = True,
)
