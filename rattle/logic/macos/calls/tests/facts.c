// By the Rattled project.
// SPDX-License-Identifier: Apache-2.0

// What `src/Calls.antt` says of macOS and Apple's headers don't. The workflow macos-numbers.yml builds it and runs
// it in an empty folder. It prints what is wrong, and ends with 0 if nothing is.
//
// Tried on arm64 with macOS 15.8.3 and 26.7.3, as was `headers.py`. macOS 15 is the oldest that GitHub offers, and so
// the oldest that we name.

#ifndef ON_GITHUBS_MACS
#error "this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos-numbers.yml"
#endif

#include <errno.h>
#include <fcntl.h>
#include <libproc.h>
#include <limits.h>
#include <mach/mach.h>
#include <netinet/in.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <string.h>
#include <sys/event.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/ptrace.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#include <util.h>

// Older headers don't name it.
#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0x80000
#endif

// macOS 26 has a newer name for `posix_spawn_file_actions_addchdir_np`, which older ones lack.
#pragma clang diagnostic ignored "-Wdeprecated-declarations"

extern char **environ;
static unsigned char room[8192];
static int wrong;

static void check(int holds, const char *what) {
    if (!holds) printf("WRONG: %s\n", what), wrong = 1;
}

static void clear(void) { memset(room, 0xaa, sizeof room), errno = 0; }

// How far a call has written.
static int written(void) {
    int end = sizeof room;
    while (end && room[end - 1] == 0xaa) end--;
    return end;
}

static pid_t start(char *command) {
    pid_t child;
    char *arguments[] = {"sh", "-c", command, 0};
    return posix_spawn(&child, "/bin/sh", 0, 0, arguments, environ) ? -1 : child;
}

static void ignore(int signal) { (void)signal; }

static void *interrupt(void *thread) {
    usleep(100000);
    pthread_kill(*(pthread_t *)thread, SIGUSR2);
    return 0;
}

static void *see_mask(void *seen) {
    sigset_t mask;
    usleep(300000);
    pthread_sigmask(SIG_BLOCK, 0, &mask);
    *(int *)seen = sigismember(&mask, SIGUSR1);
    return 0;
}

// ## How far below SP a function writes
//
// The proofs assume at most 16 KiB.

enum { STACK = 1 << 20, DEEPEST = 16384 };
static int file;
static pid_t started;

static void *spawns(void *_) {
    char *arguments[] = {"true", 0};
    posix_spawnattr_t attributes;
    posix_spawn_file_actions_t actions;
    posix_spawnattr_init(&attributes), posix_spawn_file_actions_init(&actions);
    posix_spawnattr_setflags(&attributes, POSIX_SPAWN_CLOEXEC_DEFAULT);
    posix_spawn_file_actions_adddup2(&actions, 1, 1), posix_spawn_file_actions_addchdir_np(&actions, "/");
    check(posix_spawn(&started, "/usr/bin/true", &actions, &attributes, arguments, environ) == 0, "posix_spawn");
    return _;
}
static void *collects(void *_) { return waitpid(started, 0, 0), _; }
static void *kills(void *_) { return kill(started, SIGKILL), _; }
static void *others(void *_) {
    struct timespec soon = {0, 1000};
    static char path[4096];
    sysconf(_SC_NPROCESSORS_ONLN), nanosleep(&soon, 0), clock_gettime(CLOCK_REALTIME, &soon), getentropy(path, 256);
    return futimens(file, 0), utimensat(AT_FDCWD, "facts-to", 0, 0), proc_pidpath(getpid(), path, sizeof path), _;
}

// Runs it in a thread whose whole stack is painted first.
static void measure(const char *name, void *(*function)(void *)) {
    unsigned char *stack = mmap(0, STACK, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0), *deepest = stack;
    pthread_attr_t attributes;
    pthread_t thread;
    memset(stack, 0xa5, STACK);
    pthread_attr_init(&attributes), pthread_attr_setstack(&attributes, stack, STACK);
    pthread_create(&thread, &attributes, function, 0), pthread_join(thread, 0);
    while (*deepest == 0xa5) deepest++;
    long used = stack + STACK - deepest;
    printf("%s writes to at most %ld bytes of its thread's stack\n", name, used);
    check(used <= DEEPEST, "no function writes further than 16 KiB below SP");
    munmap(stack, STACK);
}

// ## A header that another thread changes while `recvmsg` waits

static struct iovec list = {room, 8}, another = {room + 8, 8};
static struct msghdr header = {.msg_iov = &list, .msg_iovlen = 1};

static void *write_late(void *end) {
    usleep(200000);
    __atomic_store_n(&header.msg_iov, &another, __ATOMIC_SEQ_CST);
    check(write(*(int *)end, "hey", 3) == 3, "a late message");
    return 0;
}

// ## How much one call reads or writes

// These take INT_MAX bytes, and refuse one more, also as the sum of several buffers.
static void most_at_once(int file) {
    size_t most = INT_MAX, half = most / 2 + 1;
    char *pages = mmap(0, most + 1, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE | MAP_NORESERVE, -1, 0);
    struct iovec halves[2] = {{pages, half}, {pages, half}};
    struct msghdr message = {.msg_iov = halves, .msg_iovlen = 2};
    int nowhere = open("/dev/null", O_RDWR), ends[2];
    check(pages != MAP_FAILED && nowhere >= 0 && socketpair(AF_UNIX, SOCK_DGRAM, 0, ends) == 0, "room");
    check(pread(file, pages, most, 0) == 10 && pread(file, pages, most + 1, 0) == -1 && errno == EINVAL, "the most of pread");
    lseek(file, 0, SEEK_SET);
    check(read(file, pages, most) == 10 && read(file, pages, most + 1) == -1 && errno == EINVAL, "the most of read");
    check(write(nowhere, pages, most) == INT_MAX && write(nowhere, pages, most + 1) == -1 && errno == EINVAL, "the most of write");
    check(pwrite(file, pages, most + 1, 0) == -1 && errno == EINVAL, "the most of pwrite");
    check(readv(file, halves, 2) == -1 && errno == EINVAL, "the most of readv");
    check(preadv(file, halves, 2, 0) == -1 && errno == EINVAL, "the most of preadv");
    check(pwritev(file, halves, 2, 0) == -1 && errno == EINVAL, "the most of pwritev");
    check(writev(nowhere, halves, 2) == -1 && errno == EINVAL, "the most of writev");
    check(sendto(ends[0], pages, most, 0, 0, 0) == -1 && errno == EMSGSIZE, "a datagram of INT_MAX bytes is too long");
    check(sendto(ends[0], pages, most + 1, 0, 0, 0) == -1 && errno == EINVAL, "the most of sendto");
    check(sendmsg(ends[0], &message, 0) == -1 && errno == EINVAL, "the most of sendmsg");
    check(write(ends[1], "hey", 3) == 3 && recvfrom(ends[0], pages, most + 1, 0, 0, 0) == -1 && errno == EINVAL, "the most of recvfrom");
    check(recvmsg(ends[0], &message, 0) == -1 && errno == EINVAL, "the most of recvmsg");
    check(recvfrom(ends[0], pages, most, 0, 0, 0) == 3, "recvfrom takes INT_MAX");
    munmap(pages, most + 1), close(nowhere), close(ends[0]), close(ends[1]);
}

// ## A program in another folder

// Rust doesn't use `posix_spawn` for a relative program with a folder, since some macOS starts it and still answers ENOENT.
// Neither do we give it a relative one then. The status is that of the child, or -1 if there is none.
static void in_another_folder(void) {
    char here[PATH_MAX], path[PATH_MAX + 32];
    posix_spawn_file_actions_t actions;
    check(getcwd(here, sizeof here) && mkdir("facts-in", 0700) == 0 && mkdir("facts-bin", 0700) == 0, "folders");
    int script = open("facts-bin/x", O_WRONLY | O_CREAT | O_TRUNC, 0700), length = snprintf(path, sizeof path, "%s/facts-in/../facts-bin/x", here);
    check(length < PATH_MAX && write(script, "#!/bin/sh\n[ \"${PWD##*/}\" = facts-in ] && exit 7\n", 48) == 48 && close(script) == 0, "a script");
    posix_spawn_file_actions_init(&actions), posix_spawn_file_actions_addchdir_np(&actions, "facts-in");
    for (int is_relative = 0; is_relative < 2; is_relative++) {
        char *arguments[] = {"x", 0};
        pid_t child;
        int status = -1, answer = posix_spawn(&child, is_relative ? "../facts-bin/x" : path, &actions, 0, arguments, environ);
        int started = waitpid(-1, &status, 0) > 0;
        if (is_relative) printf("a relative program in another folder: posix_spawn answers %d, and %s\n", answer, started ? "started it" : "didn't start it");
        else check(answer == 0 && started && status == 7 << 8, "posix_spawn starts a program with a whole path in another folder");
    }
    unlink("facts-bin/x"), rmdir("facts-bin"), rmdir("facts-in");
}

// ## What `std/src/os/macos/named.rt` has to make up for

static volatile int broken_pipes;
static void count(int signal) { (void)signal, broken_pipes++; }

static int listener(struct sockaddr_in *at, int room_for) {
    int it = socket(AF_INET, SOCK_STREAM, 0);
    socklen_t size = sizeof *at;
    *at = (struct sockaddr_in){.sin_len = sizeof *at, .sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    check(bind(it, (void *)at, sizeof *at) == 0 && listen(it, room_for) == 0 && getsockname(it, (void *)at, &size) == 0, "a listener");
    return it;
}

static int is_ready(int socket, int wait) {
    struct pollfd it = {socket, POLLOUT, 0};
    return poll(&it, 1, wait);
}

static void writes_without_a_signal(int to) {
    struct iovec data = {"x", 1};
    struct msghdr message = {.msg_iov = &data, .msg_iovlen = 1};
    broken_pipes = 0;
    check(sendto(to, "x", 1, MSG_NOSIGNAL, 0, 0) == -1 && errno == EPIPE && !broken_pipes, "sendto raises no signal");
    check(sendmsg(to, &message, MSG_NOSIGNAL) == -1 && errno == EPIPE && !broken_pipes, "sendmsg raises no signal");
    check(write(to, "x", 1) == -1 && errno == EPIPE && broken_pipes == 1, "write raises SIGPIPE");
}

static void sockets(void) {
    struct sockaddr_in at;
    int from = listener(&at, 8), pair[2], error = 0;
    socklen_t size = sizeof error;
    char byte;
    signal(SIGPIPE, count);

    // A peer that has reset the connection before it's accepted
    int peer = socket(AF_INET, SOCK_STREAM, 0);
    struct linger none = {1, 0};
    check(connect(peer, (void *)&at, sizeof at) == 0, "connect");
    setsockopt(peer, SOL_SOCKET, SO_LINGER, &none, sizeof none), close(peer), usleep(100000);
    writes_without_a_signal(accept(from, 0, 0));
    check(socketpair(AF_UNIX, SOCK_STREAM, 0, pair) == 0 && close(pair[1]) == 0, "socketpair");
    writes_without_a_signal(pair[0]);

    peer = socket(AF_INET, SOCK_STREAM, 0);
    fcntl(from, F_SETFL, O_NONBLOCK), connect(peer, (void *)&at, sizeof at), usleep(100000);
    check(fcntl(accept(from, 0, 0), F_GETFL) & O_NONBLOCK, "an accepted socket is as non-blocking as the listener");

    check(socketpair(AF_UNIX, SOCK_DGRAM, 0, pair) == 0, "socketpair");
    check(recvfrom(pair[0], &byte, 0, 0, 0, 0) == 0, "recvfrom with no room doesn't wait");

    // A signal ends `connect` while the listener's queue is full.
    pthread_t self = pthread_self(), other;
    from = listener(&at, 1);
    for (int i = 0; i < 9; i++) {
        peer = socket(AF_INET, SOCK_STREAM, 0), fcntl(peer, F_SETFL, O_NONBLOCK), connect(peer, (void *)&at, sizeof at);
        if (!is_ready(peer, 100)) break;
    }
    peer = socket(AF_INET, SOCK_STREAM, 0), pthread_create(&other, 0, interrupt, &self);
    check(connect(peer, (void *)&at, sizeof at) == -1 && errno == EINTR, "a signal ends connect");
    check(connect(peer, (void *)&at, sizeof at) == -1 && errno == EISCONN && !is_ready(peer, 0),
        "a second connect says that it's connected before it is");
    pthread_join(other, 0), close(from);
    check(is_ready(peer, -1) == 1 && getsockopt(peer, SOL_SOCKET, SO_ERROR, &error, &size) == 0 && error == ECONNREFUSED,
        "SO_ERROR tells how connect ended");

    signal(SIGPIPE, SIG_DFL);
}

int main(void) {
    struct timespec soon = {0, 1000000}, late = {5, 0};
    pthread_t self = pthread_self(), other;
    struct sigaction action = {.sa_handler = ignore};
    sigaction(SIGUSR2, &action, 0);

    clear(), check(nanosleep(&soon, (void *)room) == 0 && written() == 0, "nanosleep that ends in time writes nothing");
    pthread_create(&other, 0, interrupt, &self), clear();
    check(nanosleep(&late, (void *)room) == -1 && errno == EINTR && written() == 16, "nanosleep that a signal ends gives the time left");
    pthread_join(other, 0);

    int from = open("facts-from", O_RDWR | O_CREAT | O_TRUNC, 0600), to = open("facts-to", O_RDWR | O_CREAT | O_TRUNC, 0600);
    check(write(from, "0123456789", 10) == 10 && write(to, "ab", 2) == 2, "files");
    struct timespec times[2] = {{5, 0}, {6, 0}};
    struct stat status_of;
    check(futimens(to, times) == 0, "futimens");
    times[0].tv_nsec = UTIME_OMIT, times[1].tv_sec = 7;
    check(futimens(to, times) == 0 && fstat(to, &status_of) == 0 && status_of.st_atimespec.tv_sec == 5
        && status_of.st_mtimespec.tv_sec == 7, "futimens leaves a time as it is");
    times[0].tv_nsec = (unsigned)UTIME_OMIT;
    check(futimens(to, times) == 0 && fstat(to, &status_of) == 0 && status_of.st_atimespec.tv_sec != 5,
        "futimens takes the low 32 bits of UTIME_OMIT for a time");
    clear(), check(fcntl(from, F_GETPATH, room) == 0 && written() == (int)strlen((char *)room) + 1, "F_GETPATH writes the path and its zero");
    check(fcntl(from, F_GETPATH, 0) == -1 && errno == EFAULT, "F_GETPATH refuses a null pointer");
    most_at_once(from);
    sockets();

    int one, two;
    clear(), check(fstat(from, (void *)room) == 0 && written() == 144, "fstat writes 144 bytes");
    clear(), check(fstatat(AT_FDCWD, "facts-from", (void *)room, 0) == 0 && written() == 144, "fstatat writes 144 bytes");
    clear(), check(clock_gettime(CLOCK_UPTIME_RAW, (void *)room) == 0 && written() == 16, "clock_gettime writes 16 bytes");
    check(openpty(&one, &two, 0, 0, 0) == 0, "a terminal");
    clear(), check(ioctl(two, TIOCGETA, room) == 0 && written() == 72, "TIOCGETA writes 72 bytes");
    clear(), check(pipe((void *)room) == 0 && written() == 8, "pipe writes 8 bytes");
    clear(), check(socketpair(AF_UNIX, SOCK_STREAM, 0, (void *)room) == 0 && written() == 8, "socketpair writes 8 bytes");

    clear(), check(proc_pidpath(0x7fffffff, room, 4096) == 0 && errno, "proc_pidpath answers 0 if it fails");
    clear(), check(proc_pidpath(getpid(), room, 4096) > 0 && written() <= 4096, "proc_pidpath stays in its room");
    check(getentropy(room, 256) == 0 && getentropy(room, 257) == -1, "getentropy gives up to 256 bytes");
    int changed[256] = {0}, all = 0;
    for (int again = 0; again < 64; again++) {
        clear();
        char before[256];
        memcpy(before, room, 256), check(getentropy(room, 256) == 0 && written() <= 256, "getentropy stays in its room");
        for (int i = 0; i < 256; i++) changed[i] |= room[i] != before[i];
    }
    for (int i = 0; i < 256; i++) all += changed[i];
    check(all == 256, "getentropy fills each of its 256 bytes");

    in_another_folder();
    pid_t child = start("sleep 30");
    clear(), check(waitpid(child, (void *)room, WNOHANG) == 0 && written() == 0, "waitpid writes nothing while the child runs");
    kill(child, SIGSTOP), usleep(100000);
    clear(), check(waitpid(child, (void *)room, WNOHANG) == 0 && written() == 0, "waitpid doesn't tell of a stop");
    check(kill(child, SIGKILL) == 0, "kill reaches a stopped child");
    int status = 0;
    check(waitpid(child, &status, 0) == child && status == SIGKILL, "waitpid tells the signal");
    check(waitpid(child, &status, 0) == -1 && errno == ECHILD, "waitpid collects once");
    child = start("exit 7");
    check(waitpid(child, &status, 0) == child && status == 7 << 8, "waitpid tells the exit code");
    if (!(child = fork())) ptrace(PT_TRACE_ME, 0, 0, 0), raise(SIGSTOP), _exit(7);
    check(waitpid(child, &status, 0) == child && WIFSTOPPED(status), "waitpid tells of a traced child's stop");
    check(kill(child, SIGKILL) == 0 && usleep(200000) == 0 && waitpid(child, &status, WNOHANG) == 0,
        "SIGKILL doesn't end a traced child whose stop was told");
    check(ptrace(PT_KILL, child, 0, 0) == 0 && waitpid(child, &status, 0) == child && status == SIGKILL, "PT_KILL does");

    int events = kqueue(), blocked = 0;
    check(fcntl(events, F_GETFD) == FD_CLOEXEC, "kqueue closes on exec");
    struct kevent change;
    EV_SET(&change, SIGUSR1, EVFILT_SIGNAL, EV_ADD, 0, 0, 0);
    check(kevent(events, &change, 1, 0, 0, 0) == 0, "kevent takes a change");
    sigset_t mask;
    sigemptyset(&mask), sigaddset(&mask, SIGUSR1);
    pthread_create(&other, 0, see_mask, &blocked);
    check(sigprocmask(SIG_BLOCK, &mask, 0) == 0, "sigprocmask blocks");
    pthread_join(other, 0), check(blocked, "sigprocmask blocks in every thread");
    kill(getpid(), SIGUSR1);
    clear(), check(kevent(events, 0, 0, (void *)room, 4, &late) == 1 && written() <= 32, "kevent hears of a blocked signal");

    // It reads a change, and writes the event for its failure before it reads the next one.
    struct kevent pair[3], trigger;
    struct timespec at_once = {0, 0};
    events = kqueue();
    EV_SET(&trigger, 7, EVFILT_USER, 0, NOTE_TRIGGER, 0, 0);
    EV_SET(&pair[0], 999, EVFILT_READ, EV_ADD, 0, 0, 0);
    EV_SET(&pair[1], 7, EVFILT_USER, EV_ADD, 0, 0, 0);
    check(kevent(events, pair, 2, &pair[1], 2, &at_once) > 0 && kevent(events, &trigger, 1, 0, 0, 0) == -1 && errno == ENOENT,
        "kevent loses a second change that lies under the events");
    EV_SET(&pair[0], 7, EVFILT_USER, EV_ADD | EV_RECEIPT, 0, 0, 0);
    check(kevent(events, pair, 1, pair, 1, &at_once) == 1 && kevent(events, &trigger, 1, 0, 0, 0) == 0,
        "kevent takes one change that lies under the events");

    // `kevent` has no fields for a message's room, so the kernel finds each message too large.
    mach_port_t port;
    struct { mach_msg_header_t head; char text[64]; } letter = {0};
    struct kevent heard = {0};
    mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &port);
    mach_port_insert_right(mach_task_self(), port, port, MACH_MSG_TYPE_MAKE_SEND);
    letter.head.msgh_bits = MACH_MSGH_BITS(MACH_MSG_TYPE_COPY_SEND, 0), letter.head.msgh_size = sizeof letter;
    letter.head.msgh_remote_port = port;
    mach_msg(&letter.head, MACH_SEND_MSG, sizeof letter, 0, 0, 0, 0);
    events = kqueue(), clear();
    EV_SET(&change, port, EVFILT_MACHPORT, EV_ADD, MACH_RCV_MSG, 4096, room);
    check(kevent(events, &change, 1, 0, 0, 0) == 0 && kevent(events, 0, 0, &heard, 1, &late) == 1, "kevent hears of a Mach message");
    check(heard.fflags == MACH_RCV_TOO_LARGE && written() == 0, "kevent receives no Mach message");

    struct stat now;
    int (*any_mode)(int, unsigned) = (int (*)(int, unsigned))(void *)fchmod;
    check(any_mode(from, 0xffff0000 | 0640) == 0 && fstat(from, &now) == 0 && now.st_mode == (S_IFREG | 0640), "a mode has 16 bits");

    int ends[2];
    char *pages = mmap(0, 32768, PROT_READ | PROT_WRITE, MAP_ANON | MAP_PRIVATE, -1, 0);
    struct msghdr *split = (void *)(pages + 16384 - 8);
    *split = header, mprotect(pages, 16384, PROT_READ);
    check(socketpair(AF_UNIX, SOCK_DGRAM, 0, ends) == 0 && write(ends[1], "hey", 3) == 3, "a message");
    check(recvmsg(ends[0], split, 0) == -1 && errno == EFAULT, "recvmsg writes the start of the header back");
    pthread_create(&other, 0, write_late, &ends[1]);
    check(recvmsg(ends[0], &header, 0) == 3 && pthread_join(other, 0) == 0 && header.msg_iov == &list,
        "recvmsg undoes what another thread wrote into the header while it waited");

    signal(SIGPIPE, SIG_DFL);
    check(socketpair(AF_UNIX, SOCK_STREAM, 0, ends) == 0 && close(ends[1]) == 0, "socketpair");
    check(send(ends[0], "x", 1, MSG_NOSIGNAL) == -1 && errno == EPIPE, "MSG_NOSIGNAL keeps SIGPIPE away");

    file = to;
    measure("posix_spawn", spawns), measure("kill", kills), measure("waitpid", collects);
    measure("each of seven others", others);
    unlink("facts-from"), unlink("facts-to");
    if (!wrong) puts("All facts hold.");
    return wrong;
}
