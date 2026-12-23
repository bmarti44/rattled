// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#define _GNU_SOURCE
#include <stdint.h>
#include <sys/mman.h>

#define FRAME_BYTES (64 << 20)

#define WINDOW_BYTES (4 << 20)

static __attribute__((noinline)) void write_to_large_frame(void) {
    volatile char frame[FRAME_BYTES];
    frame[0] = 1;
}

// Puts memory where the far end of a large frame will lie, and then writes only to that end. This returns if
// the write skipped the stack's guard.
uint32_t leap(void) {
    uintptr_t far_end = (uintptr_t)__builtin_frame_address(0) - FRAME_BYTES;
    void *window = (void *)((far_end - WINDOW_BYTES / 2) & ~(uintptr_t)4095);
    int flags = MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE;
    if (mmap(window, WINDOW_BYTES, PROT_READ | PROT_WRITE, flags, -1, 0) != window) return 2;

    write_to_large_frame();
    return 1;
}
