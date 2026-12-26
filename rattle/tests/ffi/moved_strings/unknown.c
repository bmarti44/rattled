// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#include <stddef.h>
#include <stdint.h>

// Takes the place of libc's, and knows nothing.
unsigned long getauxval(unsigned long key) { return 0; }

size_t depth(void) { return SIZE_MAX; }
