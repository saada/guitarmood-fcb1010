#include <jack/jack.h>
#include <stdio.h>
#include <time.h>
#include <unistd.h>
static jack_port_t *in; static jack_client_t *c; static double hit[4096]; static volatile int n; static double last; static unsigned long total;
static int run(jack_nframes_t f, void *a){ float *x=jack_port_get_buffer(in,f); struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t);
 jack_nframes_t cur; jack_time_t us,next; float per; double base=t.tv_sec+t.tv_nsec/1e9; if(!jack_get_cycle_times(c,&cur,&us,&next,&per)) base=us/1e6;
 for(jack_nframes_t i=0;i<f;i++) if((x[i]>.2||x[i]<-.2)&&base+i/48000.-last>.3){ last=base+i/48000.; if(n<4096) hit[n++]=last; } return 0; }
int main(void){ c=jack_client_open("ear",JackNoStartServer,0); if(!c) return 1; in=jack_port_register(c,"in",JACK_DEFAULT_AUDIO_TYPE,JackPortIsInput,0); jack_set_process_callback(c,run,0); jack_activate(c); puts("ready"); fflush(stdout);
 for(int k=0;;){ while(k<n){ printf("%.6f\n",hit[k++]); fflush(stdout);} usleep(5000);} }
