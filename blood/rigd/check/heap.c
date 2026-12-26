/* LD_PRELOAD in the Blood rigd: every heap call on an audio thread from its second cycle on, with who made it.
 * A cycle starts at the thread's first jack_port_get_buffer and ends when it next waits for events, so libjack's own end of a
 * cycle is in it. Calls between jack_cycle_signal and that wait are counted apart: "after the signal" of a last cycle the thread
 * is on its way out, and there is no next one. (The Rust rigd finds libjack with dlopen, which this doesn't see.) At the end, for each place: how often,
 * in which cycles, and the calls that led there as MODULE+OFFSET. HEAP_FROM: count from this cycle on, not from 2. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>

#define DEPTH 24
#define PLACES 512
static struct place { void *at[DEPTH]; int depth, first, last; long n; const char *what; char thread[16]; int signaled; } places[PLACES];
static int used, from = 2;
static long seen;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static _Thread_local int inside, cycles, busy, signaled;

extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t), *__libc_memalign(size_t, size_t);
extern void __libc_free(void *);

static void note(const char *what) {
    if (!inside || busy || cycles < from) return;
    busy = 1;
    void *at[DEPTH];
    int depth = backtrace(at, DEPTH);
    pthread_mutex_lock(&lock);
    int i = 0;
    while (i < used && !(places[i].depth == depth && places[i].signaled == signaled && !memcmp(places[i].at, at, depth * sizeof *at))) i++;
    if (i < PLACES) {
        if (i == used) {
            used++, places[i].depth = depth, places[i].first = cycles, places[i].what = what, places[i].signaled = signaled;
            memcpy(places[i].at, at, sizeof at);
            pthread_getname_np(pthread_self(), places[i].thread, 16);
        }
        places[i].n++, places[i].last = cycles;
    }
    pthread_mutex_unlock(&lock);
    busy = 0;
}
void *malloc(size_t n) { note("malloc"); return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { note("calloc"); return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { note("realloc"); return __libc_realloc(p, n); }
void *memalign(size_t a, size_t n) { note("memalign"); return __libc_memalign(a, n); }
void *aligned_alloc(size_t a, size_t n) { note("aligned_alloc"); return __libc_memalign(a, n); }
int posix_memalign(void **p, size_t a, size_t n) { note("posix_memalign"); *p = __libc_memalign(a, n); return *p ? 0 : 12; }
void free(void *p) { if (p) note("free"); __libc_free(p); }

void *jack_port_get_buffer(void *p, unsigned n) {
    static void *(*real)(void *, unsigned);
    if (!real) real = dlsym(RTLD_NEXT, "jack_port_get_buffer");
    if (!inside) inside = 1, signaled = 0, cycles++, __atomic_fetch_add(&seen, 1, __ATOMIC_RELAXED);
    return real(p, n);
}
void jack_cycle_signal(void *c, int status) {
    static void (*real)(void *, int);
    if (!real) real = dlsym(RTLD_NEXT, "jack_cycle_signal");
    real(c, status);
    signaled = 1;
}
int epoll_wait(int fd, struct epoll_event *e, int n, int ms) {
    static int (*real)(int, struct epoll_event *, int, int);
    if (!real) real = dlsym(RTLD_NEXT, "epoll_wait");
    inside = 0;
    return real(fd, e, n, ms);
}
__attribute__((constructor)) static void begin(void) {
    void *a[2];
    backtrace(a, 2); /* it loads libgcc the first time */
    if (getenv("HEAP_FROM")) from = atoi(getenv("HEAP_FROM"));
}
__attribute__((destructor)) static void end(void) {
    FILE *f = fopen(getenv("HEAP_LOG") ? getenv("HEAP_LOG") : "/dev/stderr", "w");
    long all = 0, out = 0;
    for (int i = 0; i < used; i++) *(places[i].signaled ? &out : &all) += places[i].n;
    fprintf(f, "%ld heap calls inside %ld cycles, %ld after the signal, from %d places\n", all, seen, out, used);
    for (int i = 0; i < used; i++) {
        fprintf(f, "%ld x %s, cycles %d-%d of their thread (%s)%s\n", places[i].n, places[i].what, places[i].first, places[i].last, places[i].thread, places[i].signaled ? ", after the signal" : "");
        for (int k = 1; k < places[i].depth; k++) {
            Dl_info d;
            if (dladdr(places[i].at[k], &d) && d.dli_fname) {
                const char *m = strrchr(d.dli_fname, '/');
                fprintf(f, "    %s+0x%lx %s\n", m ? m + 1 : d.dli_fname, (char *)places[i].at[k] - (char *)d.dli_fbase, d.dli_sname ? d.dli_sname : "");
            } else fprintf(f, "    %p\n", places[i].at[k]);
        }
    }
    fclose(f);
}
