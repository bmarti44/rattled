// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <sys/resource.h>

unsigned char descend(void);

// With an argument, there is no memory for what the library needs before its first call. `r15` is C's until then, and has
// an address above the stack pointer, as if that were below a limit.
int main(int count, char **arguments) {
    (void)arguments;
    if (count > 1) {
        const struct rlimit none = {0, 0};
        if (setrlimit(RLIMIT_AS, &none)) return 1;
        register char *above __asm__("r15") = (char *)__builtin_frame_address(0) + 4096;
        __asm__ volatile("call *%0" : : "a"(descend), "r"(above) : "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11", "memory", "cc");
    }
    return descend();
}
