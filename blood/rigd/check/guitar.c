/* A guitarist for `rigd run` on a server of its own (live.sh): plays a file of raw floats into port `out`, records what comes to
 * `in_l` and `in_r`, and plays MIDI, all counted in cycles, so two rigds hear exactly the same.
 * guitar GUITAR.f32 OUT.f32 CYCLES SEQ_CLIENT [CYCLE:HEXBYTES...]; it starts at a line on stdin. */
#include <alsa/asoundlib.h>
#include <jack/jack.h>
#include <semaphore.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static jack_port_t *out, *in[2];
static float *play, *rec;
static long have, cycles, cycle = -1;
static jack_nframes_t block;
static volatile int go;
static sem_t tick;

static int process(jack_nframes_t n, void *x) {
    float *o = jack_port_get_buffer(out, n);
    memset(o, 0, n * sizeof *o);
    if (!go || cycle >= cycles) return 0;
    cycle++;
    if (cycle < cycles) {
        for (jack_nframes_t i = 0; i < n; i++) {
            long at = cycle * (long)n + i;
            o[i] = have ? play[at % have] : 0;
            for (int c = 0; c < 2; c++) rec[2 * at + c] = ((float *)jack_port_get_buffer(in[c], n))[i];
        }
    }
    sem_post(&tick);
    return 0;
}

int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    fseek(f, 0, SEEK_END), have = ftell(f) / 4, rewind(f);
    play = malloc(have * 4 + 4), have = fread(play, 4, have, f), fclose(f);
    cycles = atol(argv[3]);
    jack_client_t *c = jack_client_open("guitar", JackNoStartServer, NULL);
    if (!c) return 1;
    block = jack_get_buffer_size(c);
    rec = calloc(cycles * block, 8);
    sem_init(&tick, 0, 0);
    out = jack_port_register(c, "out", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    in[0] = jack_port_register(c, "in_l", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    in[1] = jack_port_register(c, "in_r", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    jack_set_process_callback(c, process, NULL);
    if (jack_activate(c)) return 1;
    jack_connect(c, "guitar:out", "Nowhere:playback_FL");
    printf("ready, %u frames\n", block), fflush(stdout);
    if (getchar() == EOF) return 1;
    snd_seq_t *seq = NULL;
    snd_midi_event_t *enc = NULL;
    snd_seq_addr_t to;
    if (argc > 5) {
        if (snd_seq_open(&seq, "default", SND_SEQ_OPEN_OUTPUT, 0) < 0) return 2;
        snd_seq_set_client_name(seq, "rigd-test-hands");
        int port = snd_seq_create_simple_port(seq, "out", 0, SND_SEQ_PORT_TYPE_APPLICATION);
        if (snd_seq_parse_address(seq, &to, argv[4]) < 0 || snd_seq_connect_to(seq, port, to.client, to.port) < 0) return 3;
        snd_midi_event_new(256, &enc);
    }
    int next = 5;
    go = 1;
    for (long k = 0; k <= cycles; k++) {
        sem_wait(&tick);
        for (; next < argc && atol(argv[next]) == k; next++) {
            snd_seq_event_t ev;
            snd_seq_ev_clear(&ev);
            unsigned char b[64];
            int n = 0, v, used;
            for (char *p = strchr(argv[next], ':') + 1; sscanf(p, "%2x%n", &v, &used) == 1; p += used) b[n++] = v;
            snd_midi_event_reset_encode(enc);
            snd_midi_event_encode(enc, b, n, &ev);
            snd_seq_ev_set_source(&ev, 0), snd_seq_ev_set_subs(&ev), snd_seq_ev_set_direct(&ev);
            if (snd_seq_event_output_direct(seq, &ev) < 0) fprintf(stderr, "MIDI at %ld not sent\n", k);
        }
    }
    f = fopen(argv[2], "wb");
    fwrite(rec, 8, cycles * block, f), fclose(f);
    jack_deactivate(c), jack_client_close(c);
    return 0;
}
