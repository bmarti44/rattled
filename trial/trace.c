// Runs a command, and adds a line to $TRACE: start, end, seconds of user and system, KiB at most, small and large page
// faults, exit status, the command, its first word, the crate and the output.
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now(void) {
  struct timespec it;
  clock_gettime(CLOCK_REALTIME, &it);
  return it.tv_sec + it.tv_nsec / 1e9;
}

static double seconds(struct timeval it) { return it.tv_sec + it.tv_usec / 1e6; }

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  double start = now();
  pid_t child = fork();
  if (child < 0) { perror("fork"); return 126; }
  if (child == 0) { execvp(argv[1], argv + 1); perror(argv[1]); _exit(127); }
  int status;
  struct rusage used;
  while (wait4(child, &status, 0, &used) < 0) {}
  double end = now();
  int code = WIFEXITED(status) ? WEXITSTATUS(status) : 128 + WTERMSIG(status);
  const char *crate = "-", *output = "-", *path = getenv("TRACE");
  for (int i = 2; i + 1 < argc; i++) {
    if (!strcmp(argv[i], "--crate-name")) crate = argv[i + 1];
    if (!strcmp(argv[i], "--output")) output = argv[i + 1];
  }
  int file = path ? open(path, O_WRONLY | O_APPEND | O_CREAT, 0644) : -1;
  if (file >= 0)
    dprintf(file, "%.3f %.3f %.3f %.3f %ld %ld %ld %d %s %s %s %s\n", start, end, seconds(used.ru_utime), seconds(used.ru_stime),
            used.ru_maxrss, used.ru_minflt, used.ru_majflt, code, argv[1], argc > 2 ? argv[2] : "-", crate, output);
  return code;
}
