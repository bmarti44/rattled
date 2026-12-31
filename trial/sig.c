/* By the Rattled project. SPDX-License-Identifier: Apache-2.0
   Reads memory that isn't mapped any more, on a second thread, to see that the trial would catch a crash. */
#include <pthread.h>
#include <sys/mman.h>
static void *bad(void *unused) {
    (void)unused;
    char *page = mmap(0, 65536, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    munmap(page, 65536);
    return (void *)(long)*(volatile char *)page;
}
int main(void) {
    pthread_t thread;
    pthread_create(&thread, 0, bad, 0);
    pthread_join(thread, 0);
    return 0;
}
