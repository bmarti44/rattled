/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   signals FILE: which signal macOS sends for each kind of bad access, one line each. FILE is made, and may be removed afterwards.
   The step that crashed got SIGSEGV. The kinds that don't give that one are ruled out. A guard counts as the main
   thread's stack for macOS if it lies below that, whoever touches it. */
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
static const char *file;
static int deeper(int depth) { volatile char room[4096]; room[depth % 4096] = 1; return deeper(depth + 1) + room[(depth + 7) % 4096]; }
static void *overflow(void *none) { deeper(0); return none; }
static void *touch(void *at) { return (void *)(uintptr_t)*(volatile char *)at; }
static void try(const char *name, int kind) {
    fflush(stdout);
    pid_t child = fork();
    if (!child) {
        size_t size = 1 << 20;
        char *start = mmap(0, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
        volatile char *at = start;
        if (start == MAP_FAILED) _exit(9);
        switch (kind) {
        case 0: munmap(start, size); break;
        case 1: at = 0; break;
        case 2: at = (char *)0xDFDFDFDFDFDFDFDFull; break;
        case 3: at = (char *)0x0000DFDFDFDFDFDFull; break;
        case 4: mprotect(start, size, PROT_NONE); break;
        case 5: mprotect(start, size, PROT_READ); at[0] = 1; break;
        case 6: at = mmap(0, size, PROT_READ, MAP_SHARED, open(file, O_RDWR | O_CREAT | O_TRUNC, 0600), 0); break; /* past its end */
        case 7: __asm__ volatile("br %0" :: "r"(start)); break;
        case 8: __asm__ volatile("brk #1"); break;
        case 9: overflow(0); break;
        case 10: { pthread_t other; pthread_create(&other, 0, overflow, 0); pthread_join(other, 0); break; }
        case 11: { /* another thread reads just below the main thread's stack */
            char *low = (char *)pthread_get_stackaddr_np(pthread_self()) - pthread_get_stacksize_np(pthread_self());
            pthread_t other; pthread_create(&other, 0, touch, low - 65536); pthread_join(other, 0); break; }
        }
        char found = at[4096];
        _exit(found != 0);
    }
    int status;
    waitpid(child, &status, 0);
    printf("signal: %s -> %s\n", name, WIFSIGNALED(status) ? strsignal(WTERMSIG(status)) : "none");
}
int main(int count, char **words) {
    if (count != 2) return 2;
    file = words[1];
    try("an address that isn't mapped any more", 0); try("null and a little more", 1); try("no valid address", 2);
    try("an address above the process's space", 3);
    try("the main thread's stack is full", 9); try("another thread reads below the main thread's stack", 11); try("another thread's stack is full", 10);
    try("a page without rights, as below our own stacks", 4); try("a write to a page that is only for reading", 5);
    try("a page that the system can't supply", 6); try("a jump into data", 7); try("a breakpoint, as our runtime ends", 8);
}
