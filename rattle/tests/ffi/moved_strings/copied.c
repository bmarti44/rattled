// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <stdint.h>
#include <string.h>

// All strings are on the heap then, which is below the stack.
__attribute__((constructor)) static void before_main(int argc, char **argv, char **envp) {
    for (int i = 0; i < argc; i++) argv[i] = strdup(argv[i]);
    for (int i = 0; envp[i]; i++) envp[i] = strdup(envp[i]);
}

size_t depth(void) { return SIZE_MAX; }
