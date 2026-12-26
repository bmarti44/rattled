// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <sys/resource.h>

unsigned char descend(void);

// With an argument, there is no memory for what the library needs before its first call. `r15`, which is `x15` on ARM64,
// is C's until then, and has an address above the stack pointer, as if that were below a limit.
int main(int count, char **arguments) {
    (void)arguments;
    if (count > 1) {
        const struct rlimit none = {0, 0};
        if (setrlimit(RLIMIT_AS, &none)) return 1;
#ifdef __aarch64__
        register char *above __asm__("x15") = (char *)__builtin_frame_address(0) + 4096;
        __asm__ volatile("blr %1" : "+r"(above) : "r"(descend) : "x0", "x1", "x2", "x3", "x4", "x5", "x6", "x7", "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x16", "x17", "x18", "x30", "memory", "cc");
#else
        register char *above __asm__("r15") = (char *)__builtin_frame_address(0) + 4096;
        __asm__ volatile("call *%0" : : "a"(descend), "r"(above) : "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11", "memory", "cc");
#endif
    }
    return descend();
}
