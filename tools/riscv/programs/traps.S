# One program per case, picked by CASE. Each writes 1 to the console, runs the instruction under
# test, then writes 2. A trap means the 2 is never written.
#define DATA 0x1000
#define PORT 0x10000000

	.section .text.start
	.global _start
_start:
	lui	x10, PORT >> 12
	li	x11, 1
	li	x12, 2
	lui	x13, DATA >> 12
	li	x14, 0x12345678
	sw	x14, 0(x13)
	sw	x11, 0(x10)

#if CASE == 0		// ecall
	ecall
#elif CASE == 1		// ebreak
	ebreak
#elif CASE == 2		// zero_word
	.word	0x00000000
#elif CASE == 3		// ones_word
	.word	0xffffffff
#elif CASE == 4		// mul
	.word	0x02c585b3
#elif CASE == 5		// rdcycle
	.word	0xc0002573
#elif CASE == 6		// fence_i
	.word	0x0000100f
#elif CASE == 7		// fence_continues
	fence
#elif CASE == 8		// shift_bad_funct7
	.word	0x40159593
#elif CASE == 9		// add_bad_funct7
	.word	0x80c585b3
#elif CASE == 10	// load_bad_width
	.word	0x0006b583
#elif CASE == 11	// store_bad_width
	.word	0x00e6b023
#elif CASE == 12	// branch_bad_condition
	.word	0x00c5a463
#elif CASE == 13	// jalr_bad_funct3
	.word	0x00069067
#elif CASE == 14	// lw_misaligned_1
	lw	x14, 1(x13)
#elif CASE == 15	// lw_misaligned_2
	lw	x14, 2(x13)
#elif CASE == 16	// lh_misaligned_1
	lh	x14, 1(x13)
#elif CASE == 17	// lhu_misaligned_3
	lhu	x14, 3(x13)
#elif CASE == 18	// sw_misaligned_1
	sw	x12, 1(x13)
#elif CASE == 19	// sw_misaligned_2
	sw	x12, 2(x13)
#elif CASE == 20	// sh_misaligned_1
	sh	x12, 1(x13)
#elif CASE == 21	// sh_misaligned_3
	sh	x12, 3(x13)
#elif CASE == 22	// jal_misaligned
	.word	0x0060006f
#elif CASE == 23	// jalr_misaligned
	jalr	x0, 2(x0)
#elif CASE == 24	// jalr_clears_bit_0
	la	x15, after
	jalr	x1, 1(x15)
	sw	x0, 0(x10)
#elif CASE == 25	// branch_taken_misaligned
	.word	0x00b58363
#elif CASE == 26	// branch_not_taken_misaligned
	.word	0x00c58363
#elif CASE == 27	// compressed
	.word	0x00010001
#endif

after:
	sw	x12, 0(x10)
	ebreak
