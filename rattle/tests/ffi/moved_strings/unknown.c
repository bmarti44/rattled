// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <stddef.h>
#include <stdint.h>
#include <sys/auxv.h>

// Takes the place of libc's, and knows nothing of the stack, which is what this tests. On ARM64 a program also asks it
// which instructions the processor has and how large a page is. With no answer it rightly refuses to start, and never
// gets to look for the stack's end. So those two get the answers of a machine that can run it.
unsigned long getauxval(unsigned long key) {
#ifdef __aarch64__
    if (key == AT_HWCAP) return HWCAP_ATOMICS | HWCAP_FLAGM;
    if (key == AT_PAGESZ) return 4096;
#endif
    return 0;
}

size_t depth(void) { return SIZE_MAX; }
