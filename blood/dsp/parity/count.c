// Counts this thread's heap allocations: for `dsp-parity LIB allocs`, by LD_PRELOAD.
#include <stddef.h>
extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t), *__libc_memalign(size_t, size_t);
static __thread unsigned long n __attribute__((tls_model("initial-exec")));
unsigned long allocations(void) { return n; }
void *malloc(size_t s) { n++; return __libc_malloc(s); }
void *calloc(size_t a, size_t b) { n++; return __libc_calloc(a, b); }
void *realloc(void *p, size_t s) { n++; return __libc_realloc(p, s); }
void *memalign(size_t a, size_t s) { n++; return __libc_memalign(a, s); }
void *aligned_alloc(size_t a, size_t s) { n++; return __libc_memalign(a, s); }
int posix_memalign(void **p, size_t a, size_t s) { n++; *p = __libc_memalign(a, s); return *p ? 0 : 12; }
