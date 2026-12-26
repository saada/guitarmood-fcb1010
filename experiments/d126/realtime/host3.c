/* host3 LIB_BLOOD LIB_RUST FRAMES SECONDS SLOW.csv [irq]: one SCHED_FIFO 83 thread, a random language per block, evidence per call.
 * irq: also read /proc/interrupts around every call (a separate diagnostic run, its times don't count). */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/perf_event.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <x86intrin.h>
typedef struct { float g[8], z[32]; } State;
typedef uint32_t (*Fn)(State *, const float *, size_t, float *, size_t, float *, size_t);
typedef struct { uint32_t ns, cyc, ins, ref; uint8_t k, cpu0, cpu1, late, sw, flt; uint16_t pad; } Rec;
static Fn both[2]; static int frames, irq; static double seconds, tsc_ghz; static const char *out;
static uint64_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static int cmp(const void *a, const void *b) { uint32_t x = *(uint32_t *)a, y = *(uint32_t *)b; return (x > y) - (x < y); }
static int fd[2] = { -1, -1 };
static void counters(void) {
    int type[2] = { 4, 10 }; uint64_t ev[3] = { PERF_COUNT_HW_CPU_CYCLES, PERF_COUNT_HW_INSTRUCTIONS, PERF_COUNT_HW_REF_CPU_CYCLES };
    for (int p = 0; p < 2; p++) for (int e = 0; e < 3; e++) {
        struct perf_event_attr a = { .size = sizeof a, .type = PERF_TYPE_HARDWARE, .config = (uint64_t)type[p] << 32 | ev[e], .exclude_kernel = 1, .exclude_hv = 1, .read_format = PERF_FORMAT_GROUP };
        int f = syscall(SYS_perf_event_open, &a, 0, -1, e ? fd[p] : -1, 0); if (f < 0) perror("perf_event_open"); if (!e) fd[p] = f;
    }
}
static void count(uint64_t c[3]) { c[0] = c[1] = c[2] = 0; for (int p = 0; p < 2; p++) { uint64_t v[4] = { 0 }; if (fd[p] >= 0 && read(fd[p], v, sizeof v) > 0) for (int i = 0; i < 3; i++) c[i] += v[1 + i]; } }
/* /proc/interrupts: name and per-CPU counts */
enum { ROWS = 400, CPUS = 12 }; typedef struct { int n; char name[ROWS][40]; uint32_t v[ROWS][CPUS]; } Irq;
static void irqs(Irq *q) {
    static char buf[1 << 17]; static int f = -1; if (f < 0) f = open("/proc/interrupts", O_RDONLY); int n = 0, r; lseek(f, 0, SEEK_SET);
    while ((r = read(f, buf + n, sizeof buf - 1 - n)) > 0) n += r; buf[n] = 0; q->n = 0; char *s = strchr(buf, '\n');
    while (s && s[1] && q->n < ROWS) { s++; char *e = strchr(s, '\n'); if (e) *e = 0; char *c = strchr(s, ':'); if (c) { *c++ = 0; while (*s == ' ') s++;
        for (int i = 0; i < CPUS; i++) q->v[q->n][i] = strtoul(c, &c, 10); char *last = strrchr(c, ' '); snprintf(q->name[q->n], 40, "%s:%s", s, last ? last + 1 : ""); q->n++; } s = e; }
}
static void *audio(void *unused) {
    _mm_setcsr(_mm_getcsr() | 0x8040); struct sched_param sp = { .sched_priority = 83 };
    if (pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp)) { puts("no realtime priority"); exit(1); }
    counters(); static State st[2]; static float in[1024], l[1024], r[1024]; uint32_t rng = 1; uint64_t period = frames * 1000000000ull / 48000;
    for (int s = 0; s < 8; s++) { float hz = s % 2 ? 12000.f - 500.f * s : 40.f + 20.f * s, g = tanf(3.14159265f * hz / 48000.f); st[0].g[s] = st[1].g[s] = g / (1.f + g); }
    int blocks = (int)(seconds * 48000 / frames); Rec *rec = malloc(blocks * sizeof *rec); memset(rec, 1, blocks * sizeof *rec);
    static Irq q0, q1; static uint64_t hit[2][ROWS]; uint64_t calls[2] = { 0 }; FILE *fo = fopen(out, "w");
    for (int k = 0; k < 2; k++) both[k](&st[k], in, frames, l, frames, r, frames); /* the first call may allocate */
    struct rusage u0, u1; uint64_t c0[3], c1[3], next = now();
    for (int b = 0; b < blocks; b++) {
        for (int i = 0; i < frames; i++) { rng = rng * 1664525u + 1013904223u; in[i] = (int32_t)rng / 4294967296.f; }
        int k = __builtin_popcount(rng) & 1; if (irq) irqs(&q0); getrusage(RUSAGE_THREAD, &u0); int cpu0 = sched_getcpu(); count(c0);
        uint64_t t = now(); both[k](&st[k], in, frames, l, frames, r, frames); uint64_t ns = now() - t;
        count(c1); int cpu1 = sched_getcpu(); getrusage(RUSAGE_THREAD, &u1); if (irq) irqs(&q1);
        next += period; int late = now() > next;
        rec[b] = (Rec){ ns, c1[0] - c0[0], c1[1] - c0[1], c1[2] - c0[2], k, cpu0, cpu1, late, u1.ru_nivcsw - u0.ru_nivcsw, u1.ru_minflt - u0.ru_minflt, 0 };
        if (irq) { int slow = ns > period / 10; calls[slow]++; for (int i = 0; i < q1.n; i++) hit[slow][i] += q1.v[i][cpu0] != q0.v[i][cpu0]; }
        struct timespec ts = { next / 1000000000ull, next % 1000000000ull };
        if (late) next = now(); else clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
    }
    if (irq) { printf("interrupt lines that rose on this CPU around the call: slow %lu calls, others %lu\n", calls[1], calls[0]);
        for (int i = 0; i < q1.n; i++) if (hit[1][i] || hit[0][i]) printf("  %-40s slow %5.1f %%  others %6.2f %%\n", q1.name[i], calls[1] ? 100. * hit[1][i] / calls[1] : 0, 100. * hit[0][i] / calls[0]); }
    /* medians per language and core type: ns, cycles, out-of-user ns */
    uint32_t *v = malloc(blocks * 4u); double med[2][2][3] = { 0 };
    for (int k = 0; k < 2; k++) for (int a = 0; a < 2; a++) for (int m = 0; m < 3; m++) { int n = 0;
        for (int b = 0; b < blocks; b++) { Rec *x = rec + b; if (x->k != k || (x->cpu0 > 3) != a) continue; double off = x->ns - x->ref / tsc_ghz; v[n++] = m == 0 ? x->ns : m == 1 ? x->cyc : off > 0 ? off : 0; }
        if (n) { qsort(v, n, 4, cmp); med[k][a][m] = v[n / 2]; } if (!m) printf("%s on %s cores: %d calls, median %.2f us\n", k ? "rust" : "blood", a ? "E" : "P", n, med[k][a][0] / 1e3); }
    fprintf(fo, "language,frames,block,us,late,cpu_before,cpu_after,switches,faults,user_us,mcycles,minstructions,ghz,cause\n");
    for (int k = 0; k < 2; k++) { int n = 0, slow = 0, late = 0, cause[4] = { 0 }; const char *names[4] = { "switched", "kernel", "stalled", "slow clock" };
        for (int b = 0; b < blocks; b++) { Rec *x = rec + b; if (x->k != k) continue; v[n++] = x->ns; late += x->late; if (x->ns <= period / 10 && !x->late) continue;
            double *m = med[k][x->cpu0 > 3], user = x->ref / tsc_ghz, off = x->ns - user - m[2], extra = x->ns - m[0]; int c = x->sw || x->cpu0 != x->cpu1 ? 0 : off >= extra / 2 ? 1 : x->cyc >= 1.5 * m[1] ? 2 : 3;
            if (x->ns > period / 10) { slow++; cause[c]++; }
            fprintf(fo, "%s,%d,%d,%.2f,%d,%d,%d,%d,%d,%.2f,%.4f,%.4f,%.2f,%s\n", k ? "rust" : "blood", frames, b, x->ns / 1e3, x->late, x->cpu0, x->cpu1, x->sw, x->flt, user / 1e3, x->cyc / 1e6, x->ins / 1e6, x->ref ? x->cyc / (double)x->ref * tsc_ghz : 0, names[c]); }
        qsort(v, n, 4, cmp);
        printf("RESULT %s frames=%d calls=%d median=%.2f p99=%.2f p99.9=%.2f p99.99=%.2f worst=%.2f slow=%d late=%d", k ? "rust" : "blood", frames, n, v[n / 2] / 1e3, v[(int)(n * .99)] / 1e3, v[(int)(n * .999)] / 1e3, v[(int)(n * .9999)] / 1e3, v[n - 1] / 1e3, slow, late);
        for (int c = 0; c < 4; c++) printf(" %s=%d", names[c], cause[c]); puts(""); }
    fclose(fo); return NULL;
}
int main(int argc, char **argv) {
    for (int k = 0; k < 2; k++) { void *lib = dlopen(argv[1 + k], RTLD_NOW); if (!lib) { puts(dlerror()); return 1; } both[k] = (Fn)dlsym(lib, "rt_process"); }
    frames = atoi(argv[3]); seconds = atof(argv[4]); out = argv[5]; irq = argc > 6; setvbuf(stdout, NULL, _IOLBF, 0);
    uint64_t t = now(), c = __rdtsc(); while (now() - t < 200000000) {} tsc_ghz = (double)(__rdtsc() - c) / (now() - t); printf("tsc %.4f GHz\n", tsc_ghz);
    pthread_t p; pthread_create(&p, NULL, audio, NULL); pthread_join(p, NULL); return 0;
}
