// Quicksort over signed words: recursion, signed compares and swaps in memory.
#include "lib.h"

static volatile int items[64];

static __attribute__((noinline)) void sort(int low, int high) {
	if (low >= high) return;
	int pivot = items[high], store = low;
	for (int i = low; i < high; i++) {
		if (items[i] >= pivot) continue;
		int t = items[i];
		items[i] = items[store];
		items[store++] = t;
	}
	items[high] = items[store];
	items[store] = pivot;
	sort(low, store - 1);
	sort(store + 1, high);
}

int main(void) {
	u32 state = 0x2545f491;
	for (int i = 0; i < 64; i++) items[i] = (int)next_random(&state);
	sort(0, 63);
	int ordered = 1;
	for (int i = 0; i < 64; i++) {
		print_hex((u32)items[i]);
		if (i && items[i - 1] > items[i]) ordered = 0;
	}
	print(ordered ? "sorted\n" : "NOT SORTED\n");
	return 0;
}
