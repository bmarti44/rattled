/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   Reads memory that isn't mapped any more, on a second thread, to see that the trial would catch a crash. That thread and a third one
   have known values in all vector registers then: vN has the thread's number, 1 or 2, then N in the upper half, and the same with
   another 1 in the lower half. known.py checks them. */
#include <pthread.h>
#include <stdatomic.h>
#include <sys/mman.h>

#define FILL \
    "ldp q0, q1, [%0]\n ldp q2, q3, [%0, #32]\n ldp q4, q5, [%0, #64]\n ldp q6, q7, [%0, #96]\n" \
    "ldp q8, q9, [%0, #128]\n ldp q10, q11, [%0, #160]\n ldp q12, q13, [%0, #192]\n ldp q14, q15, [%0, #224]\n" \
    "ldp q16, q17, [%0, #256]\n ldp q18, q19, [%0, #288]\n ldp q20, q21, [%0, #320]\n ldp q22, q23, [%0, #352]\n" \
    "ldp q24, q25, [%0, #384]\n ldp q26, q27, [%0, #416]\n ldp q28, q29, [%0, #448]\n ldp q30, q31, [%0, #480]\n"

static _Alignas(16) unsigned long long known[2][64];
static atomic_int holds;

static void *hold(void *unused) {
    (void)unused;
    __asm__ volatile(FILL "stlr %w2, [%1]\n 1: b 1b" : : "r"(known[1]), "r"(&holds), "r"(1) : "memory"); /* till the process ends */
    return 0;
}

static void *bad(void *unused) {
    (void)unused;
    while (!atomic_load(&holds)) {}
    char *page = mmap(0, 65536, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    munmap(page, 65536);
    __asm__ volatile(FILL "ldrb w9, [%1]" : : "r"(known[0]), "r"(page) : "memory", "x9");
    return 0;
}

int main(void) {
    for (int thread = 0; thread < 2; thread++)
        for (int index = 0; index < 32; index++) {
            known[thread][2 * index + 1] = (thread + 1ull) << 32 | index;
            known[thread][2 * index] = 1ull << 60 | (thread + 1ull) << 32 | index;
        }
    pthread_t threads[2];
    pthread_create(&threads[0], 0, hold, 0);
    pthread_create(&threads[1], 0, bad, 0);
    pthread_join(threads[1], 0);
    return 0;
}
