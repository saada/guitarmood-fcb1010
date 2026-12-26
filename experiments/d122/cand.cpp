// D122's open-source candidates behind one interface: cand ENGINE SEMITONES < in.f32 > out.f32, 512-frame blocks at 48 kHz.
// stderr: CPU us per block (median p99 max) and the engine's own reported latency in samples.
#include <chrono>
#include <cmath>
#include <complex>
#include <cstdio>
#include <functional>
#include <memory>
#include <string>
#include <vector>
#include <algorithm>
#include "signalsmith-stretch.h"
#include "SoundTouch.h"
#include <rubberband/RubberBandLiveShifter.h>
#include <rubberband/RubberBandStretcher.h>
using F = std::vector<float>;
constexpr int B = 512, SR = 48000;
using Fn = std::function<void(const float*, float*)>;
struct Fifo { F q; size_t r = 0; void push(const float* x, size_t n) { q.insert(q.end(), x, x + n); } size_t size() const { return q.size() - r; }
  void pop(float* y, size_t n) { std::copy(q.begin() + r, q.begin() + r + n, y); r += n; if (r > 65536) { q.erase(q.begin(), q.begin() + r); r = 0; } } };
int lat = 0;
Fn stretch(double st, int block, int hop) { auto s = std::make_shared<signalsmith::stretch::SignalsmithStretch<float>>();
  s->configure(1, block, hop); s->setTransposeSemitones(st); lat = s->inputLatency() + s->outputLatency();
  return [s](const float* x, float* y) { const float* in[1] = {x}; float* out[1] = {y}; s->process(in, B, out, B); }; }
// variable-output engines: emit what is ready, zeros until the smallest lead that never runs dry (found by a dry run)
template <class P, class G> Fn fifo(P put, G get, int lead) { auto q = std::make_shared<Fifo>(); F z(lead, 0.f); q->push(z.data(), lead); lat = lead;
  return [=](const float* x, float* y) { put(x); float t[8192]; int n; while ((n = get(t)) > 0) q->push(t, n);
    if (q->size() < (size_t)B) { std::fprintf(stderr, "underrun\n"); std::exit(3); } q->pop(y, B); }; }
Fn soundtouch_(double st, int seq, int seek, int ov, int lead) { auto s = std::make_shared<soundtouch::SoundTouch>(); s->setSampleRate(SR); s->setChannels(1); s->setPitchSemiTones(st);
  s->setSetting(SETTING_SEQUENCE_MS, seq); s->setSetting(SETTING_SEEKWINDOW_MS, seek); s->setSetting(SETTING_OVERLAP_MS, ov);
  return fifo([s](const float* x) { s->putSamples(x, B); }, [s](float* t) { return (int)s->receiveSamples(t, 4096); }, lead); }
Fn faust(double st, int w, int xf, bool hann) { auto b = std::make_shared<F>(65536, 0.f); auto n = std::make_shared<long>(0); auto d = std::make_shared<double>(0); double i = 1 - std::pow(2., st / 12); lat = w / 2;
  return [=](const float* x, float* y) { auto rd = [&](double del) { double p = *n - del; long k = std::floor(p); double f = p - k; return (*b)[k & 65535] * (1 - f) + (*b)[(k + 1) & 65535] * f; };
    for (int k = 0; k < B; k++) { (*b)[*n & 65535] = x[k]; *d = std::fmod(i + *d + w, w); 
      if (hann) { double ph = *d / w, p2 = std::fmod(ph + .5, 1.); y[k] = rd(w * ph + 1) * (.5 - .5 * cos(2 * M_PI * ph)) + rd(w * p2 + 1) * (.5 - .5 * cos(2 * M_PI * p2)); }
      else { double g = std::min(*d / xf, 1.); y[k] = rd(*d + 1) * g + rd(*d + w + 1) * (1 - g); } ++*n; } }; }
// Thuillier's ERB-PS (Aalto 2016), the filters of schult/terrarium-poly-octave (MIT), the phase scaled by any ratio
struct Band { std::complex<double> d0, d1, d2, c1, c2, s1, s2, y; double ph = 0; };
Fn erb(double st, double bwx) { auto v = std::make_shared<std::vector<Band>>(); double r = std::pow(2., st / 12); 
  for (int n = 0;; n++) { auto cf = [](double n) { return 480 * std::pow(2., .027 * n) - 420; }; double f = cf(n), a = cf(n + 1) - f, b = f - cf(n - 1), bw = bwx * 2 * a * b / (a + b); if (f > 12000) break;
    std::complex<double> j(0, 1); double w0 = M_PI * bw / SR, c = cos(w0), s = sin(w0), q = sqrt(2.), a0 = 1 + q * s / 2, g = (1 - c) / (2 * a0), w1 = 2 * M_PI * f / SR; auto e1 = exp(j * w1), e2 = exp(j * w1 * 2.);
    Band k; k.d0 = g; k.d1 = e1 * 2. * g; k.d2 = e2 * g; k.c1 = e1 * (-2 * c) / a0; k.c2 = e2 * (1 - q * s / 2) / a0; v->push_back(k); }
  return [=](const float* x, float* y) { for (int i = 0; i < B; i++) { double o = 0; for (auto& k : *v) { auto p = k.y; double u = x[i]; k.y = k.s2 + k.d0 * u; k.s2 = k.s1 + k.d1 * u - k.c1 * k.y; k.s1 = k.d2 * u - k.c2 * k.y;
        double m = std::abs(k.y); if (m < 1e-7) k.ph = r * std::arg(k.y); else k.ph += r * std::arg(k.y * std::conj(p)); o += 2 * m * cos(k.ph); } y[i] = o; } }; }
Fn rbl(double st, int opt) { using R = RubberBand::RubberBandLiveShifter; auto s = std::make_shared<R>(SR, 1, opt); s->setPitchScale(std::pow(2., st / 12)); lat = s->getStartDelay() + s->getBlockSize() - 0; int n = s->getBlockSize();
  auto in = std::make_shared<Fifo>(); auto t = std::make_shared<F>(n); return fifo([=](const float* x) { in->push(x, B); }, [=](float* o) { if (in->size() < (size_t)n) return 0; F a(n); in->pop(a.data(), n); const float* i[1] = {a.data()}; float* q[1] = {o}; s->shift(i, q); return n; }, n > B ? n : (n == B ? 0 : n)); }
Fn rb(double st, int opt, int lead) { using R = RubberBand::RubberBandStretcher; auto s = std::make_shared<R>(SR, 1, R::OptionProcessRealTime | opt, 1., std::pow(2., st / 12)); s->setMaxProcessSize(B); 
  return fifo([s](const float* x) { const float* i[1] = {x}; s->process(i, B, false); }, [s](float* o) { int a = std::min(4096, s->available()); if (a <= 0) return 0; float* q[1] = {o}; return (int)s->retrieve(q, a); }, lead); }
int main(int c, char** v) { std::string e = v[1]; double st = atof(v[2]); int lead = c > 3 ? atoi(v[3]) : 0; Fn f; using R = RubberBand::RubberBandStretcher;
  if (e == "stretch120") f = stretch(st, 5760, 1440); else if (e == "stretch60") f = stretch(st, 2880, 720); else if (e == "stretch30") f = stretch(st, 1440, 360);
  else if (e == "soundtouch") f = soundtouch_(st, 40, 15, 8, lead); else if (e == "soundtouch-short") f = soundtouch_(st, 20, 10, 5, lead);
  else if (e == "faust") f = faust(st, 1024, 512, false); else if (e == "faust-hann") f = faust(st, 2048, 0, true);
  else if (e == "erb") f = erb(st, 1); else if (e == "erb2") f = erb(st, 2);
  else if (e == "rblive") f = rbl(st, 0); else if (e == "rb2") f = rb(st, R::OptionEngineFaster | R::OptionWindowShort, lead); else if (e == "rb3") f = rb(st, R::OptionEngineFiner, lead); else return 2;
  F in; float t[4096]; size_t n; while ((n = fread(t, 4, 4096, stdin))) in.insert(in.end(), t, t + n); size_t N = in.size(); in.resize((N + B - 1) / B * B); F out(in.size()); std::vector<double> us;
  for (size_t i = 0; i < in.size(); i += B) { auto a = std::chrono::steady_clock::now(); f(&in[i], &out[i]); us.push_back(std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - a).count()); }
  fwrite(out.data(), 4, N, stdout); std::sort(us.begin(), us.end()); fprintf(stderr, "%.1f %.1f %.1f %d\n", us[us.size() / 2], us[us.size() * 99 / 100], us.back(), lat); }
