// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

#define _GNU_SOURCE
#include <stddef.h>
#include <sys/mman.h>
#include <unistd.h>

// Nothing can be read behind the one string that all pointers lead to.
__attribute__((constructor)) static void before_main(int argc, char **argv, char **envp) {
    size_t page = sysconf(_SC_PAGESIZE);
    char *pages = mmap(NULL, 2 * page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (pages == MAP_FAILED || mprotect(pages + page, page, PROT_NONE) != 0) _exit(77);

    char *last = pages + page - sizeof "X=";
    last[0] = 'X';
    last[1] = '=';
    for (int i = 0; i < argc; i++) argv[i] = last;
    for (int i = 0; envp[i]; i++) envp[i] = last;
}

size_t depth(void) { return 6 << 20; }
