/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   stack.c: a library for DYLD_INSERT_LIBRARIES that says how much of the main thread's stack a program uses at most. Before `main` it
   fills the stack below itself with a pattern, and when the process exits it looks how far down that was overwritten. Our runtime
   keeps a page without rights in there: C's functions have what is above it, and the program's own stack is below, with its thread
   locals at that one's lower end. What a function
   takes but never writes isn't seen. The answer goes to the file STACK_AT. */
#include <fcntl.h>
#include <mach/mach.h>
#include <mach/mach_vm.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
enum { PAGE = 16384, WORDS = PAGE / 8 };
static const uint64_t PATTERN = 0x5AFE57AC5AFE57ACull;
static uintptr_t low, top;
static void look(void) {
    static uint64_t page[WORDS];
    const char *name = getenv("STACK_AT");
    int out = name ? open(name, O_WRONLY | O_CREAT | O_APPEND, 0600) : 2;
    /* From the top down. `used` is what lies above the first page that nobody touched, and `free` how far it is untouched from there. */
    uintptr_t end = top, used = 0, free = 0;
    unsigned long below = 0, part = 0;
    for (uintptr_t at = top - PAGE;; at -= PAGE) {
        mach_vm_size_t got = 0;
        int readable = at >= low && !mach_vm_read_overwrite(mach_task_self(), at, PAGE, (mach_vm_address_t)page, &got) && got == PAGE;
        if (readable) {
            int first = 0;
            unsigned long written = 0;
            for (int w = WORDS; w-- > 0;) if (page[w] != PATTERN) { written++; first = w; }
            if (written && !free) used = end - at - 8 * first;
            else if (written) below += written;
            else if (!below) free += PAGE;
            continue;
        }
        if (end > at + PAGE)
            dprintf(out, "stack: part %lu from the top has %lu KiB: %.1f KiB in use at most, then %lu KiB that nobody touched, and %lu words written below those\n",
                    ++part, (end - at - PAGE) >> 10, used / 1024.0, free >> 10, below);
        if (at < low) break;
        end = at; used = free = below = 0;
    }
}
__attribute__((constructor, noinline)) static void fill(void) {
    if (!pthread_main_np()) return;
    top = (uintptr_t)pthread_get_stackaddr_np(pthread_self()); low = top - pthread_get_stacksize_np(pthread_self());
    if (low % PAGE || top % PAGE) { fprintf(stderr, "stack: it isn't made of whole pages\n"); _exit(98); }
    atexit(look);
    for (volatile uint64_t *at = (void *)low; (uintptr_t)at < (uintptr_t)__builtin_frame_address(0) - 1024; at++) *at = PATTERN;
}
