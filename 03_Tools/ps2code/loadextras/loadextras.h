/* More load screen characters and props on the PS2 (loadextras.c). */
#ifndef LOADEXTRAS_H
#define LOADEXTRAS_H

typedef unsigned int u32;
typedef int s32;
typedef unsigned short u16;
typedef short s16;
typedef unsigned char u8;
typedef long long s64;

#define NX 4            /* more characters */
#define NP 8            /* props */
#define TLEN 112        /* one field's text */
#define NAMELEN 40      /* a code, animation, model or bone name */
#define MAXCH 256       /* an animation's channels at most (3 + 3 x bones: Red 162, the horse 183) */

void lx_register(void *reader);
void lx_create(void *show);
void lx_draw(void *show, const float *main_world, u32 dt_bits);

#endif
