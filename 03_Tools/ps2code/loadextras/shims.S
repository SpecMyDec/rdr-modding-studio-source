# The load screen extras' entries from the game (loadextras.c). Each saves the registers the game keeps across a call
# (s0-s7, fp, gp as 128-bit -- the EE's registers are 128 bits wide --, ra, f20-f31: the C keeps only some of them).
        .set noreorder
        .set noat
        .text

# sq / lq (the EE's 128-bit store / load): not known to the assembler, so as words
#define SQ(rt, off) .word (0x7C000000 | (29 << 21) | ((rt) << 16) | (off))
#define LQ(rt, off) .word (0x78000000 | (29 << 21) | ((rt) << 16) | (off))

#define SAVE \
        addiu $sp, $sp, -0xF0; \
        SQ(16, 0x00); SQ(17, 0x10); SQ(18, 0x20); SQ(19, 0x30); SQ(20, 0x40); SQ(21, 0x50); SQ(22, 0x60); \
        SQ(23, 0x70); SQ(30, 0x80); SQ(28, 0x90); \
        sd $ra, 0xA0($sp); \
        swc1 $f20, 0xB0($sp); swc1 $f21, 0xB4($sp); swc1 $f22, 0xB8($sp); swc1 $f23, 0xBC($sp); \
        swc1 $f24, 0xC0($sp); swc1 $f25, 0xC4($sp); swc1 $f26, 0xC8($sp); swc1 $f27, 0xCC($sp); \
        swc1 $f28, 0xD0($sp); swc1 $f29, 0xD4($sp); swc1 $f30, 0xD8($sp); swc1 $f31, 0xDC($sp)

#define RESTORE \
        LQ(16, 0x00); LQ(17, 0x10); LQ(18, 0x20); LQ(19, 0x30); LQ(20, 0x40); LQ(21, 0x50); LQ(22, 0x60); \
        LQ(23, 0x70); LQ(30, 0x80); LQ(28, 0x90); \
        ld $ra, 0xA0($sp); \
        lwc1 $f20, 0xB0($sp); lwc1 $f21, 0xB4($sp); lwc1 $f22, 0xB8($sp); lwc1 $f23, 0xBC($sp); \
        lwc1 $f24, 0xC0($sp); lwc1 $f25, 0xC4($sp); lwc1 $f26, 0xC8($sp); lwc1 $f27, 0xCC($sp); \
        lwc1 $f28, 0xD0($sp); lwc1 $f29, 0xD4($sp); lwc1 $f30, 0xD8($sp); lwc1 $f31, 0xDC($sp)

# 0x002268B4's wrapper (codemods_loadhold) calls this with a0 = the .lsh reader
        .globl lx_hook_register
        .type lx_hook_register, @function
lx_hook_register:
        SAVE
        jal lx_register
        nop
        RESTORE
        jr $ra
        addiu $sp, $sp, 0xF0

# 0x00224CE0: jal 0x002259C0 (a0 = the show) -- our characters and props made, then the game's call
        .globl lx_hook_create
        .type lx_hook_create, @function
lx_hook_create:
        SAVE
        move $16, $4                # s0 = the show
        jal lx_create
        nop
        move $4, $16
        RESTORE
        lui $25, 0x0022
        ori $25, $25, 0x59C0
        jr $25                      # the game's own (returns to the show's setup)
        addiu $sp, $sp, 0xF0

# 0x00224128: jal 0x00222008 (a0 show, a1 weapon animation, a2 pose, a3 the character's world matrix, t0 0, f12 phase)
# -- the game's weapon draw, then ours (f29 = the frame's time, kept by the show's frame)
        .globl lx_hook_draw
        .type lx_hook_draw, @function
lx_hook_draw:
        SAVE
        move $16, $4                # s0 = the show
        move $17, $7                # s1 = the world matrix
        lui $25, 0x0022
        ori $25, $25, 0x2008
        jalr $25
        nop
        move $4, $16
        move $5, $17
        mfc1 $6, $f29
        jal lx_draw
        nop
        RESTORE
        jr $ra
        addiu $sp, $sp, 0xF0

# lx_sample(a0 anim, a1 pose, f14 phase -- n32 puts the third argument there): 0x002CF530 takes it in f12
        .globl lx_sample
        .type lx_sample, @function
lx_sample:
        mov.s $f12, $f14
        lui $25, 0x002C
        ori $25, $25, 0xF530
        jr $25
        nop
