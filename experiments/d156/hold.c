#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <time.h>
#include <unistd.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
static atomic_flag spin=ATOMIC_FLAG_INIT;static pthread_mutex_t mx=PTHREAD_MUTEX_INITIALIZER;static int kind,cookie;static atomic_int stop;
static void take(int rt){if(kind)pthread_mutex_lock(&mx);else while(atomic_flag_test_and_set(&spin)){if(!rt)sched_yield();}}
static void give(void){if(kind)pthread_mutex_unlock(&mx);else atomic_flag_clear(&spin);}
static void *holder(void*a){while(!stop){take(0);double t=now()+.05;while(now()<t);give();if(rand()%4){struct timespec z={0,100000};nanosleep(&z,0);}else{t=now()+.05;while(now()<t);}}return 0;}
int main(int n,char**v){kind=atoi(v[1]);cookie=atoi(v[2]);pthread_t h[3];for(int i=0;i<3;i++)pthread_create(h+i,0,holder,0);
 cpu_set_t s;CPU_ZERO(&s);for(int i=3;i<n;i++)CPU_SET(atoi(v[i]),&s);if(n>3)sched_setaffinity(0,sizeof s,&s);struct sched_param p={83};pthread_setschedparam(pthread_self(),SCHED_FIFO,&p);
 int r=cookie?prctl(62,1,0,0,0):0;double worst=0,end=now()+7e3;int c=0,o1=0,o10=0;
 while(now()<end){struct timespec z={0,8000000};nanosleep(&z,0);double t=now();for(int k=0;k<10;k++){double a=now();take(1);give();double w=now()-a;if(w>worst)worst=w;if(w>1)o1++;if(w>10)o10++;double e=now()+.1;while(now()<e);}c++;}
 stop=1;printf("%s x%s %d allowed (%d): %d cycles, longest wait %.2f ms, over 1 ms %d, over 10 ms %d\n",kind?"mutex":"spin",cookie?" exclusive":"",n-3,r,c,worst,o1,o10);}
