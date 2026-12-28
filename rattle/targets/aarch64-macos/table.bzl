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
        "//compiler/interpreter": "//targets/aarch64-macos/interpreter",
        "//compiler/proving/prover": "//targets/aarch64-macos/prover",
        "//compiler/syntax/expand:expansion": "//targets/aarch64-macos/expand",
    },
    # A compiler for macOS is built on Linux, with Linux's.
    files_where_it_runs = {
        "//compiler/cli/sparse:sparse_file": "//targets/os/macos/sparse",
        "//library/std": "//targets/os/macos/std",
    },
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
            # The text of logic/linux/table lies here. call_table.bzl there copies it from the repository's x86-model/, and takes
            # only the files that model.lock has the sums of. macOS needs it since its rows say a buffer's length and a result
            # in the table's terms (`Extent`, `Result`), and since logic/linux/calls, whose meanings they share, imports the rest.
            "@call_table",
            "logic/linux/calls",
            "logic/linux/table",
            "logic/macos/calls",
            "logic/macos/signatures",
            "targets/os/macos/calls",
        ],
    ),
    crates = [
        "//targets/aarch64-macos/hosted:macos_hosted",
        "//targets/aarch64-macos/join:macos_join",
        "//targets/aarch64-macos/loaded:macos_loaded",
        "//targets/aarch64-macos/program:macos_program",
        "//targets/aarch64-macos/routines:macos_routines",
        "//targets/aarch64-macos/tests/start",
        "//targets/aarch64-macos/thread_calls:macos_thread_calls",
        "//targets/aarch64-macos/threads:macos_threads",
        "//targets/aarch64-macos/verified",
        "//targets/os/macos/macho/reads:arm64_macho_reads",
        "//targets/os/macos/macho/tests:writer",
        "//targets/os/macos/macho:arm64_macho",
    ],
)
