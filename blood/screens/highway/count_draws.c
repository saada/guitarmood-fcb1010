// Counts a frame's draw calls: clang -shared -fPIC -o draws.so count_draws.c -ldl, then LD_PRELOAD=draws.so HIGHWAY ... (bench.py does it).
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned long draws, instances, frames;
static void done(void) { if (frames) fprintf(stderr, "%.1f draw calls and %.0f shapes a frame\n", (double)draws / frames, (double)instances / frames); }
void wgpuRenderPassEncoderDraw(void *p, uint32_t v, uint32_t n, uint32_t a, uint32_t b) {
    static void (*real)(void *, uint32_t, uint32_t, uint32_t, uint32_t);
    if (!real) { real = dlsym(RTLD_NEXT, "wgpuRenderPassEncoderDraw"); atexit(done); }
    draws++; instances += n; real(p, v, n, a, b);
}
void wgpuQueueSubmit(void *q, size_t n, const void *c) {
    static void (*real)(void *, size_t, const void *);
    if (!real) real = dlsym(RTLD_NEXT, "wgpuQueueSubmit");
    frames++; real(q, n, c);
}
