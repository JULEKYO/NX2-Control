#include "server.h"
#include <mbedtls/sha256.h>
#include <mbedtls/ecp.h>
#include <mbedtls/platform_util.h>
#include <mbedtls/error.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <unistd.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
static bool nonblocking(int fd){int f=fcntl(fd,F_GETFL,0);return f>=0&&fcntl(fd,F_SETFL,f|O_NONBLOCK)==0;}
static bool private_ip(uint32_t addr){uint32_t a=ntohl(addr);
#ifdef NX2_HOST_TEST
 if(a==0x7f000001u)return true;
#endif
 return (a>>24)==10||(a>>20)==0xac1||(a>>16)==0xc0a8;}
static int bio_send(void*p,const unsigned char*b,size_t n){int fd=*(int*)p;ssize_t k=send(fd,b,n,0);if(k>=0)return (int)k;if(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)return MBEDTLS_ERR_SSL_WANT_WRITE;return MBEDTLS_ERR_SSL_INTERNAL_ERROR;}
static int bio_recv(void*p,unsigned char*b,size_t n){int fd=*(int*)p;ssize_t k=recv(fd,b,n,0);if(k>=0)return (int)k;if(errno==EAGAIN||errno==EWOULDBLOCK||errno==EINTR)return MBEDTLS_ERR_SSL_WANT_READ;return MBEDTLS_ERR_SSL_INTERNAL_ERROR;}
static bool want(int r){return r==MBEDTLS_ERR_SSL_WANT_READ||r==MBEDTLS_ERR_SSL_WANT_WRITE;}
static void hex(char*out,const unsigned char*in,size_t n){static const char d[]="0123456789abcdef";for(size_t i=0;i<n;++i){out[2*i]=d[in[i]>>4];out[2*i+1]=d[in[i]&15];}out[2*n]=0;}
void server_init(Server*s){memset(s,0,sizeof(*s));s->listener=s->peer=-1;}
void server_stop(Server*s,const char*reason){if(s->peer>=0)close(s->peer);if(s->listener>=0)close(s->listener);if(s->ssl_ready){mbedtls_ssl_free(&s->ssl);mbedtls_ssl_config_free(&s->cfg);mbedtls_x509_crt_free(&s->cert);mbedtls_pk_free(&s->pk);}mbedtls_platform_zeroize(s,sizeof(*s));s->listener=s->peer=-1;snprintf(s->reason,sizeof(s->reason),"%s",reason);}
static int tls_config(Server*s,const Pairing *pair){
 mbedtls_ssl_init(&s->ssl);mbedtls_ssl_config_init(&s->cfg);mbedtls_x509_crt_init(&s->cert);mbedtls_pk_init(&s->pk);s->ssl_ready=true;
 mbedtls_x509write_cert w;mbedtls_x509write_crt_init(&w);mbedtls_mpi serial;mbedtls_mpi_init(&serial);
 unsigned char der[2048],id[16],hash[32];int rc;
 #define DO(x) do{rc=(x);if(rc!=0)goto end;}while(0)
 if(pair){
  DO(mbedtls_x509_crt_parse_der(&s->cert,pair->cert,pair->certlen));
  DO(mbedtls_pk_parse_key(&s->pk,pair->key,pair->keylen,NULL,0));
  DO(mbedtls_pk_check_pair(&s->cert.pk,&s->pk));
  if(!mbedtls_pk_can_do(&s->pk,MBEDTLS_PK_ECDSA)){rc=MBEDTLS_ERR_SSL_BAD_INPUT_DATA;goto end;}
 }else{
 DO(mbedtls_pk_setup(&s->pk,mbedtls_pk_info_from_type(MBEDTLS_PK_ECKEY)));
 DO(mbedtls_ecp_gen_key(MBEDTLS_ECP_DP_SECP256R1,mbedtls_pk_ec(s->pk),s->rng,s->rng_arg));
 DO(s->rng(s->rng_arg,id,sizeof(id)));id[0]|=1;
 DO(mbedtls_mpi_read_binary(&serial,id,sizeof(id)));
 mbedtls_x509write_crt_set_version(&w,MBEDTLS_X509_CRT_VERSION_3);
 mbedtls_x509write_crt_set_md_alg(&w,MBEDTLS_MD_SHA256);
 mbedtls_x509write_crt_set_subject_key(&w,&s->pk);mbedtls_x509write_crt_set_issuer_key(&w,&s->pk);
 DO(mbedtls_x509write_crt_set_subject_name(&w,"CN=NX2-Control-Local-Test"));
 DO(mbedtls_x509write_crt_set_issuer_name(&w,"CN=NX2-Control-Local-Test"));
 DO(mbedtls_x509write_crt_set_serial(&w,&serial));
 // The key exists only in RAM for <=5 minutes. Client validates the exact fingerprint.
 DO(mbedtls_x509write_crt_set_validity(&w,"20200101000000","20400101000000"));
 DO(mbedtls_x509write_crt_set_basic_constraints(&w,0,-1));
 DO(mbedtls_x509write_crt_set_key_usage(&w,MBEDTLS_X509_KU_DIGITAL_SIGNATURE));
 rc=mbedtls_x509write_crt_der(&w,der,sizeof(der),s->rng,s->rng_arg);if(rc<0)goto end;
 DO(mbedtls_x509_crt_parse_der(&s->cert,der+sizeof(der)-rc,(size_t)rc));
 }
 DO(mbedtls_sha256_ret(s->cert.raw.p,s->cert.raw.len,hash,0));hex(s->pin,hash,sizeof(hash));
 DO(mbedtls_ssl_config_defaults(&s->cfg,MBEDTLS_SSL_IS_SERVER,MBEDTLS_SSL_TRANSPORT_STREAM,MBEDTLS_SSL_PRESET_DEFAULT));
 mbedtls_ssl_conf_min_version(&s->cfg,MBEDTLS_SSL_MAJOR_VERSION_3,MBEDTLS_SSL_MINOR_VERSION_3);
 mbedtls_ssl_conf_max_version(&s->cfg,MBEDTLS_SSL_MAJOR_VERSION_3,MBEDTLS_SSL_MINOR_VERSION_3);
 static const int suites[]={MBEDTLS_TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,0};mbedtls_ssl_conf_ciphersuites(&s->cfg,suites);
 mbedtls_ssl_conf_rng(&s->cfg,s->rng,s->rng_arg);mbedtls_ssl_conf_authmode(&s->cfg,MBEDTLS_SSL_VERIFY_NONE);
 DO(mbedtls_ssl_conf_own_cert(&s->cfg,&s->cert,&s->pk));DO(mbedtls_ssl_setup(&s->ssl,&s->cfg));
 end:mbedtls_mpi_free(&serial);mbedtls_x509write_crt_free(&w);return rc;
 #undef DO
}
bool server_start(Server*s,uint32_t addr,uint32_t mask,int(*rng)(void*,unsigned char*,size_t),void*arg,uint64_t now,const Pairing *pair){
 if(s->active)return false;
 if(!private_ip(addr)||mask==0||mask==0xffffffffu){server_stop(s,"Private LAN required");return false;}
 s->addr=addr;s->mask=mask;s->rng=rng;s->rng_arg=arg;
 s->trusted=(pair!=NULL);
 if(pair)memcpy(s->token,pair->token,sizeof(s->token));
 else {unsigned char token[NX2_TOKEN_LEN/2];if(rng(arg,token,sizeof(token))){server_stop(s,"Random failed");return false;}hex(s->token,token,sizeof(token));mbedtls_platform_zeroize(token,sizeof(token));}
 canvas_start(&s->canvas,s->token,now);
 int rc=tls_config(s,pair);if(rc){char msg[64];snprintf(msg,sizeof(msg),"TLS setup failed: %d",rc);server_stop(s,msg);return false;}
 s->listener=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);if(s->listener<0){server_stop(s,"Socket failed");return false;}
 struct sockaddr_in sa={0};sa.sin_family=AF_INET;sa.sin_port=htons(NX2_PORT);sa.sin_addr.s_addr=addr;
 if(!nonblocking(s->listener)||bind(s->listener,(struct sockaddr*)&sa,sizeof(sa))||listen(s->listener,1)){server_stop(s,"Bind/listen failed");return false;}
 s->active=true;return true;
}
void server_poll(Server*s,uint64_t now){
 if(!s->active)return;
 if(canvas_expired(&s->canvas,now)){server_stop(s,"Session expired");return;}
 if(s->peer<0){struct sockaddr_in a={0};socklen_t n=sizeof(a);int fd=accept(s->listener,(struct sockaddr*)&a,&n);if(fd<0){if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR)server_stop(s,"Accept failed");return;}
  if(n<sizeof(a)||a.sin_family!=AF_INET||!private_ip(a.sin_addr.s_addr)||(a.sin_addr.s_addr&s->mask)!=(s->addr&s->mask)||!nonblocking(fd)){close(fd);return;}
  s->peer=fd;close(s->listener);s->listener=-1;s->accepted=now;mbedtls_ssl_set_bio(&s->ssl,&s->peer,bio_send,bio_recv,NULL);}
 if(!s->handshake){if(now-s->accepted>=5000){server_stop(s,"TLS timeout");return;}int r=mbedtls_ssl_handshake(&s->ssl);if(want(r))return;if(r!=0){server_stop(s,"TLS handshake failed");return;}s->handshake=true;}
 if(!s->canvas.paired&&now-s->accepted>=10000){server_stop(s,"Pairing timeout");return;}
 if(s->outpos<s->outlen){int w=mbedtls_ssl_write(&s->ssl,(unsigned char*)s->out+s->outpos,s->outlen-s->outpos);if(want(w))return;if(w<=0){server_stop(s,"Peer disconnected");return;}s->outpos+=(size_t)w;return;}
 // One character at a time (bounded by one line/iteration); TLS retains record remainder.
 for(size_t budget=0;budget<NX2_LINE_MAX+1;budget++){
  unsigned char ch;int r=mbedtls_ssl_read(&s->ssl,&ch,1);if(want(r))return;if(r<=0){server_stop(s,"Peer disconnected");return;}
  if(ch=='\n'){s->line[s->len]=0;if(!canvas_command(&s->canvas,s->line,now,s->out)){server_stop(s,"Pairing or request rejected");return;}s->len=0;s->outpos=0;s->outlen=strlen(s->out);if(s->canvas.paired)mbedtls_platform_zeroize(s->token,sizeof(s->token));return;}
  if(ch<32||ch>126||s->len>=NX2_LINE_MAX){server_stop(s,"Invalid input");return;}s->line[s->len++]=(char)ch;
 }
}
