/* What runs while denormals are off, which offline is exactly the audio threads' share: LD_PRELOAD it into `section`. At the
   end it prints the heap calls, locks and opened files, by who made them: the host's own have to be 0. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <fenv.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t);
extern void __libc_free(void *);
static __thread int on __attribute__((tls_model("initial-exec")));
static long in_host[3], in_plugins[3], outside, blocks;
static char *exe_from, *exe_to;
static void note(int what, void *from) {
    int host = (char *)from >= exe_from && (char *)from < exe_to;
    if (!on) { if (host) __atomic_add_fetch(&outside, 1, 5); return; }
    __atomic_add_fetch(host ? &in_host[what] : &in_plugins[what], 1, 5);
}
#define HERE __builtin_return_address(0)
void *malloc(size_t n) { note(0, HERE); return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { note(0, HERE); return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { note(0, HERE); return __libc_realloc(p, n); }
void free(void *p) { if (p) note(0, HERE); __libc_free(p); }
void *mmap(void *a, size_t n, int p, int f, int fd, off_t o) {
    static void *(*real)(void *, size_t, int, int, int, off_t);
    if (!real) real = dlsym(RTLD_NEXT, "mmap");
    note(0, HERE);
    return real(a, n, p, f, fd, o);
}
int pthread_mutex_lock(pthread_mutex_t *m) {
    static int (*real)(pthread_mutex_t *);
    if (!real) real = dlsym(RTLD_NEXT, "pthread_mutex_lock");
    note(1, HERE);
    return real(m);
}
int open(const char *p, int f, ...) {
    static int (*real)(const char *, int, ...);
    if (!real) real = dlsym(RTLD_NEXT, "open");
    note(2, HERE);
    va_list a; va_start(a, f); int m = va_arg(a, int); va_end(a);
    return real(p, f, m);
}
int fesetenv(const fenv_t *e) {
    static int (*real)(const fenv_t *);
    if (!real) real = dlsym(RTLD_NEXT, "fesetenv");
    int r = real(e);
    on = (e->__mxcsr & 0x8040) == 0x8040;
    blocks += on;
    return r;
}
__attribute__((constructor)) static void start(void) {
    char line[512], first[256] = "";
    FILE *f = fopen("/proc/self/maps", "r");
    while (f && fgets(line, sizeof line, f)) {
        char *a, *b, path[256] = "";
        sscanf(line, "%p-%p %*s %*s %*s %*s %255s", (void **)&a, (void **)&b, path);
        if (!*first) { strcpy(first, path); exe_from = a; }
        if (!strcmp(first, path)) exe_to = b;
    }
    if (f) fclose(f);
}
__attribute__((destructor)) static void end(void) {
    fprintf(stderr, "in %ld blocks: the host %ld heap calls, %ld locks, %ld files; plugins %ld, %ld, %ld; the host between blocks %ld\n",
            blocks, in_host[0], in_host[1], in_host[2], in_plugins[0], in_plugins[1], in_plugins[2], outside);
}
