# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What ARM64 has of its own on every system."""

load("//targets:table.bzl", "processor")

ARM64 = processor(
    name = "arm64",
    files = {
        "//compiler/backend/codegen": "//targets/cpu/arm64/codegen",
        "//compiler/backend/codegen/common/interface:o3_interface": "//targets/cpu/arm64/interface",
        "//compiler/backend/codegen/optimizing/worker:o3_worker": "//targets/cpu/arm64/optimizing",
        "//compiler/backend/codegen/quick:flat": "//targets/cpu/arm64/quick",
        "//compiler/backend/link": "//targets/cpu/arm64/link",
        "//compiler/backend/x86/assembler": "//targets/cpu/arm64/assembler",
        "//library/std": "//targets/cpu/arm64/std",
    },
    deps = {
        "//compiler/backend/codegen": [
            "//targets/cpu/arm64/linking:arm64_linking",
            "//targets/cpu/arm64/loading:arm64_loading",
        ],
        "//compiler/backend/codegen/common/interface:o3_interface": ["//targets/cpu/arm64/theory:arm64_theory"],
    },
    logic = {"//targets/cpu/arm64/model": "Arm64"},
    crates = [
        "//targets/cpu/arm64/backed:arm64_backed",
        "//targets/cpu/arm64/instructions:arm64_instructions",
        "//targets/cpu/arm64/linking:arm64_linking",
        "//targets/cpu/arm64/loading:arm64_loading",
        "//targets/cpu/arm64/operands:arm64_operands",
        "//targets/cpu/arm64/theory:arm64_theory",
        "//targets/cpu/arm64/witness:arm64_witness",
    ],
)
