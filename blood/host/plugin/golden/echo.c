// The made-up CLAP plugin both hosts run (golden/compare.sh). It checks its host and writes what it was told into its
// state, in order, so that two hosts that differ in anything the plugin can see save different states.
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct { uint32_t major, minor, revision; } version;
typedef struct host {
    version v; void *data; const char *name, *vendor, *url, *version_text;
    const void *(*ext)(const struct host *, const char *);
    void (*restart)(const struct host *), (*process)(const struct host *), (*callback)(const struct host *);
} host;
typedef struct { version v; const char *id, *name, *vendor, *url, *manual, *support, *version_text, *about; const char *const *features; } descriptor;
typedef struct { uint32_t size, time; uint16_t space, type; uint32_t flags; } header;
typedef struct { header h; uint32_t id; void *cookie; int32_t note; int16_t port, channel, key; double value; } param_event;
typedef struct { header h; uint16_t port; uint8_t data[3]; } midi_event;
typedef struct in_events { void *ctx; uint32_t (*size)(const struct in_events *); const header *(*get)(const struct in_events *, uint32_t); } in_events;
typedef struct out_events { void *ctx; bool (*push)(const struct out_events *, const header *); } out_events;
typedef struct { float **data32; double **data64; uint32_t channels, latency; uint64_t constant; } buffer;
typedef struct { int64_t steady; uint32_t frames; const void *transport; const buffer *in; buffer *out; uint32_t n_in, n_out; const in_events *ie; const out_events *oe; } block;
typedef struct plugin {
    const descriptor *d; void *data; bool (*init)(const struct plugin *); void (*destroy)(const struct plugin *);
    bool (*activate)(const struct plugin *, double, uint32_t, uint32_t); void (*deactivate)(const struct plugin *);
    bool (*start)(const struct plugin *); void (*stop)(const struct plugin *), (*reset)(const struct plugin *);
    int32_t (*process)(const struct plugin *, const block *); const void *(*ext)(const struct plugin *, const char *); void (*on_main)(const struct plugin *);
} plugin;
typedef struct istream { void *ctx; int64_t (*read)(const struct istream *, void *, uint64_t); } istream;
typedef struct ostream { void *ctx; int64_t (*write)(const struct ostream *, const void *, uint64_t); } ostream;
typedef struct { bool (*is_main)(const host *), (*is_audio)(const host *); } thread_check;
typedef struct { void (*log)(const host *, int32_t, const char *); } host_log;
typedef struct { bool (*add)(const host *, uint32_t, uint32_t *); bool (*drop)(const host *, uint32_t); } host_timer;
typedef struct { bool (*add)(const host *, int, uint32_t), (*modify)(const host *, int, uint32_t), (*drop)(const host *, int); } host_fd;
typedef struct { uint32_t id, flags; void *cookie; char name[256], module[1024]; double min, max, def; } param_info;
typedef struct { uint32_t id; char name[256]; uint32_t flags, channels; const char *type; uint32_t pair; } port_info;

static const host *H;
static double value[3] = {1.0, 0.0, 0.5}; // gain, pitchEnabled, pitchSemitones
static float line[2][5];
static int at, fds[2];
static uint32_t timer;
static bool timed;
static char *text;
static size_t len;

static void note(const char *f, ...) {
    char b[400];
    va_list a;
    va_start(a, f);
    int n = vsnprintf(b, sizeof b, f, a);
    va_end(a);
    text = realloc(text, len + n + 1);
    memcpy(text + len, b, n + 1);
    len += n;
}

static void threads(const char *where) {
    const thread_check *t = H->ext(H, "clap.thread-check");
    note("%s main %d audio %d\n", where, t->is_main(H), t->is_audio(H));
}
static void *other(void *x) {
    threads("other thread");
    H->callback(H);
    return x;
}

static bool init(const plugin *p) {
    (void)p;
    note("host %u.%u.%u %s | %s | %s | %s\n", H->v.major, H->v.minor, H->v.revision, H->name, H->vendor, H->url, H->version_text);
    const char *ids[] = {"clap.thread-check", "clap.log", "clap.params", "clap.state", "clap.latency", "clap.audio-ports", "clap.note-ports", "clap.tail", "clap.timer-support", "clap.posix-fd-support", "clap.gui", "clap.latencyy", ""};
    for (int i = 0; i < 13; i++) note("ext %s %d\n", ids[i], H->ext(H, ids[i]) != 0);
    note("ext null %d\n", H->ext(H, 0) != 0);
    const uint32_t (*dialects)(const host *) = *(void **)H->ext(H, "clap.note-ports");
    bool (*rescan)(const host *, uint32_t) = *(void **)H->ext(H, "clap.audio-ports");
    note("dialects %u rescan %d\n", dialects(H), rescan(H, 1));
    ((void (**)(const host *, uint32_t))H->ext(H, "clap.params"))[0](H, 1);
    ((void (**)(const host *, uint32_t, uint32_t))H->ext(H, "clap.params"))[1](H, 7, 1);
    ((void (**)(const host *))H->ext(H, "clap.params"))[2](H);
    ((void (**)(const host *))H->ext(H, "clap.state"))[0](H);
    ((void (**)(const host *))H->ext(H, "clap.latency"))[0](H);
    ((void (**)(const host *))H->ext(H, "clap.tail"))[0](H);
    ((const host_log *)H->ext(H, "clap.log"))->log(H, 0, "too quiet to print");
    ((const host_log *)H->ext(H, "clap.log"))->log(H, 2, "a warning");
    threads("init");
    return true;
}
static void destroy(const plugin *p) {
    (void)p;
    fprintf(stderr, "destroy\n");
}
static bool activate(const plugin *p, double rate, uint32_t lo, uint32_t hi) {
    (void)p;
    note("activate %g %u %u\n", rate, lo, hi);
    pthread_t t;
    pthread_create(&t, 0, other, 0);
    pthread_join(t, 0);
    const host_timer *tm = H->ext(H, "clap.timer-support");
    uint32_t second = 0;
    bool a = tm->add(H, 1, &timer), b = tm->add(H, 60000, &second);
    note("timers %d %u %d %u\n", a, timer, b, second);
    bool c = tm->drop(H, second), d = tm->drop(H, second);
    note("drop %d again %d\n", c, d);
    const host_fd *f = H->ext(H, "clap.posix-fd-support");
    if (pipe(fds)) return false;
    a = f->add(H, fds[0], 2), b = f->modify(H, fds[0], 1), c = f->modify(H, 999, 1), d = f->drop(H, 999);
    note("fds %d %d %d %d\n", a, b, c, d);
    if (write(fds[1], "x", 1) != 1) return false;
    H->restart(H);
    H->process(H);
    return true;
}
static void deactivate(const plugin *p) { (void)p; fprintf(stderr, "deactivate\n"); }
static bool start(const plugin *p) { (void)p; note("start\n"); return true; }
static void stop(const plugin *p) { (void)p; note("stop\n"); }
static void reset(const plugin *p) { (void)p; }
static int32_t process(const plugin *p, const block *b) {
    (void)p;
    uint32_t n = b->ie->size(b->ie), e = 0;
    note("block %ld frames %u transport %d in %u out %u ports %u %u %u events %u past %d push %d\n", (long)b->steady, b->frames, b->transport != 0, b->n_in, b->n_out,
         b->in[0].channels, b->in[1].channels, b->out[0].channels, n, b->ie->get(b->ie, n) != 0, b->oe->push(b->oe, 0));
    for (uint32_t i = 0; i < b->frames; i++) {
        for (; e < n; e++) {
            const header *h = b->ie->get(b->ie, e);
            if (h->time > i) break;
            if (h->type == 5) {
                const param_event *v = (const void *)h;
                note(" %u/%u param %u = %.17g size %u space %u flags %u note %d %d %d %d\n", i, h->time, v->id, v->value, h->size, h->space, h->flags, v->note, v->port, v->channel, v->key);
                if (v->id >= 11) value[v->id - 10] = v->value;
            } else {
                const midi_event *m = (const void *)h;
                note(" %u/%u midi %u: %u %u %u size %u\n", i, h->time, m->port, m->data[0], m->data[1], m->data[2], h->size);
                if (m->data[0] == 0xB0 && m->data[1] == 7) value[0] = m->data[2] / 64.0;
            }
        }
        for (int c = 0; c < 2; c++) {
            float x = line[c][at];
            line[c][at] = b->in[0].data32[c][i] + 0.25f * x + b->in[1].data32[0][i];
            b->out[0].data32[c][i] = x * (float)(value[0] + value[1] * value[2]);
        }
        at = (at + 1) % 5;
    }
    return b->frames == 7 ? 0 : 1; // seven frames: an error
}
static void on_main(const plugin *p) { (void)p; threads("on_main_thread"); }

static uint32_t p_count(const plugin *p) { (void)p; return 4; }
static bool p_info(const plugin *p, uint32_t i, param_info *o) {
    (void)p;
    if (i == 1) return false; // one the plugin won't describe
    const char *names[] = {"gain", "", "pitchEnabled", "pitchSemitones"};
    o->id = i ? 9 + i : 7;
    strcpy(o->name, names[i]);
    o->max = i ? 1 : 2;
    return true;
}
static bool p_value(const plugin *p, uint32_t id, double *o) { (void)p; *o = value[id == 7 ? 0 : id - 10]; return true; }
static const struct { void *f[6]; } params = {{p_count, p_info, p_value, 0, 0, 0}};
static uint32_t a_count(const plugin *p, bool in) { (void)p; return in ? 2 : 1; }
static bool a_get(const plugin *p, uint32_t i, bool in, port_info *o) { (void)p; (void)in; o->channels = i ? 1 : 2; return true; }
static const struct { void *f[2]; } ports = {{a_count, a_get}};
static uint32_t l_get(const plugin *p) { (void)p; return 5; }
static const struct { void *f[1]; } latency = {{l_get}};
static bool s_save(const plugin *p, const ostream *o) {
    (void)p;
    size_t done = 0;
    while (done < len) { // in odd pieces, as a stream allows
        int64_t n = o->write(o, text + done, len - done < 333 ? len - done : 333);
        if (n <= 0) return false;
        done += n;
    }
    return true;
}
static bool s_load(const plugin *p, const istream *s) {
    (void)p;
    char b[64] = "";
    size_t n = 0;
    int64_t got;
    while (n < 60 && (got = s->read(s, b + n, 5)) > 0) n += got, note("read %d\n", (int)got);
    note("state '%s'\n", b);
    return sscanf(b, "gain %lf", &value[0]) == 1;
}
static const struct { void *f[2]; } state = {{s_save, s_load}};
static void t_on(const plugin *p, uint32_t id) { (void)p; if (!timed) note("timer %u\n", id); timed = true; }
static const struct { void *f[1]; } timers = {{t_on}};
static void f_on(const plugin *p, int fd, uint32_t flags) { (void)p; char c; note("fd %d flags %u read %d\n", fd == fds[0], flags, (int)read(fd, &c, 1)); }
static const struct { void *f[1]; } fd_support = {{f_on}};
static const void *ext(const plugin *p, const char *id) {
    (void)p;
    if (!strcmp(id, "clap.params")) return &params;
    if (!strcmp(id, "clap.audio-ports")) return &ports;
    if (!strcmp(id, "clap.latency")) return &latency;
    if (!strcmp(id, "clap.state")) return &state;
    if (!strcmp(id, "clap.timer-support")) return &timers;
    return strcmp(id, "clap.posix-fd-support") ? 0 : &fd_support;
}

static const char *const features[] = {"audio-effect", 0};
static const descriptor D = {{1, 2, 2}, "test.echo", "Echo", "Nobody", "", "", "", "0.1.0", "", features};
static const plugin P = {&D, 0, init, destroy, activate, deactivate, start, stop, reset, process, ext, on_main};
typedef struct factory { uint32_t (*count)(const struct factory *); const descriptor *(*get)(const struct factory *, uint32_t); const plugin *(*create)(const struct factory *, const host *, const char *); } factory;
static uint32_t count(const factory *f) { (void)f; return 1; }
static const descriptor *get(const factory *f, uint32_t i) { (void)f; return i ? 0 : &D; }
static const plugin *create(const factory *f, const host *h, const char *id) { (void)f; H = h; return strcmp(id, D.id) ? 0 : &P; }
static const factory F = {count, get, create};
static bool e_init(const char *path) { note("path %s\n", strrchr(path, '/')); return true; }
static void e_deinit(void) { fprintf(stderr, "deinit\n"); }
static const void *e_factory(const char *id) { return strcmp(id, "clap.plugin-factory") ? 0 : &F; }
typedef struct { version v; bool (*init)(const char *); void (*deinit)(void); const void *(*factory)(const char *); } entry;
__attribute__((visibility("default"))) const entry clap_entry = {{1, 2, 2}, e_init, e_deinit, e_factory};
