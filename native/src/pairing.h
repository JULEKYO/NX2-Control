#ifndef NX2_PAIRING_H
#define NX2_PAIRING_H
#include "canvas.h"
#define NX2_DER_MAX 2048
#define NX2_PAIR_HEADER 44
// A per-install test-app identity provisioned over physical USB only.
typedef struct {char token[NX2_TOKEN_LEN+1]; unsigned char cert[NX2_DER_MAX],key[NX2_DER_MAX];size_t certlen,keylen;} Pairing;
// 1 loaded, 0 absent, -1 malformed or I/O error. Never writes anything.
int pairing_load(Pairing *pair,const char *path);
void pairing_clear(Pairing *pair);
#endif
