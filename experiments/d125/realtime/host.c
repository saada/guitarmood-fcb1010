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
static void *audio(void *unused) {
    _mm_setcsr(_mm_getcsr() | 0x8040);
    struct sched_param sp = { .sched_priority = 10 };
    policy_ok = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp) == 0;
    State st; memset(&st, 0, sizeof st);
    for (int s = 0; s < 8; s++) { float hz = s % 2 ? 12000.f - 500.f * s : 40.f + 20.f * s, g = tanf(3.14159265f * hz / 48000.f); st.g[s] = g / (1.f + g); }
    int blocks = (int)(seconds * 48000 / frames); uint32_t *ns = __libc_malloc(blocks * 4u); memset(ns, 0, blocks * 4u);
    static float in[1024], l[1024], r[1024]; uint32_t rng = 1; uint64_t period = frames * 1000000000ull / 48000;
    FILE *f = out ? fopen(out, "wb") : NULL;
    uint64_t m0 = mallocs, b0 = allocs ? allocs() : 0, m1 = 0, b1 = 0, next = now(); int late = 0;
    for (int b = 0; b < blocks; b++) {
        for (int i = 0; i < frames; i++) { rng = rng * 1664525u + 1013904223u; in[i] = (int32_t)rng / 2147483648.f * (b % 64 < 40 ? 0.5f : 0.f); }
        uint64_t t = now(); process(&st, in, frames, l, frames, r, frames); ns[b] = now() - t;
        if (b == 0) { m1 = mallocs; b1 = allocs ? allocs() : 0; }
        if (f) { m1 += 0; fwrite(l, 4, frames, f); fwrite(r, 4, frames, f); }
        next += period; struct timespec ts = { next / 1000000000ull, next % 1000000000ull };
        if (now() > next) { late++; next = now(); } else if (!f) clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
    }
    uint64_t m2 = mallocs, b2 = allocs ? allocs() : 0; uint32_t first = ns[0];
    if (f) fclose(f);
    qsort(ns, blocks, 4, cmp);
    printf("%5d frames, period %8.1f us, %7d blocks, fifo %d: first %6.2f, median %6.2f, p99.9 %6.2f, worst %6.2f us (%.2f %% of the period), late %d; first call malloc %llu heap_allocs %llu, after it malloc %llu heap_allocs %llu\n",
        frames, period / 1e3, blocks, policy_ok, first / 1e3, ns[blocks / 2] / 1e3, ns[(int)(blocks * .999)] / 1e3, ns[blocks - 1] / 1e3, ns[blocks - 1] * 100. / period, late,
        (unsigned long long)(m1 - m0), (unsigned long long)(b1 - b0), (unsigned long long)(m2 - m1), (unsigned long long)(b2 - b1));
    return NULL;
}
static void *trapper(void *lib) {
    float (*trap)(const float *, size_t, uint64_t) = dlsym(lib, "rt_trap"); uint32_t (*code)(void) = dlsym(lib, "blood_cdylib_last_trap");
    uint64_t (*grow)(uint64_t) = dlsym(lib, "rt_grow"); if (!trap) return NULL; float xs[4] = { 1, 2, 3, 4 };
    uint64_t m = mallocs, b = allocs(); uint64_t n = grow(100000);
    printf("allocating on purpose: %llu items, malloc +%llu, heap_allocs +%llu\n", (unsigned long long)n, (unsigned long long)(mallocs - m), (unsigned long long)(allocs() - b));
    printf("in range %g; past the end %g, trap code %u; again in range %g\n", trap(xs, 4, 2), trap(xs, 4, 9), code ? code() : 0, trap(xs, 4, 1));
    return NULL;
}
int main(int argc, char **argv) {
    void *lib = dlopen(argv[1], RTLD_NOW); if (!lib) { puts(dlerror()); return 1; }
    process = dlsym(lib, "rt_process"); allocs = dlsym(lib, "rt_allocs"); frames = atoi(argv[2]); seconds = atof(argv[3]); out = argc > 4 ? argv[4] : NULL;
    pthread_t t; pthread_create(&t, NULL, seconds > 0 ? audio : trapper, lib); pthread_join(t, NULL); return 0;
}
