# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""Who may name what a package declares, if it doesn't say so itself."""

def visible_by_default():
    """What lies in ../targets is for the targets alone. A shared package gets it only by way of ../targets/all.bzl.

    Whoever a target's table gives something to has to be named where that is declared. A folder `targets` in another module
    is no concern of ours.
    """
    here = native.package_relative_label(":here")
    if here.package.startswith("targets/") and here == Label("//%s:here" % here.package):
        return [Label("//targets:__subpackages__")]
    return ["//visibility:public"]
