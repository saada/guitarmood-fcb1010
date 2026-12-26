/* LD_PRELOAD in the Blood rigd: after 1,000 cycles one audio thread stops inside a cycle for good. STALL says how: `spin` runs on,
 * `sleep` waits in the kernel, `starve` has work to do but eight others on its core and the least right to run. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static atomic_int taken;
static _Thread_local int calls;
static void pin(void) {
    cpu_set_t c;
    CPU_ZERO(&c); CPU_SET(2, &c);
    sched_setaffinity(0, sizeof c, &c);
}
static void *others(void *x) {
    struct sched_param p = {0};
    sched_setscheduler(0, SCHED_OTHER, &p), pin();
    for (;;) __asm__ volatile("pause");
}
void *jack_port_get_buffer(void *p, unsigned n) {
    static void *(*real)(void *, unsigned);
    if (!real) real = dlsym(RTLD_NEXT, "jack_port_get_buffer");
    const char *how = getenv("STALL");
    if (how && ++calls > (getenv("STALL_FROM") ? atol(getenv("STALL_FROM")) : 7000) && !atomic_exchange(&taken, 1)) {
        if (!strcmp(how, "sleep")) for (;;) pause();
        if (!strcmp(how, "starve")) {
            struct sched_param q = {0};
            pthread_t t;
            for (int i = 0; i < 8; i++) pthread_create(&t, NULL, others, NULL);
            sched_setscheduler(0, SCHED_IDLE, &q), pin();
        }
        for (;;) __asm__ volatile("pause");
    }
    return real(p, n);
}
