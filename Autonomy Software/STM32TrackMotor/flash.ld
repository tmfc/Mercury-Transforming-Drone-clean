ENTRY(reset)
MEMORY { IMAGE (rx) : ORIGIN = DEFINED(IMAGE_BASE) ? IMAGE_BASE : 0x08000000, LENGTH = 16K }
SECTIONS {
    .text : {
        KEEP(*(.vectors))
        *(.text .text.*)
        *(.rodata .rodata.*)
        . = ALIGN(4);
    } > IMAGE
    .data : { *(.data .data.*) } > IMAGE
    .bss (NOLOAD) : { *(.bss .bss.* COMMON) } > IMAGE
    /DISCARD/ : { *(.ARM.exidx* .ARM.extab*) }
}
ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "startup does not initialize RAM sections")
