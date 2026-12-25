/* By the Rattled project.
   SPDX-License-Identifier: Apache-2.0 */

#include <stdio.h>

int twice(int);

int main(void) { return printf("started\n") == 8 && twice(21) == 42 ? 0 : 1; }
