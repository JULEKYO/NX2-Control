#ifndef NX2_SERVER_H
#define NX2_SERVER_H
#include "canvas.h"
#include "pairing.h"
#include <stdbool.h>
#include <stdint.h>
#include <mbedtls/ssl.h>
#include <mbedtls/x509_crt.h>
#include <mbedtls/pk.h>
#define NX2_PORT 8443
#define NX2_PIN_LEN 64
// Only the app's own board is exposed. There are no system actions.
typedef struct {int listener,peer; bool active,handshake,ssl_ready,trusted; uint64_t accepted; uint32_t addr,mask; Canvas canvas; char pin[NX2_PIN_LEN+1], token[NX2_TOKEN_LEN+1], reason[64], line[NX2_LINE_MAX+1], out[NX2_REPLY_MAX]; size_t len,outpos,outlen; mbedtls_ssl_context ssl; mbedtls_ssl_config cfg; mbedtls_x509_crt cert; mbedtls_pk_context pk; int(*rng)(void*,unsigned char*,size_t);void*rng_arg;} Server;
void server_init(Server*s);
bool server_start(Server*s,uint32_t addr,uint32_t mask,int(*rng)(void*,unsigned char*,size_t),void*arg,uint64_t now,const Pairing *pair);
void server_poll(Server*s,uint64_t now);
void server_stop(Server*s,const char *reason);
#endif
