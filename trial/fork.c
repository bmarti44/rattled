// TRIAL. What a fork of a process costs that holds much memory while one other thread is parked, as a prover that keeps running would.
// The child starts a thread of its own, writes to a share of the pages, and ends.
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#ifdef __linux__
#include <sys/prctl.h>
#endif

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t never = PTHREAD_COND_INITIALIZER;
static void *parked(void *it) { pthread_mutex_lock(&lock); for (;;) pthread_cond_wait(&never, &lock); return it; }
static void *helper(void *it) { char *own = malloc(100000); memset(own, 1, 100000); free(own); return it; }
static int by_size(const void *a, const void *b) { double d = *(double *)a - *(double *)b; return (d > 0) - (d < 0); }

int main(void) {
#ifdef __linux__
    prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0); // as AnTT does
#endif
    size_t page = getpagesize(), sizes[] = {700, 1500, 3000};
    int shares[] = {0, 2, 10, 30};
    pthread_t other;
    pthread_create(&other, 0, parked, 0);
    for (int s = 0; s < 3; s++) {
        size_t length = sizes[s] << 20;
        char *held = mmap(0, length, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
        if (held == MAP_FAILED) return 1;
        for (size_t at = 0; at < length; at += page) held[at] = 1;
        for (int w = 0; w < 4; w++) {
            double forks[15], all[15], writes[15];
            for (int round = 0; round < 15; round++) {
                int ends[2];
                if (pipe(ends)) return 1;
                double start = now();
                pid_t child = fork();
                if (child < 0) { perror("fork"); return 1; }
                if (!child) {
                    pthread_t own;
                    if (pthread_create(&own, 0, helper, 0) || pthread_join(own, 0)) _exit(2);
                    double begun = now();
                    if (shares[w]) for (size_t at = 0; at < length; at += page * 100 / shares[w]) held[at] = 2;
                    double took = now() - begun;
                    _exit(write(ends[1], &took, sizeof took) != sizeof took);
                }
                forks[round] = now() - start;
                int status;
                waitpid(child, &status, 0);
                all[round] = now() - start;
                if (status || read(ends[0], &writes[round], sizeof(double)) != sizeof(double)) { printf("the child failed: %d\n", status); return 1; }
                close(ends[0]); close(ends[1]);
            }
            qsort(forks, 15, sizeof(double), by_size); qsort(all, 15, sizeof(double), by_size); qsort(writes, 15, sizeof(double), by_size);
            printf("%4zu MiB held, the child writes to %2d%% of the pages: fork %.1f ms, writing %.1f ms, until it has ended %.1f ms (medians of 15)\n",
                   sizes[s], shares[w], forks[7], writes[7], all[7]);
        }
        munmap(held, length);
    }
    return 0;
}
