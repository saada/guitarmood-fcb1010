// PipeWire's own null sink, which never tells anyone about a late cycle, plus what a sound card's driver does: when the next
// cycle starts and the last one's sound hasn't come, it reports an xrun. Loaded by private.sh's server only.
// clang -O2 -shared -fPIC -I/usr/include/spa-0.2 -o libspa-late.so late.c
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <spa/node/node.h>
#include <spa/support/plugin.h>
#include <string.h>
#include <time.h>

static const struct spa_handle_factory *null_sink;
static struct spa_node_methods methods;
static const struct spa_node_methods *inner;
static struct spa_node node;
static struct spa_callbacks outer;
static bool waiting;

static int ready(void *d, int status) {
    (void)d;
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    if (waiting) spa_callbacks_call(&outer, struct spa_node_callbacks, xrun, 0, t.tv_sec * 1000000ull + t.tv_nsec / 1000, 0, NULL);
    waiting = true;
    int r = 0;
    spa_callbacks_call_res(&outer, struct spa_node_callbacks, r, ready, 0, status);
    return r;
}
static const struct spa_node_callbacks mine = {SPA_VERSION_NODE_CALLBACKS, .ready = ready};
static int set_callbacks(void *o, const struct spa_node_callbacks *c, void *d) {
    outer = SPA_CALLBACKS_INIT(c, d);
    return inner->set_callbacks(o, c ? &mine : NULL, NULL);
}
static int process(void *o) {
    waiting = false;
    return inner->process(o);
}

static int (*get_inner)(struct spa_handle *, const char *, void **);
static int get(struct spa_handle *h, const char *type, void **out) {
    int r = get_inner(h, type, out);
    if (r < 0 || strcmp(type, SPA_TYPE_INTERFACE_Node)) return r;
    node = *(struct spa_node *)*out;
    inner = node.iface.cb.funcs;
    methods = *inner;
    methods.set_callbacks = set_callbacks;
    methods.process = process;
    node.iface.cb.funcs = &methods;
    *out = &node;
    return r;
}
static size_t size(const struct spa_handle_factory *f, const struct spa_dict *p) {
    (void)f;
    return null_sink->get_size(null_sink, p);
}
static int init(const struct spa_handle_factory *f, struct spa_handle *h, const struct spa_dict *i, const struct spa_support *s, uint32_t n) {
    (void)f;
    int r = null_sink->init(null_sink, h, i, s, n);
    get_inner = h->get_interface;
    h->get_interface = get;
    return r;
}
static int interfaces(const struct spa_handle_factory *f, const struct spa_interface_info **i, uint32_t *n) {
    (void)f;
    return null_sink->enum_interface_info(null_sink, i, n);
}
static const struct spa_handle_factory factory = {SPA_VERSION_HANDLE_FACTORY, "late.sink", NULL, size, init, interfaces};

SPA_EXPORT int spa_handle_factory_enum(const struct spa_handle_factory **f, uint32_t *i) {
    if (*i) return 0;
    void *lib = dlopen("/usr/lib/spa-0.2/support/libspa-support.so", RTLD_NOW);
    spa_handle_factory_enum_func_t all = lib ? (spa_handle_factory_enum_func_t)dlsym(lib, "spa_handle_factory_enum") : NULL;
    for (uint32_t k = 0; all && all(&null_sink, &k) == 1;)
        if (!strcmp(null_sink->name, "support.null-audio-sink")) {
            *f = &factory;
            return *i = 1;
        }
    return -ENOENT;
}
