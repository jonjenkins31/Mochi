/* Local-checkout launcher. Keep Python/Qt in a fresh process session. */
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t child_pid = -1;
static void forward_signal(int signal_number) {
    if (child_pid > 0) kill((pid_t)child_pid, signal_number);
}

int main(void) {
    unsetenv("__CFBundleIdentifier");
    if (chdir(MOCHI_ROOT) != 0) { perror("Mochi checkout"); return 1; }
    int log = open(".mochi/desktop.log", O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (log < 0) { perror("Mochi log"); return 1; }
    if (dup2(log, STDOUT_FILENO) < 0 || dup2(log, STDERR_FILENO) < 0) return 1;
    close(log);
    pid_t child = fork();
    if (child < 0) { perror("Mochi launch"); return 1; }
    if (child == 0) {
        if (setsid() < 0) { perror("Mochi session"); _exit(1); }
        execl(MOCHI_PYTHON, "python", "main.py", (char *)NULL);
        perror("Mochi Python");
        _exit(127);
    }
    child_pid = child;
    signal(SIGTERM, forward_signal);
    signal(SIGINT, forward_signal);
    int status;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) { perror("Mochi wait"); return 1; }
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
