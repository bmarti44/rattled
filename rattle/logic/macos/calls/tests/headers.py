#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# From roscopeco/rattle at 3730cd798.
# Changed by the Rattled project: it reads what AnTT printed, checks `waitpid` and `kill`, and is laid out as our scripts are.
"""headers.py ROWS [STD LIBRARY]: compares each row of macOS's calls with Apple's headers for arm64.

It needs a Mac with Apple's tools.

ROWS is what `antt nf --whole src/Calls.antt every_row` prints. Clang then has to agree on every function's arguments:
how many there are, which are 32 bits wide, which are pointers and whether they are const, the size of each struct, and
how many come before `...`. It also has to agree on each command's number. This shows nothing about what a function does:
`facts.c` tries some of that.

STD is `targets/os/macos/std`, and LIBRARY is `library/std`, some of whose files macOS shares. Clang then also has to
agree on each constant in them that macOS sees, and on the signals, errors, kinds of file and offsets that code has as
plain numbers. A constant that this can't read counts as wrong, and so does finding fewer numbers than `AT_LEAST`.
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# The name in C of each number that a row fixes.
NUMBERS = {
    "fcntl_getfd": ["F_GETFD"],
    "fcntl_setfd": ["F_SETFD"],
    "fcntl_getfl": ["F_GETFL"],
    "fcntl_getpath": ["F_GETPATH"],
    "fcntl_fullfsync": ["F_FULLFSYNC"],
    "fcntl_dupfd_cloexec": ["F_DUPFD_CLOEXEC"],
    "ioctl_tiocgeta": ["TIOCGETA"],
    "ioctl_fionbio": ["FIONBIO"],
    "sysconf": ["_SC_NPROCESSORS_ONLN"],
    "getentropy": ["256"],  # Apple's headers have no name for it, so `facts.c` tries it.
    "sigprocmask_block": ["SIG_BLOCK"],
    "kevent_change": ["0", "0", "0"],
    "kill_sigkill": ["SIGKILL"],
}
# These pass a null pointer as a number, at the index that the row's test holds at 0.
NULLS = {
    ("sigprocmask_block", 2): r"at_most 2 0\b",
    ("kevent_change", 3): r"has_command 3 \(0 ∷",
    ("kevent_change", 5): r"has_command 3 \(0 ∷ 0 ∷ 0 ∷",
}
LEVELS = {"ip": "IPPROTO_IP", "ipv6": "IPPROTO_IPV6", "nodelay": "IPPROTO_TCP"}
OPTIONS = {
    "error": "SO_ERROR",
    "nodelay": "TCP_NODELAY",
    "ipv6_add_membership": "IPV6_JOIN_GROUP",
    "ipv6_drop_membership": "IPV6_LEAVE_GROUP",
    **{it: "SO_" + it.upper() for it in ("reuseaddr", "broadcast", "nosigpipe", "rcvtimeo", "sndtimeo")},
}
VALUES = {"timeo": "struct timeval", "ipv6_\\w+_membership": "struct ipv6_mreq", "ip_\\w+_membership": "struct ip_mreq"}

# What C calls the constants of std that have a name of their own.
OWN_NAMES = {
    "BAD_DESCRIPTOR": "EBADF",
    "BLOCK_DEVICE": "S_IFBLK >> 12",
    "BROKEN_PIPE": "EPIPE",
    "CHARACTER_DEVICE": "S_IFCHR >> 12",
    "CLOCK_MONOTONIC": "CLOCK_UPTIME_RAW",
    "DIRECTORY": "S_IFDIR >> 12",
    "CROSSES_DEVICES": "EXDEV",
    "CREATING": "O_WRONLY | O_CREAT | O_TRUNC | O_NOCTTY | O_CLOEXEC",
    "DEVICE_FAILED": "EIO",
    "EXECUTABLE_BYTES": "PROC_PIDPATHINFO_MAXSIZE",
    "FIFO": "S_IFIFO >> 12",
    "FLAGS": "O_NOCTTY | O_CLOEXEC",
    "HAS_KIND": "ATTR_CMN_OBJTYPE",
    "HAS_NUMBER": "ATTR_CMN_FILEID",
    "INTERRUPTED": "EINTR",
    "INVALID": "EINVAL",
    "IPV6_ADD_MEMBERSHIP": "IPV6_JOIN_GROUP",
    "IPV6_DROP_MEMBERSHIP": "IPV6_LEAVE_GROUP",
    "MAX_BUFFERS": "IOV_MAX",
    "MAY_WRITE": "S_IWUSR | S_IWGRP | S_IWOTH",
    "NOT_A_DIRECTORY": "ENOTDIR",
    "NOT_PERMITTED": "EPERM",
    "NO_SPACE": "ENOSPC",
    "NO_SUCH_PROCESS": "ESRCH",
    "ONLINE_PROCESSORS": "_SC_NPROCESSORS_ONLN",
    "OPENING": "O_NOCTTY | O_CLOEXEC",
    "REGULAR": "S_IFREG >> 12",
    "REMOVED": "ENOENT",
    "SOCKET": "S_IFSOCK >> 12",
    "SOL_IP": "IPPROTO_IP",
    "SOL_IPV6": "IPPROTO_IPV6",
    "SOL_TCP": "IPPROTO_TCP",
    "STANDARD_ERROR": "STDERR_FILENO",
    "STANDARD_INPUT": "STDIN_FILENO",
    "STANDARD_OUTPUT": "STDOUT_FILENO",
    "STATUS_BYTES": "sizeof(struct stat)",
    "SUN_PATH_BYTES": "sizeof(sockaddr_un::sun_path)",
    "SYMBOLIC_LINK": "S_IFLNK >> 12",
    "TCGETS": "TIOCGETA",
    "TERMIOS_BYTES": "sizeof(struct termios)",
}
TYPES = {"u8": "unsigned char", "u16": "unsigned short", "i32": "int", "i64": "long", "usize": "unsigned long"}
# These are std's own, and macOS never sees them, but for `NOTHING`, `NO_LIMIT` and `UNCHANGED`, which are -1, and
# `BACKLOG`, which may be any number.
NOT_IN_C = {
    *("AT_EMPTY_PATH", "BACKLOG", "NOTHING", "NO_LIMIT", "SOCK_CLOEXEC", "UNCHANGED"),
    *("DEFAULT_CAPACITY", "ROOM", "SMALL_CAPACITY", "STEP_BYTES", "TEXTS_CAPACITY", "USUAL_PATH_BYTES"),  # sizes
    *("BEING_WRITTEN", "EMPTY", "PENDING", "YIELDS_TO_A_WRITE"),  # in a shared stream
    *("ARGUMENTS", "ARGV", "ENVP", "PAST_POINTERS", "PAST_STRINGS", "VARIABLES"),  # in the program's arguments
    *("FAILURE", "FIRST_COPY", "HEAD_WORDS", "LEAST_STACK_BYTES", "SIGN_BIT", "SUCCESS", "TRIES", "ZERO"),
    *("AFTER_NAME", "BUFFER_BYTES", "NAME_OFFSET", "RETURNED_OFFSET", "UNKNOWN_KIND"),  # in a directory
    *("KNOWN", "MOST"),  # how many signals std knows, and how many random bytes it asks for
    "MOST_AT_ONCE",  # which a contract ties to the `INT_MAX` of `OwnNumbers.antt`
}
# The folders and files of `library/std/src` that say something to the system.
SHARED = {"env", "fs", "intrinsics", "io", "net", "os", "process", "signal", "thread", "time"}
NOT_SHARED = ("os/linux", "net/dns", "net/ipv", "net/show")

# What a number in code stands for, by the word beside it.
SIGNALS = {
    "Hangup": "SIGHUP",
    "Interrupt": "SIGINT",
    "Quit": "SIGQUIT",
    "User1": "SIGUSR1",
    "User2": "SIGUSR2",
    "Terminate": "SIGTERM",
    "WindowChange": "SIGWINCH",
}
ERRORS = {
    "AddrInUse": ["EADDRINUSE"],
    "AddrNotAvailable": ["EADDRNOTAVAIL"],
    "AlreadyExists": ["EEXIST"],
    "ArgumentListTooLong": ["E2BIG"],
    "BrokenPipe": ["EPIPE"],
    "ConnectionAborted": ["ECONNABORTED"],
    "ConnectionRefused": ["ECONNREFUSED"],
    "ConnectionReset": ["ECONNRESET"],
    "CrossesDevices": ["EXDEV"],
    "Deadlock": ["EDEADLK"],
    "DirectoryNotEmpty": ["ENOTEMPTY"],
    "ExecutableFileBusy": ["ETXTBSY"],
    "FileTooLarge": ["EFBIG"],
    "HostUnreachable": ["EHOSTUNREACH"],
    "Interrupted": ["EINTR"],
    "InvalidFilename": ["ENAMETOOLONG"],
    "InvalidInput": ["EINVAL"],
    "IsADirectory": ["EISDIR"],
    "NetworkDown": ["ENETDOWN"],
    "NetworkUnreachable": ["ENETUNREACH"],
    "NotADirectory": ["ENOTDIR"],
    "NotConnected": ["ENOTCONN"],
    "NotFound": ["ENOENT"],
    "NotSeekable": ["ESPIPE"],
    "OutOfMemory": ["ENOMEM"],
    "PermissionDenied": ["EPERM", "EACCES"],
    "QuotaExceeded": ["EDQUOT"],
    "ReadOnlyFilesystem": ["EROFS"],
    "ResourceBusy": ["EBUSY"],
    "StaleNetworkFileHandle": ["ESTALE"],
    "StorageFull": ["ENOSPC"],
    "TimedOut": ["ETIMEDOUT"],
    "TooManyLinks": ["EMLINK"],
    "Unsupported": ["ENOSYS", "EOPNOTSUPP", "ENOTSUP"],
    "WouldBlock": ["EAGAIN"],
}
ENDS = {"Read": "SHUT_RD", "Write": "SHUT_WR", "Both": "SHUT_RDWR"}
KINDS = {
    "VREG": "S_IFREG",
    "VDIR": "S_IFDIR",
    "VBLK": "S_IFBLK",
    "VCHR": "S_IFCHR",
    "VLNK": "S_IFLNK",
    "VSOCK": "S_IFSOCK",
    "VFIFO": "S_IFIFO",
}
# Where `struct stat` has what a `Metadata` keeps.
FIELDS = {
    "device": "st_dev",
    "inode": "st_ino",
    "mode": "st_mode",
    "size": "st_size",
    "links": "st_nlink",
    "owner": "st_uid",
    "group": "st_gid",
    "special_device": "st_rdev",
    "block_size": "st_blksize",
    "blocks": "st_blocks",
    **{
        f"{when}_{part}": f"{field}.{in_c}"
        for when, field in {
            "accessed": "st_atimespec",
            "modified": "st_mtimespec",
            "changed": "st_ctimespec",
            "created": "st_birthtimespec",
        }.items()
        for part, in_c in {"seconds": "tv_sec", "nanoseconds": "tv_nsec"}.items()
    },
}

# How many numbers std has of each sort. Fewer means that this no longer reads them, or that std has fewer: then lower it.
AT_LEAST = {
    "constant": 154,
    "signal's name": 31,
    "signal": 21,
    "list of changes": 2,
    "error": 38,
    "error's text": 108,
    "end of a socket": 3,
    "kind of file": 7,
    "offset": 18,
    "flags of an open": 2,
}

# A field of 64 bits holds these, so their low 32 bits aren't enough.
WIDE = {"UTIME_OMIT"}

SOURCE = r"""
#include <cstddef>
#include <errno.h>
#include <fcntl.h>
#include <libproc.h>
#include <limits.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <sys/attr.h>
#include <sys/event.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/random.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/uio.h>
#include <sys/un.h>
#include <sys/vnode.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <tuple>
#include <type_traits>
#include <unistd.h>

template <class R, bool is_open, class... A> struct Shape {
  using result = R;
  static constexpr int count = sizeof...(A);
  static constexpr bool open = is_open;
  template <int i> using at = std::tuple_element_t<i, std::tuple<A...>>;
};
template <class F> struct Function;
template <class R, class... A> struct Function<R(A...)> : Shape<R, false, A...> {};
template <class R, class... A> struct Function<R(A..., ...)> : Shape<R, true, A...> {};
template <class R, class... A> struct Function<R(A...) noexcept> : Shape<R, false, A...> {};

enum class Kind { narrow, wide, path, input, output, updated, null };

// 0 for `void`, and for a struct that the headers don't define.
template <class T, class = void> struct Size { static constexpr int value = 0; };
template <class T> struct Size<T, std::void_t<decltype(sizeof(T))>> { static constexpr int value = sizeof(T); };

// A `void *` or `char *` says nothing of a size, and `futimens` and `pipe` take two of what they name.
template <class T> constexpr bool fits(Kind kind, int size, int item) {
  if (kind == Kind::null) return std::is_pointer_v<T>;
  if constexpr (std::is_pointer_v<T>) {
    using To = std::remove_pointer_t<T>;
    constexpr bool is_const = std::is_const_v<To>;
    constexpr int own = Size<std::remove_cv_t<To>>::value;
    if (kind == Kind::path) return is_const && own == 1;
    if (kind == Kind::narrow || kind == Kind::wide || is_const != (kind == Kind::input)) return false;
    if (own <= 1) return true;
    if (own == 16 && (size == 128 || item == 1)) return true;  // a sockaddr stands for any socket's address
    return size ? size == own || size == 2 * own : item == own;
  } else {
    return (kind == Kind::narrow && sizeof(T) <= 4) || (kind == Kind::wide && sizeof(T) == 8);
  }
}

// What `SystemCalls` says of flags, and the sizes that both files use.
static_assert(O_NOCTTY == 0x20000 && O_CREAT == 0x200 && O_ASYNC == 0x40);
constexpr int allowed_in_open = O_ACCMODE | O_NONBLOCK | O_APPEND | O_SYNC | O_NOFOLLOW | O_CREAT | O_TRUNC | O_EXCL | O_NOCTTY
    | O_DIRECTORY | O_DSYNC | O_CLOEXEC;
static_assert(allowed_in_open == 0x1520f8f);
static_assert((MSG_PEEK | MSG_WAITALL | MSG_DONTWAIT) == 0xc2 && (MSG_DONTWAIT | MSG_NOSIGNAL) == 0x80080);
static_assert((LOCK_SH | LOCK_EX | LOCK_NB | LOCK_UN) == 15 && (RENAME_SWAP | RENAME_EXCL) == 6 && WNOHANG == 1);
static_assert(AF_UNIX == 1 && AF_INET == 2 && AF_INET6 == 30 && SOCK_STREAM == 1 && SOCK_DGRAM == 2);
static_assert(IPPROTO_TCP == 6 && IPPROTO_UDP == 17);
static_assert((sigmask(SIGHUP) | sigmask(SIGINT) | sigmask(SIGQUIT) | sigmask(SIGTERM) | sigmask(SIGWINCH) | sigmask(SIGUSR1)
    | sigmask(SIGUSR2)) == 0x68004007 && sizeof(sigset_t) == 4);
static_assert(sizeof(struct stat) == 144 && sizeof(struct termios) == 72 && sizeof(sockaddr_storage) == 128);
static_assert(PATH_MAX == 1024 && PROC_PIDPATHINFO_MAXSIZE == 4096 && sizeof(struct iovec) == 16);
// `RattleLinux.Messages` reads these as Linux's, which they share but for their sizes.
static_assert(sizeof(struct msghdr) == 48 && offsetof(struct msghdr, msg_namelen) == 8 && offsetof(struct msghdr, msg_iov) == 16);
static_assert(offsetof(struct msghdr, msg_iovlen) == 24 && sizeof(((struct msghdr *)0)->msg_iovlen) == 4);
static_assert(offsetof(struct msghdr, msg_control) == 32 && offsetof(struct msghdr, msg_controllen) == 40);
static_assert(sizeof(((struct msghdr *)0)->msg_controllen) == 4 && offsetof(struct msghdr, msg_flags) == 44);
// std writes or reads these byte by byte.
static_assert(sizeof(struct pollfd) == 8 && offsetof(struct pollfd, events) == 4 && offsetof(struct pollfd, revents) == 6);
static_assert(offsetof(struct sockaddr, sa_len) == 0 && offsetof(struct sockaddr, sa_family) == 1);
static_assert(sizeof(sockaddr_in) == 16 && offsetof(sockaddr_in, sin_port) == 2 && offsetof(sockaddr_in, sin_addr) == 4);
static_assert(sizeof(sockaddr_in6) == 28 && offsetof(sockaddr_in6, sin6_port) == 2 && offsetof(sockaddr_in6, sin6_flowinfo) == 4);
static_assert(offsetof(sockaddr_in6, sin6_addr) == 8 && offsetof(sockaddr_in6, sin6_scope_id) == 24);
static_assert(offsetof(sockaddr_un, sun_path) == 2 && sizeof(struct timespec) == 16 && sizeof(struct timeval) == 16);
static_assert(offsetof(struct timespec, tv_nsec) == 8 && offsetof(struct timeval, tv_usec) == 8);
static_assert(sizeof(struct attrlist) == 24 && offsetof(struct attrlist, commonattr) == 4 && ATTR_BIT_MAP_COUNT == 5);
static_assert(sizeof(struct kevent) == 32 && offsetof(struct kevent, filter) == 8 && offsetof(struct kevent, flags) == 10);
static_assert(EVFILT_SIGNAL == -6 && EV_ADD == 1);
"""


def numbers_of(name):
    if name in NUMBERS:
        return NUMBERS[name]
    option = re.sub(r"^[gs]etsockopt_", "", name)
    return [LEVELS.get(option.split("_")[0], "SOL_SOCKET"), OPTIONS.get(option, option.upper())]


def checks_of(row):
    """The row's name, and what Clang has to agree on."""
    name = re.match(r'"(\w+)"', row)[1]
    symbol = re.search(r'symbol\s*=\s*"(\w+)"', row)[1]
    named = re.search(r"fixed\s*=\s*(?:Option\.)?(?:none|some (\d+))", row)[1]
    result = re.search(r"result\s*=\s*(?:\w+\.)*(\w+)", row)[1]
    test = row.split("test")[-1]
    kinds = re.split(r"∷|,", re.search(r"kinds\s*=\s*(.*?);\s*test\s*=", row)[1])
    kinds = [re.sub(r"\b(?:\w+\.)+(?=\w)", "", kind).strip(" ()[]") for kind in kinds]
    kinds = [kind for kind in kinds if kind]
    count = int(named or len(kinds))
    function = f"Function<decltype({symbol})>"
    found = [
        (f"{function}::count == {count}", "how many arguments it names"),
        (f"{function}::open == {str(named is not None).lower()}", "whether it has `...`"),
        (f"sizeof({function}::result) == {8 if result == 'wide' else 4}", "its result"),
    ]
    for index, kind in enumerate(kinds[:count]):
        word = kind.split()[0]
        if (symbol, index) == ("getattrlistbulk", 1):
            word = "output"  # C has no `const` for this request, which the manual says is only read.
        if (name, index) in NULLS:
            word = "null"
            found.append((str(bool(re.search(NULLS[name, index], test))).lower(), "a null pointer that its test lets be another"))
        size, item = (re.search(it, kind) for it in (r"fixed (\d+)", r"items \d+ (\d+)"))
        size, item = (it[1] if it else 0 for it in (size, item))
        found.append((f"fits<{function}::at<{index}>>(Kind::{word}, {size}, {item})", f"argument {index}"))
    command = re.search(r"has_command \d+ \(?\[?(.*?)\[?\]", test)
    if command:
        values, names = re.findall(r"\d+", command[1]), numbers_of(name)
        found += [(f"(unsigned long){it} == {value}ul", it) for value, it in zip(values, names, strict=False)]
        if name.startswith("setsockopt"):
            value = next((it for end, it in VALUES.items() if re.search(end + "$", name)), "int")
            found.append((f"sizeof({value}) == {values[3]}", "the size of its value"))
    return name, [f'static_assert({holds}, "{name}: {what}");' for holds, what in found]


def files_of_std(own, library):
    """Each file of std that macOS uses and that says something to it, by its path in the crate."""
    found = {str(it.relative_to(own)): it for it in Path(own).rglob("*") if it.suffix in (".rt", ".antt")}
    for file in (Path(library) / "src").rglob("*.rt"):
        path = str(file.relative_to(library))
        inside = path.removeprefix("src/")
        if re.split(r"[/.]", inside)[0] in SHARED and not inside.startswith(NOT_SHARED):
            found.setdefault(path, file)
    return sorted(found.items())


def constants_of(text):
    """What C has to agree on for each constant that has a number, and "false" for one that this can't read."""
    found = re.findall(r"\bconst ([A-Z]\w*): ([^=]+) = (.*\d.*)", text)
    found += [(name, "u32", value) for name, value in re.findall(r"^([A-Z][A-Z\d_]+) = (\d\w*)$", text, re.MULTILINE)]
    for name, width, value in found:
        value, it = value.rstrip(";"), TYPES.get(width, "unsigned")
        if name in NOT_IN_C or "numbers::" in value or value.startswith('"'):
            continue
        if re.fullmatch(r"-?\d\w*|Errno\(\d+\)", value) and (name not in WIDE or width == "i64"):
            value = re.sub(r"^Errno\((\d+)\)", r"\1", value).replace("_", "").replace("0o", "0")
            in_c = {"INVALID_ARGUMENT": "EINVAL"}.get(name, OWN_NAMES.get(name, name))
            # An error in a call's answer is negative.
            sign = "-" if width == "isize" and name in OWN_NAMES else ""
            yield name, f"({it})({sign}({in_c})) == ({it}){value}"
        elif re.fullmatch(r"SOCK_CLOEXEC \+ \d", value):
            yield name, f"{ {'STREAM': 'SOCK_STREAM', 'DATAGRAMS': 'SOCK_DGRAM'}[name] } == {value[-1]}"
        elif name == "LISTING":
            asked = int.from_bytes([int(byte, 0) for byte in value.strip("[]").split(", ")][4:8], "little")
            attributes = "ATTR_CMN_RETURNED_ATTRS | ATTR_CMN_NAME | ATTR_CMN_OBJTYPE | ATTR_CMN_FILEID"
            yield name, f"({attributes}) == {asked}u"
        elif name != "CHANGES":
            yield f"{name}, which this can't read", "false"


def numbers_in_code(text):
    """The sort of each number that has no name, its place, and what C has to agree on."""
    for value, name in re.findall(r'(\d+) => " \((SIG\w+)\)"', text):
        yield "signal's name", name, f"{name} == {value}"
    for pattern in (r"\bSignal(?:::|\.)(?P<name>\w+) =>? (?P<value>\d+)", r"(?P<value>\d+) => Some\(Signal::(?P<name>\w+)\)"):
        for it in re.finditer(pattern, text):
            yield "signal", it["name"], f"{SIGNALS[it['name']]} == {it['value']}"
    # A kqueue has to hear of each signal, and of no other.
    changes = re.findall(r"\bchange (\d+)\b", text)
    changes += re.findall(r"^ +(\d+), 0, 0, 0, 0, 0, 0, 0, 0xfa, 0xff, 1,", text, re.MULTILINE)
    if changes:
        listed = " | ".join(f"1u << {it}" for it in changes)
        yield "list of changes", "changes", f"({listed}) == ({' | '.join(f'1u << {it}' for it in SIGNALS.values())})"
    for value, kind in re.findall(r"([\w:]+) => ErrorKind::(\w+)", text):
        if value != "_":
            name = value.removeprefix("numbers::")
            yield "error", kind, " || ".join(f"{it} == {name}" for it in ERRORS[kind])
    for end, value in re.findall(r"Shutdown::(\w+) => (\d+)", text):
        yield "end of a socket", end, f"{ENDS[end]} == {value}"
    for value, kind, name in re.findall(r"(\d+) => (\d+), +// (V[A-Z]+)", text):
        yield "kind of file", name, f"{name} == {value} && {KINDS[name]} >> 12 == {kind}"
    for field, bits, at in re.findall(r"(\w+)(?::| =) [ui](\d+)_at\(bytes, (\d+)\)", text):
        it = FIELDS[field]
        yield "offset", field, f"offsetof(struct stat, {it}) == {at} && 8 * sizeof(((struct stat *)0)->{it}) == {bits}"
    for value in re.findall(r"\$flags & !(0x\w+)|has_only_the_bits (0x\w+)", text):
        yield "flags of an open", "all", f"allowed_in_open == {''.join(value).replace('_', '')}"
    for value, said in re.findall(r'(\d+) => Some\("(.*)"\)', text):
        yield "error's text", value, str(os.strerror(int(value)) == said).lower()


def checks_of_std(own, library):
    """What Clang has to agree on in std's files for macOS. A constant that C doesn't know is an error too."""
    found, counts = [], dict.fromkeys(AT_LEAST, 0)
    for path, file in files_of_std(own, library):
        text = file.read_text(encoding="utf-8")
        numbers = [("constant", name, holds) for name, holds in constants_of(text)]
        for sort, name, holds in (*numbers, *numbers_in_code(text)):
            counts[sort] = counts.get(sort, 0) + 1
            found.append(f'static_assert({holds}, "{path}: {sort} {name}");')
    print(f"{len(found)} of std's numbers:", ", ".join(f"{sort} {count}" for sort, count in counts.items()))
    few = [sort for sort, least in AT_LEAST.items() if counts[sort] < least]
    too_few = [f"error: only {counts[sort]} for '{sort}', and not {AT_LEAST[sort]}" for sort in few]
    return found, too_few


def main(file, *std):
    rows = re.split(r"record \{\s*name\s*=\s*", " ".join(Path(file).read_text(encoding="utf-8").split()))[1:]
    if len(rows) < 80:
        raise SystemExit(f"read only {len(rows)} rows")
    checks = [check for row in rows for check in checks_of(row)[1]]
    of_std, too_few = checks_of_std(*std) if std else ([], [])
    checks += of_std
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "check.cc"
        source.write_text(SOURCE + "\n".join(checks) + "\n", encoding="utf-8")
        options = ["-target", "arm64-apple-macos15", "-std=c++17", "-ferror-limit=0", "-Wno-everything", "-fsyntax-only"]
        said = subprocess.run(["xcrun", "clang++", *options, source], capture_output=True, text=True, check=False)
    errors = [line for line in said.stderr.splitlines() if "error:" in line] + too_few
    print(*errors, f"{len(rows)} rows, {len(checks)} facts, {len(errors)} wrong", sep="\n")
    return bool(errors or said.returncode)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) in (2, 4) else __doc__)
