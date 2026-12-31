"""status.py PID: what a process holds and has held at most, in the words of Linux's /proc/PID/status."""
import ctypes, sys
if sys.platform == "linux":
    print(open(f"/proc/{sys.argv[1]}/status").read())
    sys.exit()
info = (ctypes.c_uint64 * 40)()
if ctypes.CDLL("/usr/lib/libproc.dylib").proc_pid_rusage(int(sys.argv[1]), 4, ctypes.byref(info)) != 0:
    sys.exit(1)
# After 16 bytes of identity, as <sys/resource.h> orders them. macOS counts what was swapped out, and no clean page of a file.
print(f"VmHWM: {info[30] // 1024} kB\nVmRSS: {info[9] // 1024} kB\nRssAnon: {info[9] // 1024} kB\nRssFile: 0 kB\nVmSwap: 0 kB")
