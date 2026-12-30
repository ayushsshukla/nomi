// Byte flags in memory and nested loops: the primes below 200.
#include "lib.h"

static volatile u8 composite[200];

int main(void) {
	u32 count = 0;
	for (u32 i = 2; i < 200; i++) {
		if (composite[i]) continue;
		count++;
		print_hex(i);
		for (u32 k = i + i; k < 200; k += i) composite[k] = 1;
	}
	print("count ");
	print_hex(count);
	return 0;
}
