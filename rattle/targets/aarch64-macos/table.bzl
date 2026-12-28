# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What this target has of its own."""

load("//targets:cpu/arm64/table.bzl", "ARM64")
load("//targets:table.bzl", "calls", "target")

AARCH64_MACOS = target(
    name = "aarch64-macos",
    setting = "macos",
    processor = ARM64,
    system = "macos",
    files = {
        "//compiler/backend/abi/ffi/adapters": "//targets/aarch64-macos/adapters",
        "//compiler/backend/abi/ffi/foreign": "//targets/aarch64-macos/foreign",
        "//compiler/backend/abi/ffi/hosted": "//targets/aarch64-macos/hosted-code",
        "//compiler/backend/build/plain:plain_build": "//targets/aarch64-macos/plain-build",
        "//compiler/backend/codegen/common/linked": "//targets/aarch64-macos/linked",
        "//compiler/backend/link": "//targets/aarch64-macos/link",
        "//compiler/backend/runtime": "//targets/aarch64-macos/runtime",
        "//compiler/cli/executable:executable_file": "//targets/aarch64-macos/executable",
        "//compiler/proving/prover": "//targets/aarch64-macos/prover",
        "//compiler/syntax/expand:expansion": "//targets/aarch64-macos/expand",
    },
    # A compiler for macOS is built on Linux, with Linux's.
    files_where_it_runs = {"//library/std": "//targets/os/macos/std"},
    deps = {
        "//compiler/backend/abi/ffi/hosted": ["//targets/os/macos/macho:arm64_macho"],
        "//compiler/cli/executable:executable_file": [
            "//compiler/backend/runtime",
            "//targets/os/macos/macho:arm64_macho",
        ],
    },
    logic = {"//logic/macos/calls": "RattleMacos"},
    calls = calls(
        library = "//targets/os/macos/calls",
        needs = {
            "//logic/macos/calls": "RattleMacos",
            "//logic/macos/signatures": "RattleMacosSignatures",
        },
        host = {"//logic/macos/host": "RattleMacosHost"},
        # Linux's table and signatures are in every target's logic, since others import them too.
        read = [
            "logic/linux/calls",
            "logic/linux/table",
            "logic/macos/calls",
            "logic/macos/signatures",
            "targets/os/macos/calls",
        ],
    ),
)
