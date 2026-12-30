// Byte and halfword loads and stores at every offset, signed and unsigned.
#include "lib.h"

static union {
	volatile u8 bytes[32];
	volatile signed char signed_bytes[32];
	volatile u16 halves[16];
	volatile short signed_halves[16];
	volatile u32 words[8];
} mem;

int main(void) {
	u32 state = 0x9e3779b9;
	for (int i = 0; i < 32; i++) mem.bytes[i] = (u8)next_random(&state);
	for (int i = 0; i < 8; i++) print_hex(mem.words[i]);
	for (int i = 0; i < 32; i++) print_hex((u32)mem.signed_bytes[i] ^ (u32)mem.bytes[i] << 8);
	for (int i = 0; i < 16; i++) print_hex((u32)mem.signed_halves[i] + mem.halves[i]);
	for (int i = 0; i < 16; i++) mem.halves[15 - i] = (u16)(mem.halves[i] + mem.bytes[i]);
	for (int i = 0; i < 8; i++) print_hex(mem.words[i]);
	return 0;
}
