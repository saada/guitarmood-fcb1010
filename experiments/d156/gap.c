#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <time.h>
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e3+t.tv_nsec/1e6;}
static double end;
static void *go(void *a){long c=(long)a;cpu_set_t s;CPU_ZERO(&s);CPU_SET(c,&s);sched_setaffinity(0,sizeof s,&s);
 struct sched_param p={83};int rt=pthread_setschedparam(pthread_self(),SCHED_FIFO,&p);prctl(62,1,0,0,0);
 double worst=0,late=0;int n1=0,n2=0,n3=0,cyc=0;double next=now();
 struct rusage r0,r1;getrusage(RUSAGE_THREAD,&r0);
 while(now()<end){next+=10.67;struct timespec t={(time_t)(next/1e3),(long)((next-(time_t)(next/1e3)*1e3)*1e6)};clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&t,0);
  double b=now(),l=b;if(b-next>late)late=b-next;double stop=b+3;cyc++;
  while(l<stop){double x=now(),g=x-l;l=x;if(g>.05)n1++;if(g>.3)n2++;if(g>1)n3++;if(g>worst)worst=g;}}
 getrusage(RUSAGE_THREAD,&r1);
 printf("cpu %2ld rt=%d cycles %d: longest gap %.2f ms, over .05/.3/1 ms: %d/%d/%d, latest wake %.2f ms, forced switches %ld\n",c,!rt,cyc,worst,n1,n2,n3,late,r1.ru_nivcsw-r0.ru_nivcsw);return 0;}
int main(int n,char**v){end=now()+atof(v[1])*1e3;pthread_t t[16];for(int i=2;i<n;i++)pthread_create(&t[i],0,go,(void*)atol(v[i]));for(int i=2;i<n;i++)pthread_join(t[i],0);}
