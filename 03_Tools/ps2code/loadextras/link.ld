/* The load screen extras' code at 0x000A0000 (free RAM: the game's own low memory ends near 0x00095100, Survival's
   hooks start at 0x000BC000, the other code mods at 0x000F0000) */
SECTIONS {
    . = 0x000A0000;
    .text : { *(.text*) }
    __text_end = .;
    .rodata : { *(.rodata*) }
    .data : { *(.data*) *(.sdata*) }
    __bss_start = .;
    .bss : { *(.bss*) *(.sbss*) *(COMMON) }
    _end = .;
    /DISCARD/ : { *(.MIPS.*) *(.reginfo) *(.pdr) *(.comment) *(.gnu*) *(.eh_frame*) *(.got*) *(.note*) }
}
