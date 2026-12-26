/* bench CPU LIB.so:name:MODE... : ns per stereo sample and user cycles, one pinned thread, 32-frame chunks as rigd runs them, the variants in
 * random order in each round, every output compared bit for bit with the first variant's. MODE: s = shipped_one/two, c = cut_one/two (per chunk),
 * p = cut_run, a call per sample. Cases: one low cut of two poles (level); low + high cut (double, delay, reverb); the same, high cut of two poles. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <linux/perf_event.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <xmmintrin.h>
typedef struct { uint32_t high, two; float f, to, g, v, ato, step; uint32_t left; float z[4]; } Cut;
typedef struct { float l, r; } Pair;
enum { N = 32, B = 600, ROUNDS = 200, MAXV = 24 };
typedef struct { char *name, mode; Pair (*run)(Cut *, float, float); void (*one)(Cut *, float *, size_t), (*two)(Cut *, Cut *, float *, size_t), (*start)(Cut *, float, uint32_t), (*tick)(Cut *); } Var;
static int cmp(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return (x > y) - (x < y); }
static int fd; static uint64_t cycles(void) { uint64_t v = 0; return read(fd, &v, 8) == 8 ? v : 0; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e9 + t.tv_nsec; }
int main(int argc, char **argv) {
    int cpu = atoi(argv[1]); cpu_set_t s; CPU_ZERO(&s); CPU_SET(cpu, &s); sched_setaffinity(0, sizeof s, &s); _mm_setcsr(_mm_getcsr() | 0x8040);
    struct perf_event_attr a = { .size = sizeof a, .type = 0, .config = (cpu < 4 ? 4ull : 10ull) << 32, .exclude_kernel = 1 }; fd = syscall(SYS_perf_event_open, &a, 0, -1, -1, 0);
    static float x[2 * N * B], y[2 * N * B], ref[2 * N * B]; uint32_t r = 1; for (int i = 0; i < 2 * N * B; i++) { r = r * 1664525u + 1013904223u; x[i] = (int32_t)r / 4294967296.f; }
    int nv = 0; Var v[MAXV];
    for (int i = 2; i < argc; i++) { char *m = strrchr(argv[i], ':'); *m++ = 0; char *n = strrchr(argv[i], ':'); *n++ = 0; void *l = dlopen(argv[i], RTLD_NOW | RTLD_LOCAL); if (!l) { puts(dlerror()); return 1; }
        v[nv++] = (Var){ n, *m, dlsym(l, "cut_run"), dlsym(l, *m == 's' ? "shipped_one" : "cut_one"), dlsym(l, *m == 's' ? "shipped_two" : "cut_two"), dlsym(l, "cut_start"), dlsym(l, "cut_tick") }; }
    const char *cases[] = { "low cut 2-pole", "low + high cut", "low + high cut 2-pole" }; printf("cpu,case,variant,ns_median,ns_p10,ns_p90,cycles_median,parity\n");
    for (int k = 0; k < 3; k++) { static double ns[MAXV][ROUNDS], cy[MAXV][ROUNDS]; int bad[MAXV] = { 0 };
        for (int q = 0; q < ROUNDS; q++) { int o[MAXV]; for (int i = 0; i < nv; i++) o[i] = i; for (int i = nv - 1; q && i > 0; i--) { r = r * 1664525u + 1013904223u; int j = (r >> 8) % (i + 1), t = o[i]; o[i] = o[j]; o[j] = t; }
            for (int w = 0; w < nv; w++) { int i = o[w]; Var *f = v + i; Cut lc = { .high = 0, .f = 1, .to = 1 }, hc = { .high = 1, .f = 1, .to = 1 }; f->start(&lc, 150, k == 0); f->start(&hc, 6000, k == 2); memcpy(y, x, sizeof y);
                uint64_t c0 = cycles(); double t = now();
                for (int b = 0; b < B; b++) { float *p = y + 2 * N * b;
                    if (f->mode == 'p') { f->tick(&lc); if (k) f->tick(&hc); for (int n = 0; n < N; n++) { Pair u = f->run(&lc, p[2 * n], p[2 * n + 1]); if (k) u = f->run(&hc, u.l, u.r); p[2 * n] = u.l; p[2 * n + 1] = u.r; } }
                    else if (k) f->two(&lc, &hc, p, 2 * N); else f->one(&lc, p, 2 * N); }
                ns[i][q] = (now() - t) / (N * B); cy[i][q] = (double)(cycles() - c0) / (N * B);
                if (!q && !i) memcpy(ref, y, sizeof y); bad[i] += memcmp(ref, y, sizeof y) != 0; } }
        for (int i = 0; i < nv; i++) { qsort(ns[i], ROUNDS, 8, cmp); qsort(cy[i], ROUNDS, 8, cmp); printf("%d,%s,%s,%.3f,%.3f,%.3f,%.2f,%s\n", cpu, cases[k], v[i].name, ns[i][ROUNDS / 2], ns[i][ROUNDS / 10], ns[i][ROUNDS * 9 / 10], cy[i][ROUNDS / 2], bad[i] ? "DIFFERENT" : "same bits"); } }
}
