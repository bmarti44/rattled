<!-- By the Rattled project. -->
<!-- SPDX-License-Identifier: Apache-2.0 -->

# What it costs on ARM64 to order every load

Measured for Phase 9 on 2026-12-27, on real programs of the baseline generator. Processor time against the plain build, medians. All variants also have `DMB ISH` before each `CASAL` and each system call. The scripts are on branch `arm64-ordered-measure`, folder `trial/`. A letter names each variant there.

| Loads | Neoverse N2, programs | Range | Neoverse N2, loops in C | Apple M1, loops in C |
|---|---|---|---|---|
| D. `LDR` and `DMB ISHLD` behind each | 4.55 | 1.41–7.47 | 5.37 | 2.17 |
| S. Frame plain, the barrier behind the others | 1.78 | 1.05–3.82 | 1.99 | 1.25 |
| L. Frame `LDAPUR` if 8 bytes, the barrier behind the others | 1.82 | 1.03–3.82 | – | – |
| A. `LDAPUR` for each, no check | – (bus errors) | – | 1.00 | 4.02 |
| C. Address checked, then `LDAPUR`, or `LDR` and `DMB ISHLD` if it isn't aligned | 1.46 | 1.10–2.19 | 1.30 | 3.78 |
| **F. As C, but no check for a load from the frame at an aligned offset** | **1.09** | **1.00–1.46** | **1.01** | **4.02** |
| G. Frame plain, the others as in C | 1.08 | 1.00–1.46 | 1.01 | 1.29 |

- **Runs on GitHub:** D, S and L in 52047752824 (47 programs; L 42, as five died of unaligned accesses). A, C, F and G in 52059476305 (45 programs, and the loops on Neoverse). The M1 is a Mac on a desk, without a run. No real program has been measured on an Apple processor.
- **S and G aren't sound as they stand:** they need a proof that no other thread looks at a frame.
- **Stores:** plain stores stay plain (`STUR`) in all variants, atomic ones are `STLR`. The proof about threads allows that: a plain store may pass older ones (`Permits` in `threads/src/Buffers.antt` asks a store to be in order only for atomic rights, and `flushes_early` lets the others land).
- **Wide loads** of 32 bytes, two `Q` registers, have one `DMB ISHLD` for each pair in all variants. They are 0.1 % of the loads. Floats go through integer registers.
- **Not measured:** the compiler on a crate, as the script failed.

**Which loads need the check.** In compress, decompress and `exprc`, 89 % come from the frame at an aligned offset, 2 % are single bytes, and 9 % others were aligned. Loads without a type, pieces of copies and comparisons, are 0.4 % (tests: median 2.6 %, at most 22 %). The two ray tracers have no counts. The build that counts keeps its numbers in `V18` to `V26`, and a register of 32 bytes has its upper half 16 numbers higher, so it spoils `YMM2` to `YMM10`. The ray tracer then aborts, with `UDF`. It runs correctly in rows C, F and G, whose code touches no vector register. About 0.1 % really weren't aligned. So nearly all checks could go if the small machine's `Load` had the alignment that MIR knows. That is a step of its own, for the proof of F.

**What F needs of the processor:** FEAT_LRCPC2, which Linux shows as [`HWCAP_ILRCPC`](https://docs.kernel.org/arch/arm64/elf_hwcaps.html). A program's check at its start asks only for LSE and FlagM (`targets/aarch64-linux/runtime/src/checks.rt`), so it has to ask for this one too.
