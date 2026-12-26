/* For stop.sh: a sound server that never answers a client that goes. gcc -shared -fPIC -o nostop.so nostop.c */
#include <unistd.h>
int jack_deactivate(void *client) { (void)client; for (;;) pause(); }
