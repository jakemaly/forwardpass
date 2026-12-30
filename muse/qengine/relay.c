#include <arpa/inet.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
static void pump(int a, int b) {
    struct pollfd p[2] = {{a, POLLIN, 0}, {b, POLLIN, 0}};
    char buf[65536];
    for (;;) {
        if (poll(p, 2, -1) < 0) return;
        for (int i = 0; i < 2; i++) {
            if (!(p[i].revents & (POLLIN | POLLHUP | POLLERR))) continue;
            ssize_t n = read(p[i].fd, buf, sizeof buf);
            if (n <= 0) return;
            for (ssize_t o = 0; o < n;) {
                ssize_t w = write(p[1 - i].fd, buf + o, n - o);
                if (w <= 0) return;
                o += w;
            }
        }
    }
}
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    signal(SIGCHLD, SIG_IGN);
    signal(SIGHUP, SIG_IGN);
    int l = socket(AF_INET, SOCK_STREAM, 0), on = 1;
    setsockopt(l, SOL_SOCKET, SO_REUSEADDR, &on, sizeof on);
    struct sockaddr_in in = {.sin_family = AF_INET, .sin_port = htons(atoi(argv[1])), .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    if (bind(l, (void *)&in, sizeof in) || listen(l, 16)) return 1;
    if (daemon(0, 0)) return 1;
    for (;;) {
        int c = accept(l, 0, 0);
        if (c < 0) continue;
        if (fork() == 0) {
            struct sockaddr_un un = {.sun_family = AF_UNIX};
            strncpy(un.sun_path, argv[2], sizeof un.sun_path - 1);
            int u = socket(AF_UNIX, SOCK_STREAM, 0);
            if (!connect(u, (void *)&un, sizeof un)) pump(c, u);
            _exit(0);
        }
        close(c);
    }
}
