/* Survival's code at 0x000C0000 (below the Studio's other caves at 0x000F0000; the table at 0x000E0000) */
SECTIONS {
    . = 0x000C0000;
    .text : { *(.text*) }
    .rodata : { *(.rodata*) }
    .data : { *(.data*) *(.sdata*) }
    __bss_start = .;
    .bss : { *(.bss*) *(.sbss*) *(COMMON) }
    _end = .;
    /DISCARD/ : { *(.MIPS.*) *(.reginfo) *(.pdr) *(.comment) *(.gnu*) *(.eh_frame*) *(.got*) *(.note*) }
}
