/* An LV2 plugin whose sound shows what its host did: the default state (a seed, and two ports), the worker's answers and
   when they came, every end_run, and re-activation (which clears its delay line). Made up for the tests. */
#include <lv2/core/lv2.h>
#include <lv2/state/state.h>
#include <lv2/urid/urid.h>
#include <lv2/worker/worker.h>
#include <stdlib.h>
#include <string.h>
#define LINE 700
typedef struct { const float *in, *gain, *keep; float *out; LV2_URID seed_key, int_type; LV2_Worker_Schedule *work;
    int seed, runs, ends, refused; float answered, line[LINE]; int at; } W;
static LV2_Handle make(const LV2_Descriptor *d, double rate, const char *path, const LV2_Feature *const *f) {
    W *w = calloc(1, sizeof *w);
    for (; *f; f++) {
        if (!strcmp((*f)->URI, LV2_URID__map)) {
            LV2_URID_Map *m = (*f)->data;
            w->seed_key = m->map(m->handle, "urn:rigd:test:seed");
            w->int_type = m->map(m->handle, "http://lv2plug.in/ns/ext/atom#Int");
        } else if (!strcmp((*f)->URI, LV2_WORKER__schedule)) w->work = (*f)->data;
    }
    if (w->seed_key && w->work) return w;
    free(w);
    return 0;
}
static void connect(LV2_Handle h, uint32_t p, void *to) {
    W *w = h;
    if (p == 0) w->in = to; else if (p == 1) w->out = to; else if (p == 2) w->gain = to; else w->keep = to;
}
static void activate(LV2_Handle h) { W *w = h; memset(w->line, 0, sizeof w->line); w->at = 0; }
static void run(LV2_Handle h, uint32_t n) {
    W *w = h;
    for (uint32_t i = 0; i < n; i++) {
        float old = w->line[w->at];
        w->line[w->at] = w->in[i] + *w->keep * old;
        w->at = (w->at + 1) % LINE;
        w->out[i] = *w->gain * (w->in[i] + old) + w->seed * 0.01f + w->answered + w->ends * 1e-4f + w->refused;
    }
    static const char big[9000];
    int m[2] = { ++w->runs, 5 };
    if (w->runs % 3 == 0) for (int k = 0; k < 2; k++, m[0] += 100) w->work->schedule_work(w->work->handle, sizeof m, m);
    if (w->runs == 7) w->refused = w->work->schedule_work(w->work->handle, sizeof big, big); /* too long */
    if (w->runs == 8) w->refused = 0;
    if (w->runs == 10) for (int k = 0; k < 6; k++) w->refused += w->work->schedule_work(w->work->handle, 8000, big); /* full */
}
static LV2_Worker_Status work(LV2_Handle h, LV2_Worker_Respond_Function f, LV2_Worker_Respond_Handle to, uint32_t n, const void *d) {
    int x = n == 8 ? ((const int *)d)[0] * 2 : -1;
    f(to, sizeof x, &x);
    return f(to, 0, 0);
}
static LV2_Worker_Status answer(LV2_Handle h, uint32_t n, const void *d) {
    W *w = h;
    w->answered = w->answered * 0.5f + (n ? *(const int *)d * 0.001f : 0.25f);
    return 0;
}
static LV2_Worker_Status end(LV2_Handle h) { ((W *)h)->ends++; return 0; }
static LV2_State_Status save(LV2_Handle h, LV2_State_Store_Function s, LV2_State_Handle to, uint32_t fl, const LV2_Feature *const *f) { return 0; }
static LV2_State_Status restore(LV2_Handle h, LV2_State_Retrieve_Function get, LV2_State_Handle from, uint32_t fl, const LV2_Feature *const *f) {
    W *w = h; size_t n; uint32_t type, flags;
    const int *v = get(from, w->seed_key, &n, &type, &flags);
    if (v && n == 4 && type == w->int_type) w->seed = *v;
    return 0;
}
static const void *extension(const char *uri) {
    static const LV2_Worker_Interface wi = { work, answer, end };
    static const LV2_State_Interface si = { save, restore };
    return !strcmp(uri, LV2_WORKER__interface) ? (const void *)&wi : !strcmp(uri, LV2_STATE__interface) ? (const void *)&si : 0;
}
static const LV2_Descriptor D = { "urn:rigd:test:work", make, connect, activate, run, 0, free, extension };
const LV2_Descriptor *lv2_descriptor(uint32_t i) { return i ? 0 : &D; }
