/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   remap SECONDS THREADS HELD [PLANT]: what our heap assumes of memory that the system gives, takes back and gives again, with several threads at once:
     - new pages are zeros, also at an address that another thread has just given back
     - what one thread wrote is what another reads after it took the block with an atomic exchange
     - nothing changes a block that somebody holds
   Each thread maps a block, looks for zeros, stamps every page and swaps the block with one of HELD shared places. What it gets out it
   checks and unmaps. It ends with status 1 at the first wrong word. PLANT makes one word wrong, `new` in a
   new page and `stamp` in a block that is held, to show that this is noticed. */
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
enum { PAGE = 16384, PLACES = 4096 };
typedef struct { uint64_t *at; size_t pages; uint64_t stamp; } block;
static _Atomic(block *) places[PLACES];
static atomic_ulong rounds, reused, wrong;
static _Atomic(uintptr_t) given[4096];
static time_t until;
static long held;
static const char *plant = "";
static void fail(const char *what, uint64_t *at, uint64_t found, uint64_t wanted) {
    wrong++; printf("WRONG %s at %p: %llx, not %llx\n", what, (void *)at, (unsigned long long)found, (unsigned long long)wanted); fflush(stdout); _exit(1);
}
static void check(block *it) {
    for (size_t p = 0; p < it->pages; p++) for (int w = 0; w < 2048; w += p % 3 ? 511 : 73) {
        uint64_t *at = it->at + p * 2048 + w, wanted = it->stamp ^ (uintptr_t)at;
        if (*at != wanted) fail("a stamp", at, *at, wanted);
    }
}
static void *work(void *number) {
    uint64_t seed = 88172645463325252ull * ((uintptr_t)number + 1);
    while (time(0) < until) {
        seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17;
        size_t pages = seed % 16 == 0 ? 256 + seed / 16 % 256 : 1 + seed / 16 % 12;
        uint64_t *at = mmap(0, pages * PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
        if (at == MAP_FAILED) { usleep(1000); continue; }
        if (atomic_load(&given[(uintptr_t)at / PAGE % 4096]) == (uintptr_t)at) reused++;
        block *new = malloc(sizeof *new); *new = (block){at, pages, seed};
        if (*plant == 'n' && rounds > 5000) at[0] = 1;
        for (size_t p = 0; p < pages; p++) for (int w = 0; w < 2048; w += p % 3 ? 511 : 73) {
            uint64_t *word = at + p * 2048 + w;
            if (*word) fail("a new page", word, *word, 0);
            *word = seed ^ (uintptr_t)word;
        }
        if (*plant == 's' && rounds > 5000) at[(pages - 1) * 2048] ^= 1;
        block *old = atomic_exchange_explicit(&places[(seed >> 40) % held], new, memory_order_acq_rel);
        rounds++;
        if (!old) continue;
        check(old); atomic_store(&given[(uintptr_t)old->at / PAGE % 4096], (uintptr_t)old->at);
        if (munmap(old->at, old->pages * PAGE)) fail("munmap", old->at, 0, 0);
        free(old);
    }
    return number;
}
int main(int count, char **words) {
    int threads = count > 2 ? atoi(words[2]) : 3; until = time(0) + (count > 1 ? atoi(words[1]) : 10);
    held = count > 3 ? atol(words[3]) : 16; if (held < 1 || held > PLACES) return 2;
    if (count > 4) plant = words[4];
    pthread_t all[64];
    for (long i = 0; i < threads && i < 64; i++) pthread_create(&all[i], 0, work, (void *)i);
    for (int i = 0; i < threads && i < 64; i++) pthread_join(all[i], 0);
    printf("REMAP %lu blocks with %ld held, %lu at an address that had just been given back, %lu wrong\n", rounds, held, reused, wrong);
    return wrong || rounds < 1000 || !reused;
}
