# Runs a C program: sets the stack to the top of the 128 KiB RAM, calls main, then stops.
	.section .text.start
	.global _start
_start:
	lui	sp, 0x20000 >> 12
	jal	ra, main
	ebreak
