// SPDX-License-Identifier: Apache-2.0
// Changed by the Rattled project: it asks that a call did its work, lets it write anywhere in its buffer,
// and compiles only on GitHub's Macs.
//
// What a reply leaves, as `../src/Calls.antt`'s `Answers` says: X0 is -1, as wide as C's result, with the
// error's number in `errno` on a failure, and the result on a success; a buffer that the call fills starts with what the
// call received, and no memory around it changes. More that it wrote into the buffer would be part of the reply, so
// nothing here asks about it.
#ifndef ON_GITHUBS_MACS
#error "this tests macOS itself with code from a port, so it runs only on GitHub's Macs, by the workflow macos.yml"
#endif
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

long call_raw(void *function, long a0, long a1, long a2);  // the whole of X0
static int failures = 0;

static void check(int ok, const char *what) {
    printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) failures++;
}

int main(void) {
    unsigned char area[300];
    char path[] = "/tmp/answers.XXXXXX";
    int f = mkstemp(path);
    write(f, "0123456789", 10);
    lseek(f, 0, SEEK_SET);

    // A read of more than there is: it receives 10 bytes.
    memset(area, 0xa5, sizeof area);
    long got = call_raw((void *)read, f, (long)(area + 100), 100);
    int around = 1;
    for (int i = 0; i < 300; i++) if ((i < 100 || i >= 200) && area[i] != 0xa5) around = 0;
    check(got == 10 && memcmp(area + 100, "0123456789", 10) == 0, "read gives what it received, and its count");
    check(around, "read writes nothing outside its buffer");

    // A failure of a function that gives a `long`: all of X0 is -1.
    errno = 0;
    memset(area, 0xa5, sizeof area);
    got = call_raw((void *)read, -1, (long)(area + 100), 100);
    int untouched = 1;
    for (int i = 0; i < 300; i++) if ((i < 100 || i >= 200) && area[i] != 0xa5) untouched = 0;
    check(got == -1 && errno == EBADF, "a failed read leaves -1 in X0 and EBADF in errno");
    check(untouched, "a failed read writes nothing outside its buffer");

    // A failure of one that gives an `int`: its low half is -1.
    errno = 0;
    got = call_raw((void *)close, -1, 0, 0);
    check((got & 0xffffffff) == 0xffffffff && errno == EBADF, "a failed close leaves -1 in X0's low half, and EBADF");

    // fstat fills its struct, and nothing around it.
    struct { unsigned char before[64]; struct stat it; unsigned char after[64]; } st;
    memset(&st, 0xa5, sizeof st);
    got = call_raw((void *)fstat, f, (long)&st.it, 0);
    int outside = 1;
    for (int i = 0; i < 64; i++) if (st.before[i] != 0xa5 || st.after[i] != 0xa5) outside = 0;
    check((int)got == 0 && st.it.st_size == 10 && S_ISREG(st.it.st_mode) && st.it.st_nlink == 1 && st.it.st_uid == getuid(),
          "fstat gives the file's size, kind, links and owner");
    check(outside, "fstat writes nothing around its struct");

    // getsockname gives as much of the address as there is room for, and its whole size.
    int s = socket(AF_INET, SOCK_DGRAM, 0);
    struct sockaddr_in own = {sizeof own, AF_INET, 0, {htonl(INADDR_LOOPBACK)}, {0}};
    check(bind(s, (struct sockaddr *)&own, sizeof own) == 0, "a socket has an address");
    unsigned char address[64]; memset(address, 0xa5, sizeof address);
    socklen_t room = 8;
    got = call_raw((void *)getsockname, s, (long)(address + 8), (long)&room);
    int past = 1;
    for (int i = 0; i < 64; i++) if ((i < 8 || i >= 16) && address[i] != 0xa5) past = 0;
    check((int)got == 0 && address[8 + 1] == AF_INET && memcmp(address + 8 + 4, &own.sin_addr, 4) == 0 && room == sizeof own,
          "getsockname gives the address's first 8 bytes, and its whole size");
    check(past, "getsockname writes nothing outside its room");

    unlink(path);
    printf("%d failed\n", failures);
    return failures != 0;
}
