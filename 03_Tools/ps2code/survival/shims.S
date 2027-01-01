# Survival's floating point calls (the C is built soft-float: the floats are passed here as their bits).
        .set noreorder
        .text
        .globl sv_text
        .type sv_text, @function
# sv_text(a0 font, a1 text, a2 options, a3 x bits, a4 y bits, a5 scale bits): the game's text drawer 0x17A078
# (a0 font, a1 text, a2 options, a3 0, t0 0, f12 x, f13 y, f14 / f15 scale), as the HUD calls it
sv_text:
        .word 0x44876000            # mtc1 a3, f12
        .word 0x44886800            # mtc1 a4 ($8), f13
        .word 0x44897000            # mtc1 a5 ($9), f14
        .word 0x44897800            # mtc1 a5 ($9), f15
        move $7, $0
        move $8, $0
        lui $25, 0x0017
        ori $25, $25, 0xA078
        jr $25
        nop

# sv_damage_again(a0 = 8 words: a0 a1 a2 a3 t0 t1 t2 and f12's bits, as the damage function 0x276D18 had them): the
# same damage done again (a zombie's double swing's second hit, 2026-12-22)
        .globl sv_damage_again
        .type sv_damage_again, @function
sv_damage_again:
        .word 0xC48C001C            # lwc1 f12, 28(a0)
        lw $10, 24($4)
        lw $9, 20($4)
        lw $8, 16($4)
        lw $7, 12($4)
        lw $6, 8($4)
        lw $5, 4($4)
        lw $4, 0($4)
        lui $25, 0x0027
        ori $25, $25, 0x6D18
        jr $25
        nop

# sv_fade_slot(a0 = a stream slot, a1 = seconds' float bits): that stream faded out (0x27C508(slot, f12)), as the
# game's own fade of every stream does (0x27D830) -- the game over's hush of the level's music (2026-12-22)
        .globl sv_fade_slot
        .type sv_fade_slot, @function
sv_fade_slot:
        .word 0x44856000            # mtc1 a1, f12
        lui $25, 0x0027
        ori $25, $25, 0xC508
        jr $25
        nop

# sv_pickup(a0 = 3x4 matrix, a1 type, a2 name): the game's pickup drop 0x393488 (a0 matrix, a1 type, a2 name, f12 amount,
# f13 ammo: 0, 0 -- the weapon's own) -- the gun shown over the Mystery Box (2026-12-24)
        .globl sv_pickup
        .type sv_pickup, @function
sv_pickup:
        .word 0x44806000            # mtc1 zero, f12
        .word 0x44806800            # mtc1 zero, f13
        lui $25, 0x0039
        ori $25, $25, 0x3488
        jr $25
        nop

# float helpers for the C (bits in, bits out): EE FPU single precision
        .globl sv_fadd
        .type sv_fadd, @function
sv_fadd:                                # a0 + a1
        .word 0x44840000            # mtc1 a0, f0
        .word 0x44850800            # mtc1 a1, f1
        .word 0x46010000            # add.s f0, f0, f1
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
        .globl sv_fsub
        .type sv_fsub, @function
sv_fsub:                                # a0 - a1
        .word 0x44840000            # mtc1 a0, f0
        .word 0x44850800            # mtc1 a1, f1
        .word 0x46010001            # sub.s f0, f0, f1
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
        .globl sv_fmul
        .type sv_fmul, @function
sv_fmul:                                # a0 * a1
        .word 0x44840000            # mtc1 a0, f0
        .word 0x44850800            # mtc1 a1, f1
        .word 0x46010002            # mul.s f0, f0, f1
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
        .globl sv_fdiv
        .type sv_fdiv, @function
sv_fdiv:                                # a0 / a1
        .word 0x44840000            # mtc1 a0, f0
        .word 0x44850800            # mtc1 a1, f1
        .word 0x46010003            # div.s f0, f0, f1
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
        .globl sv_fsqrt
        .type sv_fsqrt, @function
sv_fsqrt:                               # sqrt(a0)
        .word 0x44840800            # mtc1 a0, f1
        .word 0x46010004            # sqrt.s f0, f1 (the EE reads ft)
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
        .globl sv_itof
        .type sv_itof, @function
sv_itof:                                # (float) a0
        .word 0x44840000            # mtc1 a0, f0
        .word 0x46800020            # cvt.s.w f0, f0
        .word 0x44020000            # mfc1 v0, f0
        jr $31
        nop
