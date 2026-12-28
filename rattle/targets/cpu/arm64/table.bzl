# By the Rattled project.
# SPDX-License-Identifier: Apache-2.0

"""What ARM64 has of its own on every system."""

load("//targets:table.bzl", "processor")

ARM64 = processor(
    name = "arm64",
    files = {
        "//compiler/backend/codegen": "//targets/cpu/arm64/codegen",
        "//compiler/backend/codegen/common/interface:o3_interface": "//targets/cpu/arm64/interface",
        "//compiler/backend/codegen/optimizing/emit:o3_emit": "//targets/cpu/arm64/emit",
        "//compiler/backend/codegen/optimizing/passes:o3_passes": "//targets/cpu/arm64/passes",
        "//compiler/backend/codegen/optimizing/x86/assemble:x64_assemble": "//targets/cpu/arm64/assemble",
        "//compiler/backend/codegen/optimizing/x86/select:x64_select": "//targets/cpu/arm64/select",
        "//compiler/backend/codegen/quick:flat": "//targets/cpu/arm64/quick",
        "//compiler/backend/link": "//targets/cpu/arm64/link",
        "//compiler/backend/x86/assembler": "//targets/cpu/arm64/assembler",
        "//compiler/backend/x86/encode:x64_encode": "//targets/cpu/arm64/encode",
        "//library/std": "//targets/cpu/arm64/std",
    },
    deps = {
        "//compiler/backend/codegen": [
            "//targets/cpu/arm64/linking:arm64_linking",
            "//targets/cpu/arm64/loading:arm64_loading",
        ],
        "//compiler/backend/codegen/common/interface:o3_interface": ["//targets/cpu/arm64/theory:arm64_theory"],
        "//compiler/backend/codegen/optimizing/emit:o3_emit": ["//compiler/backend/x86/encode:x64_encode"],
        "//compiler/backend/codegen/optimizing/passes:o3_passes": ["//compiler/backend/x86/assembler"],
    },
    logic = {"//targets/cpu/arm64/model": "Arm64"},
    crates = [
        "//targets/cpu/arm64/backed:arm64_backed",
        "//targets/cpu/arm64/linking:arm64_linking",
        "//targets/cpu/arm64/loading:arm64_loading",
        "//targets/cpu/arm64/operands:arm64_operands",
        "//targets/cpu/arm64/theory:arm64_theory",
        "//targets/cpu/arm64/witness:arm64_witness",
    ],
)
