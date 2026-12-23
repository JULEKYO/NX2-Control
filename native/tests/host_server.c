#include "server.h"
#include <arpa/inet.h>
#include <stdio.h>
#include <unistd.h>
#include <time.h>
#include <sys/random.h>
static int entropy(void*p,unsigned char*b,size_t n){(void)p;return getrandom(b,n,0)==(ssize_t)n?0:-1;}
static uint64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;}
int main(int argc,char **argv){Pairing pair;const Pairing *pt=NULL;if(argc==2){if(pairing_load(&pair,argv[1])!=1)return 2;pt=&pair;}Server s;server_init(&s);if(!server_start(&s,inet_addr("127.0.0.1"),inet_addr("255.255.255.0"),entropy,NULL,now(),pt)){fprintf(stderr,"%s\n",s.reason);return 1;}printf("%s\n%s\n",s.pin,s.token);pairing_clear(&pair);fflush(stdout);while(s.active){server_poll(&s,now());usleep(16000);}puts(s.reason);return 0;}
