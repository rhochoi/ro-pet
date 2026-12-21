/* ro.app의 실행 파일(CFBundleExecutable). Contents/Resources/ro-launch.sh를 자식으로 띄우고 끝날 때까지 기다린다.
 *
 * 왜 셸 스크립트를 바로 실행 파일로 두지 않나: 스크립트가 exec로 번들 Python이 되면 앱 프로세스가 python3가 되어,
 * macOS 권한(폴더·다른 앱 데이터 접근)이 ro.app 대신 python3 쪽에 붙을 수 있다. 이 실행기가 앱 프로세스로 남으면
 * 자식들(Python·펫 화면)의 접근은 책임 프로세스인 ro.app(번들 ID·Developer ID 서명)으로 묶인다.
 * 업데이트 뒤 같은 권한을 다시 묻는다는 사용자 보고(2026-12-12)에 따른 조치다.
 * 받은 종료 신호(Sparkle 업데이트·로그아웃)는 자식에게 그대로 넘긴다. */
#include <errno.h>
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <signal.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static volatile pid_t child = 0;

static void forward(int sig) {
    if (child > 0) kill(child, sig);
}

int main(void) {
    char exe[PATH_MAX], real[PATH_MAX], script[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0 || !realpath(exe, real)) return 1;
    char *macos = dirname(real);                      /* .../ro.app/Contents/MacOS */
    if (snprintf(script, sizeof(script), "%s/../Resources/ro-launch.sh", macos) >= (int)sizeof(script)) return 1;

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = forward;
    sigemptyset(&sa.sa_mask);
    int sigs[] = {SIGTERM, SIGINT, SIGHUP, SIGQUIT};
    for (size_t i = 0; i < sizeof(sigs) / sizeof(sigs[0]); i++) sigaction(sigs[i], &sa, NULL);

    char *argv[] = {"/bin/bash", script, NULL};
    pid_t pid;
    if (posix_spawn(&pid, "/bin/bash", NULL, NULL, argv, environ) != 0) return 1;
    child = pid;

    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) return 1;
    }
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    return 128 + (WIFSIGNALED(status) ? WTERMSIG(status) : 0);
}
