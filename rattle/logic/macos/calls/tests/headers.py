#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Changed by the Rattled project: it reads what AnTT printed, checks `waitpid` and `kill`, and is laid out as our scripts are.
"""headers.py ROWS [STD]: compares each row of macOS's calls with Apple's headers for arm64. It needs a Mac with Apple's tools.

ROWS is what `antt nf --whole src/Calls.antt every_row` prints. Clang then has to agree on every function's arguments:
how many there are, which are 32 bits wide, which are pointers and whether they are const, the size of each struct, and
how many come before `...`. It also has to agree on each command's number. This shows nothing about what a function does:
`facts.c` tries some of that.

STD is `targets/os/macos/std`. Clang then also has to agree on each number that a constant in those files has.
"""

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
    "fcopyfile_data": ["0", "COPYFILE_DATA"],
    "sigprocmask_block": ["SIG_BLOCK"],
    "kevent_change": ["0", "0", "0"],
    "kill_sigkill": ["SIGKILL"],
}
# These pass a null pointer as a number, at the index that the row's test holds at 0.
NULLS = {
    ("fcopyfile_data", 2): r"has_command 2 \(0 ∷",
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
    "CLOCK_MONOTONIC": "CLOCK_UPTIME_RAW",
    "DIRECTORY": "S_IFDIR >> 12",
    "CREATING": "O_WRONLY | O_CREAT | O_TRUNC | O_NOCTTY | O_CLOEXEC",
    "EXECUTABLE_BYTES": "PROC_PIDPATHINFO_MAXSIZE",
    "FLAGS": "O_NOCTTY | O_CLOEXEC",
    "HAS_KIND": "ATTR_CMN_OBJTYPE",
    "HAS_NUMBER": "ATTR_CMN_FILEID",
    "INTERRUPTED": "-EINTR",
    "IPV6_ADD_MEMBERSHIP": "IPV6_JOIN_GROUP",
    "IPV6_DROP_MEMBERSHIP": "IPV6_LEAVE_GROUP",
    "NO_SUCH_PROCESS": "-ESRCH",
    "ONLINE_PROCESSORS": "_SC_NPROCESSORS_ONLN",
    "OPENING": "O_NOCTTY | O_CLOEXEC",
    "REGULAR": "S_IFREG >> 12",
    "REMOVED": "ENOENT",
    "STATUS_BYTES": "sizeof(struct stat)",
    "SUN_PATH_BYTES": "sizeof(sockaddr_un::sun_path)",
    "TCGETS": "TIOCGETA",
    "TERMIOS_BYTES": "sizeof(struct termios)",
}
TYPES = {"u8": "unsigned char", "i32": "int", "i64": "long", "usize": "unsigned long"}
# These are std's own, and macOS never sees them, but for `NO_LIMIT`, which is -1.
NOT_IN_C = {
    *("AT_EMPTY_PATH", "NO_LIMIT", "SOCK_CLOEXEC"),
    *("AFTER_NAME", "BUFFER_BYTES", "NAME_OFFSET", "RETURNED_OFFSET", "UNKNOWN_KIND"),  # in a directory
    *("KNOWN", "MOST"),  # how many signals std knows, and how many random bytes it asks for
}
# A field of 64 bits holds these, so their low 32 bits aren't enough.
WIDE = {"UTIME_OMIT"}

SOURCE = r"""
#include <copyfile.h>
#include <cstddef>
#include <errno.h>
#include <fcntl.h>
#include <libproc.h>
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

// 0 for `void`, and for a struct that the headers don't define, as `copyfile_state_t` points to.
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
static_assert((O_ACCMODE | O_NONBLOCK | O_APPEND | O_SYNC | O_NOFOLLOW | O_CREAT | O_TRUNC | O_EXCL | O_NOCTTY | O_DIRECTORY
    | O_DSYNC | O_CLOEXEC) == 0x1520f8f);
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


def checks_of_std(folder):
    """What Clang has to agree on in std's files for macOS. A constant that C doesn't know is an error too."""
    found = []
    for file in sorted(it for it in Path(folder).rglob("*") if it.suffix in (".rt", ".antt")):
        text, where = file.read_text(encoding="utf-8"), file.relative_to(folder)
        numbers = re.findall(r"\bconst ([A-Z]\w*): (\w+) = (-?\d\w*);", text)
        numbers += [(name, "u32", value) for name, value in re.findall(r"^([A-Z][A-Z\d_]+) = (\d\w*)$", text, re.MULTILINE)]
        for name, width, value in (it for it in numbers if it[0] not in NOT_IN_C):
            it = TYPES.get(width, "unsigned")
            holds = f"({it})({OWN_NAMES.get(name, name)}) == ({it}){value.replace('_', '')}"
            found.append((holds if name not in WIDE or width == "i64" else "false", f"{where}: {name}"))
        found += [(f"{name} == {value}", f"{where}: {name}") for value, name in re.findall(r'(\d+) => " \((SIG\w+)\)"', text)]
    return [f'static_assert({holds}, "{what}");' for holds, what in found]


def main(file, *std):
    rows = re.split(r"record \{\s*name\s*=\s*", " ".join(Path(file).read_text(encoding="utf-8").split()))[1:]
    if len(rows) < 80:
        raise SystemExit(f"read only {len(rows)} rows")
    checks = [check for row in rows for check in checks_of(row)[1]]
    of_std = [check for folder in std for check in checks_of_std(folder)]
    if std and len(of_std) < 80:
        raise SystemExit(f"read only {len(of_std)} of std's constants")
    checks += of_std
    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "check.cc"
        source.write_text(SOURCE + "\n".join(checks) + "\n", encoding="utf-8")
        options = ["-target", "arm64-apple-macos15", "-std=c++17", "-ferror-limit=0", "-Wno-everything", "-fsyntax-only"]
        said = subprocess.run(["xcrun", "clang++", *options, source], capture_output=True, text=True, check=False)
    errors = [line for line in said.stderr.splitlines() if "error:" in line]
    print(*errors, f"{len(rows)} rows, {len(checks)} facts, {len(errors)} wrong", sep="\n")
    return bool(errors or said.returncode)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) in (2, 3) else __doc__)
