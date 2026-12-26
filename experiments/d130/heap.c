/* Counts this thread's heap and memory-map calls. Preload it: gcc -O2 -shared -fPIC -o heap.so heap.c */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stddef.h>
#include <sys/syscall.h>
#include <unistd.h>
extern void *__libc_malloc(size_t), *__libc_calloc(size_t, size_t), *__libc_realloc(void *, size_t), *__libc_memalign(size_t, size_t);
extern void __libc_free(void *);
static __thread unsigned long calls __attribute__((tls_model("initial-exec")));
unsigned long heap_calls(void) { return calls; }
void *malloc(size_t n) { calls++; return __libc_malloc(n); }
void *calloc(size_t a, size_t b) { calls++; return __libc_calloc(a, b); }
void *realloc(void *p, size_t n) { calls++; return __libc_realloc(p, n); }
void free(void *p) { if (p) calls++; __libc_free(p); }
void *memalign(size_t a, size_t n) { calls++; return __libc_memalign(a, n); }
void *aligned_alloc(size_t a, size_t n) { calls++; return __libc_memalign(a, n); }
int posix_memalign(void **p, size_t a, size_t n) { calls++; *p = __libc_memalign(a, n); return *p ? 0 : ENOMEM; }
void *mmap(void *a, size_t n, int p, int f, int d, off_t o) { calls++; return (void *)syscall(SYS_mmap, a, n, p, f, d, o); }
int munmap(void *a, size_t n) { calls++; return syscall(SYS_munmap, a, n); }
int madvise(void *a, size_t n, int k) { calls++; return syscall(SYS_madvise, a, n, k); }
int mprotect(void *a, size_t n, int p) { calls++; return syscall(SYS_mprotect, a, n, p); }
