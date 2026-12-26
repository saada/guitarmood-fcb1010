/* LD_PRELOAD in either rigd: heap calls on threads while they run a cycle of a client, after its first 1000.
 * A cycle starts at the first jack_port_get_buffer and ends at the next wait for events, which both kinds of client do. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/epoll.h>
static _Thread_local int inside, cycles;
static atomic_long heap, seen;
static void note(void) { if (inside && cycles > 1000) atomic_fetch_add(&heap, 1); }
extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t);
extern void __libc_free(void *);
void *malloc(size_t n) { note(); return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { note(); return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { note(); return __libc_realloc(p, n); }
void free(void *p) { if (p) note(); __libc_free(p); }
void *jack_port_get_buffer(void *p, unsigned n) {
    static void *(*real)(void *, unsigned);
    if (!real) real = dlsym(RTLD_NEXT, "jack_port_get_buffer");
    if (!inside) inside = 1, cycles++, atomic_fetch_add(&seen, 1);
    return real(p, n);
}
int epoll_wait(int fd, struct epoll_event *e, int n, int ms) {
    static int (*real)(int, struct epoll_event *, int, int);
    if (!real) real = dlsym(RTLD_NEXT, "epoll_wait");
    inside = 0;
    return real(fd, e, n, ms);
}
__attribute__((destructor)) static void end(void) { fprintf(stderr, "heap calls inside %ld cycles: %ld\n", atomic_load(&seen), atomic_load(&heap)); }
