#include "pairing.h"
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <mbedtls/platform_util.h>
void pairing_clear(Pairing *pair){mbedtls_platform_zeroize(pair,sizeof(*pair));}
int pairing_load(Pairing*p,const char*path){
 pairing_clear(p);FILE*f=fopen(path,"rb");if(!f)return errno==ENOENT?0:-1;
 unsigned char h[NX2_PAIR_HEADER];int rc=-1;
 if(fread(h,1,sizeof(h),f)!=sizeof(h)||memcmp(h,"NX2PAIR1",8))goto end;
 for(size_t i=0;i<NX2_TOKEN_LEN;i++)if(!((h[8+i]>='0'&&h[8+i]<='9')||(h[8+i]>='a'&&h[8+i]<='f')))goto end;
 size_t n=(size_t)h[40]*256+h[41],m=(size_t)h[42]*256+h[43];if(!n||!m||n>NX2_DER_MAX||m>NX2_DER_MAX)goto end;
 if(fread(p->cert,1,n,f)!=n||fread(p->key,1,m,f)!=m||fgetc(f)!=EOF||ferror(f))goto end;
 memcpy(p->token,h+8,NX2_TOKEN_LEN);p->certlen=n;p->keylen=m;rc=1;
 end:fclose(f);mbedtls_platform_zeroize(h,sizeof(h));if(rc!=1)pairing_clear(p);return rc;
}
