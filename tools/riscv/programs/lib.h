// The console port and small helpers for the C programs. There is no C library.
#pragma once

typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

static inline void put(char c) { *(volatile u32 *)0x10000000 = (u8)c; }

static inline void print(const char *s) {
	while (*s) put(*s++);
}

static inline void print_hex(u32 x) {
	for (int shift = 28; shift >= 0; shift -= 4) put("0123456789abcdef"[x >> shift & 15]);
	put('\n');
}

// A small xorshift generator, so runs are repeatable.
static inline u32 next_random(u32 *state) {
	u32 x = *state;
	x ^= x << 13;
	x ^= x >> 17;
	x ^= x << 5;
	return *state = x;
}
