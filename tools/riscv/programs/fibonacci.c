// Recursion: deep calls, stack frames and returns.
#include "lib.h"

static __attribute__((noinline)) u32 fibonacci(u32 n) {
	return n < 2 ? n : fibonacci(n - 1) + fibonacci(n - 2);
}

int main(void) {
	for (u32 n = 0; n <= 10; n++) print_hex(fibonacci(n));
	return 0;
}
