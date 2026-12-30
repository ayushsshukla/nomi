// Shifts by every amount, both compares, and multiply and divide done in software.
#include "lib.h"

static __attribute__((noinline)) u32 multiply(u32 a, u32 b) {
	u32 sum = 0;
	for (; b; b >>= 1, a <<= 1)
		if (b & 1) sum += a;
	return sum;
}

static __attribute__((noinline)) u32 divide(u32 a, u32 b, u32 *rest) {
	u32 quotient = 0, r = 0;
	for (int i = 31; i >= 0; i--) {
		r = r << 1 | (a >> i & 1);
		if (r >= b) {
			r -= b;
			quotient |= 1u << i;
		}
	}
	*rest = r;
	return quotient;
}

int main(void) {
	volatile u32 patterns[4] = {0x80000001, 0x7ffffffe, 0xdeadbeef, 0x00010000};
	for (int p = 0; p < 4; p++) {
		for (u32 by = 0; by < 32; by++) {
			u32 x = patterns[p];
			print_hex((x << by) ^ (x >> by) ^ (u32)((int)x >> by));
		}
		for (int q = 0; q < 4; q++) {
			u32 a = patterns[p], b = patterns[q], rest;
			print_hex((u32)(a < b) << 1 | (u32)((int)a < (int)b));
			print_hex(multiply(a, b));
			print_hex(divide(a, b, &rest));
			print_hex(rest);
		}
	}
	return 0;
}
