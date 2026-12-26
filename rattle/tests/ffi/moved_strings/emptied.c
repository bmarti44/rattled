// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <stddef.h>

// The strings of the variables are still on the stack, but no pointer leads there.
__attribute__((constructor)) static void before_main(int argc, char **argv, char **envp) { envp[0] = NULL; }

size_t depth(void) { return 6 << 20; }
