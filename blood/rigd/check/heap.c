/* LD_PRELOAD in the Blood rigd: every heap call on an audio thread from its second cycle on, with who made it.
 * A cycle starts at the thread's first jack_port_get_buffer and ends when it next waits for events, so libjack's own end of a
 * cycle is in it. Calls between jack_cycle_signal and that wait are counted apart: "after the signal" of a last cycle the thread
 * is on its way out, and there is no next one. (The Rust rigd finds libjack with dlopen, which this doesn't see.) At the end, for each place: how often,
 * in which cycles, and the calls that led there as MODULE+OFFSET. HEAP_FROM: count from this cycle on, not from 2.
 * HEAP_HELD=FILE: a line a second there, on any thread: seconds, and the bytes the program itself (not its libraries) has asked for
 * and not given back: from the heap, and what it has touched of its own mmaps, whose size says little (a runtime reserves gigabytes). */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <link.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/epoll.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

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

/* What the program holds: its own calls, told by where they return to. */
static struct held { struct held *next; void *p; size_t n; int map; } *held[65536];
static pthread_mutex_t held_lock = PTHREAD_MUTEX_INITIALIZER;
static char *low, *high; /* the program's code and data */
static long bytes;
#define OURS (low && (char *)__builtin_return_address(0) >= low && (char *)__builtin_return_address(0) < high)
static struct held **row(void *p) { return &held[((unsigned long)p >> 4) * 0x9E3779B97F4A7C15ul >> 48]; }
static struct { char *p; size_t n; } maps[4096];
static void *keep_as(void *p, size_t n, int ours, int map) {
    if (!ours || !p || p == MAP_FAILED) return p;
    struct held *h = __libc_malloc(sizeof *h);
    pthread_mutex_lock(&held_lock);
    *h = (struct held){*row(p), p, n, map}, *row(p) = h;
    if (!map) bytes += n;
    for (int i = 0; map && i < 4096; i++) if (!maps[i].p) { maps[i].p = p, maps[i].n = n; break; }
    pthread_mutex_unlock(&held_lock);
    return p;
}
static void *keep(void *p, size_t n, int ours) { return keep_as(p, n, ours, 0); }
static void drop(void *p) {
    if (!low || !p || !*row(p)) return;
    pthread_mutex_lock(&held_lock);
    for (struct held **h = row(p); *h; h = &(*h)->next)
        if ((*h)->p == p) {
            struct held *gone = *h;
            *h = gone->next;
            if (!gone->map) bytes -= gone->n;
            for (int i = 0; gone->map && i < 4096; i++) if (maps[i].p == p) { maps[i].p = 0; break; }
            __libc_free(gone);
            break;
        }
    pthread_mutex_unlock(&held_lock);
}
static int program(struct dl_phdr_info *i, size_t n, void *x) { /* the first one is the program */
    char *a = (char *)-1, *b = 0;
    for (int k = 0; k < i->dlpi_phnum; k++)
        if (i->dlpi_phdr[k].p_type == PT_LOAD) {
            char *from = (char *)i->dlpi_addr + i->dlpi_phdr[k].p_vaddr, *to = from + i->dlpi_phdr[k].p_memsz;
            a = from < a ? from : a, b = to > b ? to : b;
        }
    high = b, low = a;
    return 1;
}
static long touched(void) { /* pages of ours in memory, in bytes */
    static unsigned char in[65536];
    long pages = 0;
    pthread_mutex_lock(&held_lock);
    for (int i = 0; i < 4096; i++)
        for (size_t at = 0; maps[i].p && at < maps[i].n; at += sizeof in * 4096) {
            size_t n = maps[i].n - at < sizeof in * 4096 ? maps[i].n - at : sizeof in * 4096;
            if (!mincore(maps[i].p + at, n, in)) for (size_t k = 0; k < (n + 4095) / 4096; k++) pages += in[k] & 1;
        }
    pthread_mutex_unlock(&held_lock);
    return pages * 4096;
}
static void *say(void *x) {
    FILE *f = fopen(getenv("HEAP_HELD"), "w");
    struct timespec t;
    sigset_t all;
    sigfillset(&all), pthread_sigmask(SIG_BLOCK, &all, 0); /* or it takes the SIGINT that rigd waits for */
    for (;;) {
        clock_gettime(CLOCK_REALTIME, &t);
        fprintf(f, "%ld %ld\n", t.tv_sec, __atomic_load_n(&bytes, __ATOMIC_RELAXED) + touched()), fflush(f);
        sleep(1);
    }
}

void *malloc(size_t n) { note("malloc"); return keep(__libc_malloc(n), n, OURS); }
void *calloc(size_t a, size_t b) { note("calloc"); return keep(__libc_calloc(a, b), a * b, OURS); }
void *realloc(void *p, size_t n) { note("realloc"); drop(p); return keep(__libc_realloc(p, n), n, OURS); }
void *memalign(size_t a, size_t n) { note("memalign"); return keep(__libc_memalign(a, n), n, OURS); }
void *aligned_alloc(size_t a, size_t n) { note("aligned_alloc"); return keep(__libc_memalign(a, n), n, OURS); }
int posix_memalign(void **p, size_t a, size_t n) { note("posix_memalign"); *p = keep(__libc_memalign(a, n), n, OURS); return *p ? 0 : 12; }
void free(void *p) { if (p) note("free"); drop(p); __libc_free(p); }
void *mmap(void *at, size_t n, int prot, int flags, int fd, off_t from) { return keep_as((void *)syscall(SYS_mmap, at, n, prot, flags, fd, from), n, OURS, 1); }
int munmap(void *p, size_t n) { drop(p); return syscall(SYS_munmap, p, n); }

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
    pthread_t t;
    if (getenv("HEAP_HELD")) dl_iterate_phdr(program, 0), pthread_create(&t, 0, say, 0);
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
