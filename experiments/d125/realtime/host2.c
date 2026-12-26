/* host LIB FRAMES SECONDS [OUT.f32]: call LIB's rt_process from a thread C made, once per block period, and time it.
 * No audio client: the thread sleeps to the next period. malloc and friends are counted here, for every library. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <math.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <xmmintrin.h>
typedef struct { float g[8], z[32]; } State;
static uint32_t (*process)(State *, const float *, size_t, float *, size_t, float *, size_t);
static uint64_t (*allocs)(void);
static _Thread_local uint64_t mallocs;
extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t), *__libc_memalign(size_t, size_t);
void *malloc(size_t n) { mallocs++; return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { mallocs++; return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { mallocs++; return __libc_realloc(p, n); }
void *aligned_alloc(size_t a, size_t n) { mallocs++; return __libc_memalign(a, n); }
int posix_memalign(void **p, size_t a, size_t n) { mallocs++; *p = __libc_memalign(a, n); return *p ? 0 : 12; }
static int frames, policy_ok; static double seconds; static const char *out;
static int cmp(const void *a, const void *b) { uint32_t x = *(uint32_t *)a, y = *(uint32_t *)b; return (x > y) - (x < y); }
static uint64_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static uint32_t (*both[2])(State *, const float *, size_t, float *, size_t, float *, size_t);
static void *audio(void *unused) {
    _mm_setcsr(_mm_getcsr() | 0x8040); struct sched_param sp = { .sched_priority = 10 };
    policy_ok = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) == 0;
    static State st[2]; static float in[1024], l[1024], r[1024]; uint32_t rng = 1; uint64_t period = frames * 1000000000ull / 48000;
    for (int s = 0; s < 8; s++) { float hz = s % 2 ? 12000.f - 500.f * s : 40.f + 20.f * s, g = tanf(3.14159265f * hz / 48000.f); st[0].g[s] = st[1].g[s] = g / (1.f + g); }
    int blocks = (int)(seconds * 48000 / frames), n[2] = { 0, 0 }, late = 0; uint32_t *ns[2] = { __libc_malloc(blocks * 4u), __libc_malloc(blocks * 4u) }; memset(ns[0], 1, blocks * 4u); memset(ns[1], 1, blocks * 4u);
    uint64_t next = now();
    for (int b = 0; b < blocks; b++) {
        for (int i = 0; i < frames; i++) { rng = rng * 1664525u + 1013904223u; in[i] = (int32_t)rng / 4294967296.f; }
        int k = __builtin_popcount(rng) & 1; uint64_t t = now(); both[k](&st[k], in, frames, l, frames, r, frames); ns[k][n[k]++] = now() - t;
        next += period; struct timespec ts = { next / 1000000000ull, next % 1000000000ull };
        if (now() > next) { late++; next = now(); } else clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
    }
    for (int k = 0; k < 2; k++) { qsort(ns[k], n[k], 4, cmp); int over = 0; for (int i = 0; i < n[k]; i++) over += ns[k][i] > period / 10;
        printf("%s %d frames, %d blocks: median %.2f, p99 %.2f, p99.9 %.2f, p99.99 %.2f, worst %.2f us, over 10 %%: %d, late in run %d\n", k ? "rust " : "blood", frames, n[k], ns[k][n[k] / 2] / 1e3, ns[k][(int)(n[k] * .99)] / 1e3, ns[k][(int)(n[k] * .999)] / 1e3, ns[k][(int)(n[k] * .9999)] / 1e3, ns[k][n[k] - 1] / 1e3, over, late); }
    return NULL;
}
int main(int argc, char **argv) {
    for (int k = 0; k < 2; k++) { void *lib = dlopen(argv[1 + k], RTLD_NOW); if (!lib) { puts(dlerror()); return 1; } both[k] = dlsym(lib, "rt_process"); }
    frames = atoi(argv[3]); seconds = atof(argv[4]); pthread_t t; pthread_create(&t, NULL, audio, NULL); pthread_join(t, NULL); return 0;
}
