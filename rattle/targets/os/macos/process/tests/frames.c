// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: it also calls what protects a page, what waits, what starts and ends a thread, and what
// takes a list of buffers. Each call has to succeed or to fail as it is meant to, and none can reach past the bound, not even
// to read. It compiles only on GitHub's Macs.
//
// How much stack each function of libSystem that a program may call uses below SP, and whether it keeps X19 to X29 and D8
// to D15, and the floating-point mode, as `../src/Calls.antt` and `../src/Theorem.antt`'s `frame_room_bound` say. Each
// call does real work: a file that exists, a socket that is connected, a directory with entries. It is a sample all the
// same: the same function may take more in another case.
#ifndef ON_GITHUBS_MACS
#error "this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml"
#endif
#include <sched.h>
#include <sys/random.h>
#include <sys/resource.h>
#include <errno.h>
#include <fcntl.h>
#include <libproc.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/attr.h>
#include <sys/event.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <termios.h>
#include <time.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <util.h>

// From <os/os_sync_wait_on_address.h>, which older SDKs don't have.
int os_sync_wait_on_address(void *at, uint64_t value, size_t size, uint32_t flags);
int os_sync_wait_on_address_with_timeout(void *at, uint64_t value, size_t size, uint32_t flags, uint32_t clock, uint64_t ns);
int os_sync_wake_by_address_any(void *at, size_t size, uint32_t flags);
int os_sync_wake_by_address_all(void *at, size_t size, uint32_t flags);

long measure(void *function, const long arguments[8], void *stack_top, long *changed);
void *note_start(void *noted);

#define PAGE 16384
#define BOUND 16384
static unsigned char *stack;  // BOUND bytes, below them a page that can't be reached, and above them one for the trampoline
static int failures = 0;
static long deepest = 0;

static long depth(const unsigned char *sp) {
    for (const unsigned char *at = stack; at < sp; at++) {
        if (*at != 0xa5) return sp - at;
    }
    return 0;
}

// A new thread's SP and floating-point mode at its first instruction, then where its stack ends, its size, where its record and
// its `errno` are, and that it's done
enum { SP, MODE, TOP, SIZE, RECORD, ERRNO, DONE, NOTES };

// `note_start` goes on here.
void *rest_of_thread(long *noted) {
    noted[TOP] = (long)pthread_get_stackaddr_np(pthread_self());
    noted[SIZE] = pthread_get_stacksize_np(pthread_self());
    noted[RECORD] = (long)pthread_self();
    noted[ERRNO] = (long)&errno;
    __atomic_store_n(&noted[DONE], 1, __ATOMIC_RELEASE);
    return 0;
}

static void *exit_on_stack(void *unused) {
    (void)unused;
    long arguments[8] = {0}, changed;
    measure((void *)pthread_exit, arguments, stack + BOUND + 32, &changed);
    return (void *)1;  // it came back
}

static void try(const char *name, int fails, void *function, long a0, long a1, long a2, long a3, long a4, long a5, long s0,
                long s1) {
    long arguments[8] = {a0, a1, a2, a3, a4, a5, s0, s1};
    memset(stack, 0xa5, BOUND);
    // If a function goes past the bound, this name is the last thing that is printed.
    printf("%-22s ", name);
    fflush(stdout);
    // The trampoline keeps 32 bytes of its own at the top: the caller's SP, then the two arguments on the stack.
    unsigned char *sp = stack + BOUND;
    long changed = 0;
    long result = measure(function, arguments, sp + 32, &changed);
    long used = depth(sp);
    if (used > deepest) deepest = used;
    // The arguments on the stack are the function's to change, by Apple's convention, but the model says that
    // nothing at SP or above changes.
    long kept[2];
    memcpy(kept, sp, sizeof kept);
    int args_changed = kept[0] != s0 || kept[1] != s1;
    // Each of these gives -1, as a C `int`, if it fails.
    int unmeant = ((int)result == -1) != fails;
    if (changed != 0 || args_changed || unmeant) failures++;
    printf("%6ld bytes  result %-6ld %s%s%s\n", used, result, changed ? "DIDN'T KEEP ITS REGISTERS " : "",
           args_changed ? "CHANGED ITS ARGUMENTS ON THE STACK " : "", unmeant ? "NOT THE RESULT THAT IT WAS MEANT TO HAVE" : "");
}

#define T(name, fn, ...) try(name, 0, (void *)(fn), __VA_ARGS__)
#define FAILS(name, fn, ...) try(name, 1, (void *)(fn), __VA_ARGS__)
#define L(x) ((long)(x))

int main(void) {
    unsigned char *room = mmap(0, PAGE + BOUND + PAGE, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    if (room == MAP_FAILED || mprotect(room, PAGE, PROT_NONE)) return 2;
    stack = room + PAGE;
    char dir[] = "/tmp/frames.XXXXXX";
    if (!mkdtemp(dir)) return 2;
    if (chdir(dir)) return 2;
    int d = open(".", O_RDONLY | O_DIRECTORY);
    static char buffer[65536], other[65536];
    memset(buffer, 'x', sizeof buffer);
    for (int i = 0; i < 20; i++) { char n[16]; snprintf(n, sizeof n, "f%d", i); close(open(n, O_CREAT | O_WRONLY, 0644)); }

    T("openat", openat, AT_FDCWD, L("data"), O_CREAT | O_RDWR | O_CLOEXEC | O_NOCTTY, 0, 0, 0, 0644, 0);
    int f = open("data", O_RDWR);
    T("write", write, f, L(buffer), sizeof buffer, 0, 0, 0, 0, 0);
    T("pwrite", pwrite, f, L(buffer), 4096, 4096, 0, 0, 0, 0);
    T("lseek", lseek, f, 0, SEEK_SET, 0, 0, 0, 0, 0);
    T("read", read, f, L(other), sizeof other, 0, 0, 0, 0, 0);
    T("pread", pread, f, L(other), 4096, 100, 0, 0, 0, 0);
    struct iovec from[3] = {{buffer, 100}, {0, 0}, {buffer, 4096}}, into[3] = {{other, 100}, {0, 0}, {other + 100, 4096}};
    T("pwritev", pwritev, f, L(from), 3, 100, 0, 0, 0, 0);
    T("preadv", preadv, f, L(into), 3, 100, 0, 0, 0, 0);
    lseek(f, 0, SEEK_SET);
    T("writev", writev, f, L(from), 3, 0, 0, 0, 0, 0);
    T("readv", readv, f, L(into), 3, 0, 0, 0, 0, 0);
    struct stat st;
    T("fstat", fstat, f, L(&st), 0, 0, 0, 0, 0, 0);
    T("fstatat", fstatat, AT_FDCWD, L("data"), L(&st), 0, 0, 0, 0, 0);
    T("fsync", fsync, f, 0, 0, 0, 0, 0, 0, 0);
    T("ftruncate", ftruncate, f, 1000, 0, 0, 0, 0, 0, 0);
    T("flock", flock, f, LOCK_EX, 0, 0, 0, 0, 0, 0);
    T("fchmod", fchmod, f, 0600, 0, 0, 0, 0, 0, 0);
    T("fchmodat", fchmodat, AT_FDCWD, L("data"), 0644, 0, 0, 0, 0, 0);
    T("fchown", fchown, f, getuid(), getgid(), 0, 0, 0, 0, 0);
    T("fchownat", fchownat, AT_FDCWD, L("data"), getuid(), getgid(), 0, 0, 0, 0);
    struct timespec times[2] = {{0, UTIME_NOW}, {0, UTIME_NOW}};
    T("futimens", futimens, f, L(times), 0, 0, 0, 0, 0, 0);
    T("utimensat", utimensat, AT_FDCWD, L("data"), L(times), 0, 0, 0, 0, 0);
    T("fcntl getfl", fcntl, f, F_GETFL, 0, 0, 0, 0, 0, 0);
    T("fcntl setfd", fcntl, f, F_SETFD, 0, 0, 0, 0, FD_CLOEXEC, 0);
    T("fcntl getpath", fcntl, f, F_GETPATH, 0, 0, 0, 0, L(other), 0);
    T("fcntl fullfsync", fcntl, f, F_FULLFSYNC, 0, 0, 0, 0, 0, 0);
    T("fcntl dupfd_cloexec", fcntl, f, F_DUPFD_CLOEXEC, 0, 0, 0, 0, 10, 0);
    T("mkdirat", mkdirat, AT_FDCWD, L("sub"), 0755, 0, 0, 0, 0, 0);
    T("symlinkat", symlinkat, L("data"), AT_FDCWD, L("link"), 0, 0, 0, 0, 0);
    T("readlinkat", readlinkat, AT_FDCWD, L("link"), L(other), 4096, 0, 0, 0, 0);
    T("linkat", linkat, AT_FDCWD, L("data"), AT_FDCWD, L("hard"), 0, 0, 0, 0);
    T("renameat", renameat, AT_FDCWD, L("hard"), AT_FDCWD, L("hard2"), 0, 0, 0, 0);
    T("renameatx_np", renameatx_np, AT_FDCWD, L("hard2"), AT_FDCWD, L("hard3"), 0, 0, 0, 0);
    T("unlinkat", unlinkat, AT_FDCWD, L("hard3"), 0, 0, 0, 0, 0, 0);
    struct attrlist attributes = {ATTR_BIT_MAP_COUNT, 0, ATTR_CMN_RETURNED_ATTRS | ATTR_CMN_NAME | ATTR_CMN_OBJTYPE, 0, 0, 0, 0};
    T("getattrlistbulk", getattrlistbulk, d, L(&attributes), L(other), sizeof other, 0, 0, 0, 0);
    T("fchdir", fchdir, d, 0, 0, 0, 0, 0, 0, 0);
    T("chdir", chdir, L(dir), 0, 0, 0, 0, 0, 0, 0);
    int pipes[2];
    T("pipe", pipe, L(pipes), 0, 0, 0, 0, 0, 0, 0);
    write(pipes[1], "hi", 2);
    struct pollfd polled[2] = {{pipes[0], POLLIN, 0}, {pipes[1], POLLOUT, 0}};
    T("poll", poll, L(polled), 2, 0, 0, 0, 0, 0, 0);
    T("kqueue", kqueue, 0, 0, 0, 0, 0, 0, 0, 0);
    int k = kqueue();
    struct kevent change, event;
    EV_SET(&change, pipes[0], EVFILT_READ, EV_ADD, 0, 0, 0);
    T("kevent_change", kevent, k, L(&change), 1, 0, 0, 0, 0, 0);
    struct timespec zero = {0, 0};
    T("kevent", kevent, k, 0, 0, L(&event), 1, L(&zero), 0, 0);
    int master, t;
    struct termios term;
    if (openpty(&master, &t, 0, 0, 0)) return 2;
    T("ioctl tiocgeta", ioctl, t, TIOCGETA, 0, 0, 0, 0, L(&term), 0);
    int on = 1;
    T("ioctl fionbio", ioctl, pipes[0], FIONBIO, 0, 0, 0, 0, L(&on), 0);

    T("socket", socket, AF_INET, SOCK_STREAM, 0, 0, 0, 0, 0, 0);
    int server = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in at = {sizeof at, AF_INET, 0, {htonl(INADDR_LOOPBACK)}, {0}};
    T("setsockopt", setsockopt, server, SOL_SOCKET, SO_REUSEADDR, L(&on), sizeof on, 0, 0, 0);
    T("bind", bind, server, L(&at), sizeof at, 0, 0, 0, 0, 0);
    T("listen", listen, server, 4, 0, 0, 0, 0, 0, 0);
    socklen_t size = sizeof at;
    T("getsockname", getsockname, server, L(&at), L(&size), 0, 0, 0, 0, 0);
    int client = socket(AF_INET, SOCK_STREAM, 0);
    T("connect", connect, client, L(&at), sizeof at, 0, 0, 0, 0, 0);
    socklen_t size2 = sizeof at;
    struct sockaddr_in peer;
    T("accept", accept, server, L(&peer), L(&size2), 0, 0, 0, 0, 0);
    int value = 0; socklen_t value_size = sizeof value;
    T("getsockopt", getsockopt, client, SOL_SOCKET, SO_ERROR, L(&value), L(&value_size), 0, 0, 0);
    T("setsockopt nodelay", setsockopt, client, IPPROTO_TCP, TCP_NODELAY, L(&on), sizeof on, 0, 0, 0);
    size2 = sizeof peer;
    T("getpeername", getpeername, client, L(&peer), L(&size2), 0, 0, 0, 0, 0);
    T("sendto", sendto, client, L(buffer), 1000, 0, 0, 0, 0, 0);
    T("shutdown", shutdown, client, SHUT_WR, 0, 0, 0, 0, 0, 0);
    int datagrams = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in any = {sizeof any, AF_INET, 0, {htonl(INADDR_LOOPBACK)}, {0}};
    bind(datagrams, (struct sockaddr *)&any, sizeof any);
    socklen_t any_size = sizeof any;
    getsockname(datagrams, (struct sockaddr *)&any, &any_size);
    sendto(datagrams, "x", 1, 0, (struct sockaddr *)&any, sizeof any);
    socklen_t from_size = sizeof peer;
    T("recvfrom", recvfrom, datagrams, L(other), 100, 0, L(&peer), L(&from_size), 0, 0);
    int pair[2];
    T("socketpair", socketpair, AF_UNIX, SOCK_STREAM, 0, L(pair), 0, 0, 0, 0);

    T("getentropy", getentropy, L(other), 256, 0, 0, 0, 0, 0, 0);
    struct timespec now;
    T("clock_gettime", clock_gettime, CLOCK_MONOTONIC, L(&now), 0, 0, 0, 0, 0, 0);
    struct timespec short_sleep = {0, 1000};
    T("nanosleep", nanosleep, L(&short_sleep), 0, 0, 0, 0, 0, 0, 0);
    T("getpid", getpid, 0, 0, 0, 0, 0, 0, 0, 0);
    T("getuid", getuid, 0, 0, 0, 0, 0, 0, 0, 0);
    T("sysconf", sysconf, _SC_NPROCESSORS_ONLN, 0, 0, 0, 0, 0, 0, 0);
    T("proc_pidpath", proc_pidpath, getpid(), L(other), PROC_PIDPATHINFO_MAXSIZE, 0, 0, 0, 0, 0);
    sigset_t set; sigemptyset(&set); sigaddset(&set, SIGUSR1);
    T("sigprocmask_block", sigprocmask, SIG_BLOCK, L(&set), 0, 0, 0, 0, 0, 0);
    T("close", close, dup(f), 0, 0, 0, 0, 0, 0, 0);

    // Failures, of each kind of argument: a path, a descriptor, a buffer, an address, a number.
    FAILS("openat fails", openat, AT_FDCWD, L("none"), O_RDONLY, 0, 0, 0, 0, 0);
    FAILS("read fails", read, -1, L(other), 10, 0, 0, 0, 0, 0);
    FAILS("pread, a bad buffer", pread, f, 8, 10, 0, 0, 0, 0, 0);
    FAILS("write fails", write, -1, L(buffer), 10, 0, 0, 0, 0, 0);
    FAILS("lseek fails", lseek, pipes[0], 0, SEEK_SET, 0, 0, 0, 0, 0);
    FAILS("fstat fails", fstat, -1, L(&st), 0, 0, 0, 0, 0, 0);
    FAILS("fstatat fails", fstatat, AT_FDCWD, L("none"), L(&st), 0, 0, 0, 0, 0);
    FAILS("fchmod fails", fchmod, -1, 0600, 0, 0, 0, 0, 0, 0);
    FAILS("futimens fails", futimens, -1, L(times), 0, 0, 0, 0, 0, 0);
    FAILS("utimensat fails", utimensat, AT_FDCWD, L("none"), L(times), 0, 0, 0, 0, 0);
    FAILS("fcntl fails", fcntl, -1, F_GETPATH, 0, 0, 0, 0, L(other), 0);
    FAILS("mkdirat fails", mkdirat, AT_FDCWD, L("sub"), 0755, 0, 0, 0, 0, 0);
    FAILS("readlinkat fails", readlinkat, AT_FDCWD, L("data"), L(other), 4096, 0, 0, 0, 0);
    FAILS("renameat fails", renameat, AT_FDCWD, L("none"), AT_FDCWD, L("hard2"), 0, 0, 0, 0);
    FAILS("unlinkat fails", unlinkat, AT_FDCWD, L("none"), 0, 0, 0, 0, 0, 0);
    FAILS("getattrlistbulk fails", getattrlistbulk, -1, L(&attributes), L(other), sizeof other, 0, 0, 0, 0);
    FAILS("chdir fails", chdir, L("none"), 0, 0, 0, 0, 0, 0, 0);
    FAILS("kevent fails", kevent, -1, L(&change), 1, 0, 0, 0, 0, 0);
    FAILS("ioctl fails", ioctl, f, TIOCGETA, 0, 0, 0, 0, L(&term), 0);
    FAILS("socket fails", socket, 1000, SOCK_STREAM, 0, 0, 0, 0, 0, 0);
    FAILS("connect fails", connect, f, L(&at), sizeof at, 0, 0, 0, 0, 0);
    FAILS("getsockopt fails", getsockopt, f, SOL_SOCKET, SO_ERROR, L(&value), L(&value_size), 0, 0, 0);
    FAILS("sendto fails", sendto, f, L(buffer), 10, 0, 0, 0, 0, 0);
    FAILS("recvfrom fails", recvfrom, f, L(other), 10, 0, 0, 0, 0, 0);
    FAILS("getentropy fails", getentropy, L(other), 257, 0, 0, 0, 0, 0, 0);
    FAILS("clock_gettime fails", clock_gettime, 1000, L(&now), 0, 0, 0, 0, 0, 0);
    struct timespec no_time = {0, -1};
    FAILS("nanosleep fails", nanosleep, L(&no_time), 0, 0, 0, 0, 0, 0, 0);
    FAILS("close fails", close, -1, 0, 0, 0, 0, 0, 0, 0);
    FAILS("mmap fails", mmap, 0, 1L << 60, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0, 0, 0);

    // The runtime's own, but `_exit`.
    T("__error", __error, 0, 0, 0, 0, 0, 0, 0, 0);
    T("mmap", mmap, 0, 1 << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0, 0, 0);
    void *mapped = mmap(0, 1 << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON, -1, 0);
    T("mprotect", mprotect, L(mapped), 16384, PROT_NONE, 0, 0, 0, 0, 0);
    T("munmap", munmap, L(mapped), 1 << 20, 0, 0, 0, 0, 0, 0);
    static uint32_t word = 5;
    T("wait", os_sync_wait_on_address, L(&word), 6, 4, 0, 0, 0, 0, 0);
    // This one's time runs out, which is a failure.
    FAILS("wait with a limit", os_sync_wait_on_address_with_timeout, L(&word), 5, 4, 0, 32, 1000000, 0, 0);
    // Nobody waits, which these two call a failure.
    FAILS("wake one", os_sync_wake_by_address_any, L(&word), 4, 0, 0, 0, 0, 0, 0);
    FAILS("wake all", os_sync_wake_by_address_all, L(&word), 4, 0, 0, 0, 0, 0, 0);
    T("sched_yield", sched_yield, 0, 0, 0, 0, 0, 0, 0, 0);
    T("signal", signal, SIGPIPE, L(SIG_IGN), 0, 0, 0, 0, 0, 0);
    static sigset_t traps = 0x618;
    T("pthread_sigmask", pthread_sigmask, SIG_UNBLOCK, L(&traps), 0, 0, 0, 0, 0, 0);
    struct rlimit limit;
    T("getrlimit", getrlimit, RLIMIT_STACK, L(&limit), 0, 0, 0, 0, 0, 0);
    T("pthread_self", pthread_self, 0, 0, 0, 0, 0, 0, 0, 0);
    T("pthread_get_stackaddr_np", pthread_get_stackaddr_np, L(pthread_self()), 0, 0, 0, 0, 0, 0, 0);
    T("pthread_get_stacksize_np", pthread_get_stacksize_np, L(pthread_self()), 0, 0, 0, 0, 0, 0, 0);

    // Threads: one that is detached while it may still run, one that has ended before, and one that macOS has no room for.
    static long noted[2][NOTES];
    for (int i = 0; i < 2; i++) {
        pthread_t thread;
        T("pthread_create", pthread_create, L(&thread), 0, L(note_start), L(noted[i]), 0, 0, 0, 0);
        if (i == 1) {
            while (!__atomic_load_n(&noted[i][DONE], __ATOMIC_ACQUIRE)) sched_yield();
            usleep(100000);
        }
        T(i ? "pthread_detach, ended" : "pthread_detach", pthread_detach, L(thread), 0, 0, 0, 0, 0, 0, 0);
        while (!__atomic_load_n(&noted[i][DONE], __ATOMIC_ACQUIRE)) sched_yield();
        // The model says that 256 KiB are left below SP, and the mode is 0.
        long left = noted[i][SP] - (noted[i][TOP] - noted[i][SIZE]);
        int is_right = left >= 1 << 18 && noted[i][SP] <= noted[i][TOP] && noted[i][SP] % 16 == 0 && noted[i][MODE] == 0;
        if (!is_right) failures++;
        printf("a new thread has %ld bytes below SP and %ld above, FPCR %ld%s\n", left, noted[i][TOP] - noted[i][SP],
               noted[i][MODE], is_right ? "" : " NOT AS THE MODEL SAYS");
        // The record's first page is the system's, with `errno` in it or above, and the stack's own pages end below it. SP
        // starts at most a page above those, and with 256 KiB of them left.
        long end = noted[i][RECORD] / PAGE * PAGE;
        int is_placed = noted[i][ERRNO] >= end && noted[i][SP] <= end + PAGE && left >= (1 << 18) + PAGE;
        if (!is_placed) failures++;
        printf("in its page, SP is at %ld, the record at %ld and errno at %ld; from SP's page to theirs: %ld and %ld%s\n",
               noted[i][SP] % PAGE, noted[i][RECORD] % PAGE, noted[i][ERRNO] % PAGE, noted[i][RECORD] / PAGE - noted[i][SP] / PAGE,
               noted[i][ERRNO] / PAGE - noted[i][SP] / PAGE, is_placed ? "" : " NOT AS THE MODEL SAYS");
    }
    pthread_attr_t attributes_of_thread;
    if (pthread_attr_init(&attributes_of_thread) || pthread_attr_setstacksize(&attributes_of_thread, 1L << 47)) return 2;
    pthread_t none;
    T("pthread_create refused", pthread_create, L(&none), L(&attributes_of_thread), L(note_start), L(noted[0]), 0, 0, 0, 0);
    int refused = pthread_create(&none, &attributes_of_thread, note_start, noted[0]);
    if (refused != EAGAIN) failures++, printf("it gave %d, NOT %d\n", refused, EAGAIN);
    // It never returns, so this one has a thread of its own.
    memset(stack, 0xa5, BOUND);
    pthread_t last;
    void *result;
    if (pthread_create(&last, 0, exit_on_stack, 0) || pthread_join(last, &result)) return 2;
    long used = depth(stack + BOUND);
    if (used > deepest) deepest = used;
    if (result || !used) failures++;
    printf("%-22s %6ld bytes%s\n", "pthread_exit", used, result ? "  IT RETURNED" : "");

    printf("deepest: %ld bytes, of %d allowed; %d failed\n", deepest, BOUND, failures);
    return failures != 0;
}
