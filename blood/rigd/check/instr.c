/* What a running program does, in instructions of its own (not the kernel's), without root: instr PID SECONDS >OUT. Each of its
 * threads gets a counter, which also notes where the thread is every PERIOD instructions. OUT: a line a thread (T tid name count) and
 * a line a place (P tid count MODULE+OFFSET). Instructions don't depend on the load or the clock, as times do. For processors 4-11 of
 * this laptop, whose counter has its own type (cpu_atom): hold the program to them (CPUS=4-11). */
#include <dirent.h>
#include <linux/perf_event.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#define PERIOD 100003 /* a prime, so that no loop keeps step with it */
#define PAGES 8
static struct t { int tid, fd; char name[32]; struct perf_event_mmap_page *ring; unsigned long tail; } t[512];
static struct { unsigned long at; int tid; } *hit;
static long hits, lost;
static void drain(struct t *x) {
    unsigned long head = __atomic_load_n(&x->ring->data_head, __ATOMIC_ACQUIRE), size = PAGES * 4096;
    char *data = (char *)x->ring + 4096;
    while (x->tail < head) {
        struct perf_event_header h;
        unsigned long at;
        memcpy(&h, data + x->tail % size, sizeof h); /* records are whole multiples of 8, and this one's header never wraps */
        memcpy(&at, data + (x->tail + 8) % size, 8);
        if (h.type == PERF_RECORD_SAMPLE) { if (hits < 8000000) hit[hits].at = at, hit[hits++].tid = x->tid; }
        else if (h.type == PERF_RECORD_LOST) lost++;
        x->tail += h.size;
    }
    __atomic_store_n(&x->ring->data_tail, x->tail, __ATOMIC_RELEASE);
}
int main(int argc, char **argv) {
    char path[300], line[1024];
    int n = 0, type;
    FILE *f = fopen("/sys/devices/cpu_atom/type", "r");
    if (!f || fscanf(f, "%d", &type) != 1) return fprintf(stderr, "no cpu_atom counter\n"), 1;
    fclose(f), hit = malloc(8000000 * sizeof *hit);
    snprintf(path, sizeof path, "/proc/%s/task", argv[1]);
    DIR *d = opendir(path);
    for (struct dirent *e; d && (e = readdir(d)) && n < 512;) {
        if (*e->d_name == '.') continue;
        struct perf_event_attr a = {.type = PERF_TYPE_HARDWARE, .size = sizeof a, .config = (unsigned long)type << 32 | PERF_COUNT_HW_INSTRUCTIONS,
            .sample_period = PERIOD, .sample_type = PERF_SAMPLE_IP, .exclude_kernel = 1, .exclude_hv = 1, .disabled = 1};
        t[n].tid = atoi(e->d_name), t[n].fd = syscall(SYS_perf_event_open, &a, t[n].tid, -1, -1, 0);
        if (t[n].fd < 0) { perror("perf_event_open"); return 1; }
        t[n].ring = mmap(0, (PAGES + 1) * 4096, PROT_READ | PROT_WRITE, MAP_SHARED, t[n].fd, 0);
        if (t[n].ring == MAP_FAILED) { perror("mmap"); return 1; }
        snprintf(path, sizeof path, "/proc/%s/task/%s/comm", argv[1], e->d_name);
        if ((f = fopen(path, "r"))) { if (fgets(t[n].name, 32, f)) t[n].name[strcspn(t[n].name, "\n")] = 0; fclose(f); }
        for (char *c = t[n].name; *c; c++) if (*c == ' ') *c = '_';
        n++;
    }
    for (int i = 0; i < n; i++) ioctl(t[i].fd, PERF_EVENT_IOC_ENABLE, 0);
    struct timespec a, b;
    clock_gettime(CLOCK_MONOTONIC, &a);
    do {
        usleep(20000);
        for (int i = 0; i < n; i++) drain(&t[i]);
        clock_gettime(CLOCK_MONOTONIC, &b);
    } while (b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9 < atof(argv[2]));
    for (int i = 0; i < n; i++) ioctl(t[i].fd, PERF_EVENT_IOC_DISABLE, 0), drain(&t[i]);
    printf("S %.4f %d %ld\n", b.tv_sec - a.tv_sec + (b.tv_nsec - a.tv_nsec) / 1e9, PERIOD, lost);
    for (int i = 0; i < n; i++) { long c = 0; if (read(t[i].fd, &c, 8) == 8) printf("T %d %s %ld\n", t[i].tid, t[i].name, c); }
    static struct { unsigned long from, to, off; char name[160]; } m[4096];
    int k = 0;
    snprintf(path, sizeof path, "/proc/%s/maps", argv[1]);
    for (f = fopen(path, "r"); f && fgets(line, sizeof line, f) && k < 4096;) {
        char p[5] = "", name[512] = "[none]";
        if (sscanf(line, "%lx-%lx %4s %lx %*s %*s %511s", &m[k].from, &m[k].to, p, &m[k].off, name) >= 4 && p[2] == 'x') {
            char *s = strrchr(name, '/');
            snprintf(m[k++].name, 160, "%s", s ? s + 1 : name);
        }
    }
    for (long i = 0; i < hits; i++) {
        int j = 0;
        while (j < k && !(hit[i].at >= m[j].from && hit[i].at < m[j].to)) j++;
        if (j < k) printf("P %d %s+%lx\n", hit[i].tid, m[j].name, hit[i].at - m[j].from + m[j].off);
        else printf("P %d ?+0\n", hit[i].tid);
    }
    return 0;
}
