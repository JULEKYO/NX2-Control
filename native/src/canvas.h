#ifndef NX2_CANVAS_H
#define NX2_CANVAS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define NX2_TOKEN_LEN 32
#define NX2_LINE_MAX 96
#define NX2_REPLY_MAX 96
#define NX2_HARD_MS 900000u
#define NX2_IDLE_MS 30000u
#define NX2_RATE_MS 40u
typedef struct {int x,y; unsigned score,color; uint64_t started,last,prev_input,seq; bool paired; char token[NX2_TOKEN_LEN+1];} Canvas;
void canvas_start(Canvas *c,const char token[NX2_TOKEN_LEN+1],uint64_t now);
bool canvas_expired(const Canvas *c,uint64_t now);
// Return false to close the entire consent session; reply (if any) uses app-only state.
bool canvas_command(Canvas *c,const char *line,uint64_t now,char reply[NX2_REPLY_MAX]);
#endif
