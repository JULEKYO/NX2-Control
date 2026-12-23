#include "canvas.h"
#include <stdio.h>
#include <string.h>
#include <inttypes.h>
#include <limits.h>
void canvas_start(Canvas *c,const char token[NX2_TOKEN_LEN+1],uint64_t now){memset(c,0,sizeof(*c));c->x=3;c->y=3;c->started=c->last=now;memcpy(c->token,token,NX2_TOKEN_LEN+1);}
bool canvas_expired(const Canvas *c,uint64_t now){return now<c->started || now<c->last || now-c->started>=(c->paired?300000u:NX2_HARD_MS) || now-c->last>=(c->paired?NX2_IDLE_MS:600000u);}
static void state(Canvas*c,char reply[NX2_REPLY_MAX]){snprintf(reply,NX2_REPLY_MAX,"OK %d %d %u %u\n",c->x,c->y,c->score,c->color);}
static bool match(const char *a,const char*b){unsigned diff=0;for(size_t i=0;i<NX2_TOKEN_LEN;i++)diff|=(unsigned char)a[i]^(unsigned char)b[i];return diff==0;}
bool canvas_command(Canvas*c,const char*line,uint64_t now,char reply[NX2_REPLY_MAX]){
 reply[0]=0;if(canvas_expired(c,now))return false;
 size_t len=strnlen(line,NX2_LINE_MAX+1);if(len>NX2_LINE_MAX)return false;
 if(!c->paired){if(len!=5+NX2_TOKEN_LEN||memcmp(line,"PAIR ",5)||!match(line+5,c->token))return false;c->paired=true;c->started=c->last=now;memset(c->token,0,sizeof(c->token));state(c,reply);return true;}
 if(strcmp(line,"VIEW")==0){state(c,reply);return true;}
 if(strncmp(line,"INPUT ",6))return false;
 const char *p=line+6;uint64_t seq=0;if(*p<'0'||*p>'9')return false;
 while(*p>='0'&&*p<='9'){unsigned d=*p++-'0';if(seq>(UINT64_MAX-d)/10)return false;seq=seq*10+d;}
 if(*p++!=' '||seq<=c->seq)return false;
 bool known=!strcmp(p,"LEFT")||!strcmp(p,"RIGHT")||!strcmp(p,"UP")||!strcmp(p,"DOWN")||!strcmp(p,"A")||!strcmp(p,"B");if(!known)return false;
 if(c->seq&&now-c->prev_input<NX2_RATE_MS){snprintf(reply,NX2_REPLY_MAX,"RATE\n");return true;}
 c->seq=seq;c->prev_input=c->last=now;
 if(!strcmp(p,"LEFT")&&c->x>0)c->x--;
 if(!strcmp(p,"RIGHT")&&c->x<7)c->x++;
 if(!strcmp(p,"UP")&&c->y>0)c->y--;
 if(!strcmp(p,"DOWN")&&c->y<7)c->y++;
 if(!strcmp(p,"A")&&c->score<UINT_MAX)c->score++;
 if(!strcmp(p,"B"))c->color=(c->color+1)%4;
 state(c,reply);return true;
}
