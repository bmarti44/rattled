# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What this target has of its own."""

load("//targets:cpu/arm64/table.bzl", "ARM64")
load("//targets:table.bzl", "target")

AARCH64_LINUX = target(
    name = "aarch64-linux",
    setting = "arm64_linux",
    processor = ARM64,
    system = "linux",
    files = {
        "//compiler/backend/abi/ffi/adapters": "//targets/aarch64-linux/adapters",
        "//compiler/backend/abi/ffi/hosted": "//targets/aarch64-linux/hosted",
        "//compiler/backend/build/plain:plain_build": "//targets/aarch64-linux/plain-build",
        "//compiler/backend/codegen/common/linked": "//targets/aarch64-linux/linked",
        "//compiler/backend/runtime": "//targets/aarch64-linux/runtime",
        "//compiler/proving/prover": "//targets/aarch64-linux/prover",
        "//compiler/syntax/expand:expansion": "//targets/aarch64-linux/expand",
    },
    logic = {"//targets/os/linux/calls": "LinuxCalls"},
)
