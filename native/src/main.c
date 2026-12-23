#include <switch.h>
#include <arpa/inet.h>
#include <sys/socket.h>
#include <stdio.h>
#include <stdint.h>
#include "server.h"
static int rng(void*a,unsigned char*out,size_t n){(void)a;randomGet(out,n);return 0;}
static uint64_t now_ms(void){return armTicksToNs(armGetSystemTick())/1000000;}
static void draw(Server*s,bool avail){
 consoleClear();printf("NX2 CONTROL 0.1.2 - NATIVE APP TEST\n\n");printf("Only this test canvas can be viewed/controlled.\nNo controls are forwarded to other apps.\n[+] Exit    [B] Disconnect    [A] Approve local session\n\n");
 if(!avail)printf("Socket init failed; restart app.\n");
 else if(!s->active)printf("NOT SHARING. %s\nPress A to approve a new session.\n",s->reason);
 else{char ip[INET_ADDRSTRLEN];inet_ntop(AF_INET,&s->addr,ip,sizeof(ip));printf("LOCAL SESSION  %s:%d  %s\n",ip,NX2_PORT,s->canvas.paired?"CONNECTED":"Waiting for PC");if(s->trusted&&!s->canvas.paired)printf("Trusted USB-paired PC: waiting.\n");else if(!s->canvas.paired)printf("Certificate fingerprint (exact SHA256):\n%.32s\n%s\nPairing code: %s\n",s->pin,s->pin+32,s->token);printf("\nVisible app canvas (same board at PC):\n");for(int y=0;y<8;y++){for(int x=0;x<8;x++)printf("%c ",x==s->canvas.x&&y==s->canvas.y?'@':'.');putchar('\n');}printf("Score: %u   Color: %u\n",s->canvas.score,s->canvas.color);}
 consoleUpdate(NULL);
}
int main(void){
 consoleInit(NULL);padConfigureInput(1,HidNpadStyleSet_NpadStandard);PadState pad;padInitializeDefault(&pad);Server s;server_init(&s);
 bool sock=R_SUCCEEDED(socketInitializeDefault());uint64_t redraw=0;
 Pairing pair;bool mounted=false;
 if(!fsdevGetDeviceFileSystem("sdmc"))mounted=R_SUCCEEDED(fsdevMountSdmc());
 int paired=fsdevGetDeviceFileSystem("sdmc")?pairing_load(&pair,"sdmc:/switch/NX2-Control.pair"):-1;
 if(paired<0)server_stop(&s,"Invalid pair file; no session allowed");
 while(appletMainLoop()){
  uint64_t now=now_ms();AppletFocusState focus=appletGetFocusState();
  if(focus==AppletFocusState_OutOfFocus||focus==AppletFocusState_Background){if(s.active)server_stop(&s,"Focus lost");svcSleepThread(16000000);continue;}
  padUpdate(&pad);u64 b=padGetButtonsDown(&pad);if(b&HidNpadButton_Plus)break;
  if(b&HidNpadButton_B){server_stop(&s,"Disconnected locally");redraw=0;}
  if(sock&&paired>=0&&!s.active&&(b&HidNpadButton_A)&&!(b&HidNpadButton_B)){
    u32 addr=0,mask=0,gateway=0,dns1=0,dns2=0;
    if(R_SUCCEEDED(nifmInitialize(NifmServiceType_User))){Result rc=nifmGetCurrentIpConfigInfo(&addr,&mask,&gateway,&dns1,&dns2);nifmExit();if(R_SUCCEEDED(rc))server_start(&s,addr,mask,rng,NULL,now,paired==1?&pair:NULL);else server_stop(&s,"No current LAN address");}
    else {server_stop(&s,"Network unavailable");}
    redraw=0;
  }
  server_poll(&s,now);if(now>=redraw){draw(&s,sock);redraw=now+100;}svcSleepThread(16000000);
 }
 server_stop(&s,"Exit");pairing_clear(&pair);if(mounted)fsdevUnmountDevice("sdmc");if(sock)socketExit();consoleExit(NULL);return 0;
}
