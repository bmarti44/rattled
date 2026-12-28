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
    crates = [
        "//targets/aarch64-linux/alone:linux_alone",
        "//targets/aarch64-linux/answers:linux_answers",
        "//targets/aarch64-linux/backed:arm64_linux_backed",
        "//targets/aarch64-linux/join:linux_join",
        "//targets/aarch64-linux/kernel:linux_kernel",
        "//targets/aarch64-linux/program:linux_program",
        "//targets/aarch64-linux/routines:arm64_linux_routines",
        "//targets/aarch64-linux/serving:linux_serving",
        "//targets/aarch64-linux/start:linux_start",
        "//targets/aarch64-linux/tests/calls",
        "//targets/aarch64-linux/tests/far_calls",
        "//targets/aarch64-linux/tests/hello",
        "//targets/aarch64-linux/tests:compiler",
        "//targets/aarch64-linux/thread_calls:linux_thread_calls",
        "//targets/aarch64-linux/threads:linux_threads",
        "//targets/aarch64-linux/verified",
        "//targets/os/linux/loaded:arm64_linux_loaded",
        "//targets/os/linux/loads:arm64_linux_loads",
    ],
)
