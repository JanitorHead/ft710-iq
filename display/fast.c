/* What of the emulator would take too long in Python (fast.py). First the inner loop of timed.py: the firmware runs 24 instructions at a time, and each access to the slow RAM is counted. It comes back to Python
   when something there has to be done: an event is due, an interrupt can be taken, or the program has touched a peripheral. The sums are made in the same order as they
   were in Python, so the result is the same to the last byte. It is given unicorn's functions, so that nothing is linked. */
#include <stdint.h>
#include <stddef.h>
typedef int (*start_t)(void *, uint64_t, uint64_t, uint64_t, size_t); typedef int (*reg_t)(void *, int, void *); typedef int (*mem_t)(void *, uint64_t, void *, uint64_t);
struct state {
    double t, cost, slow, due, end;                     /* seconds, slow accesses in this step, ns of each, next event, when to stop */
    int64_t next; uint64_t unaligned;                   /* where the last access ended; accesses of our code that the radio may not allow */
    void *uc; start_t start; reg_t rd, wr; mem_t mrd, mwr; const uint32_t *hang; uint8_t *seen;
    uint32_t pc, prev, low; int32_t spins, touched, want, active, burst, hangs, error, fault, reg_pc, reg_cpsr, reg_spsr, reg_lr, reg_cp;
};
struct cp { uint32_t cp, is64, sec, crn, crm, opc1, opc2; uint64_t val; };
enum { STEP = 24 };
void on_access(void *uc, int kind, uint64_t addr, int size, int64_t v, struct state *s) {
    if (addr % size) { uint32_t pc = 0; s->rd(uc, s->reg_pc, &pc); if (pc >= 0x2042BC10 && pc < 0x2043C000) s->unaligned++; }
    if (!s->burst) { s->cost += 1; return; }
    s->cost += (int64_t)addr == s->next ? .05 : kind == 17 ? .2 : 1.; s->next = addr + size;          /* 17: UC_MEM_WRITE */
}
void on_stack(void *uc, int kind, uint64_t addr, int size, int64_t v, struct state *s) { if (addr < s->low) s->low = addr; }
void on_block(void *uc, uint64_t addr, uint32_t size, struct state *s) { addr -= 0x20100000; if (addr < 0x400000) s->seen[addr >> 1] = 1; }      /* for test_boot.py: what has been run */
void on_call(void *uc, uint32_t number, struct state *s) {       /* the program calls its kernel: svc, as Boot.on_intr */
    uint32_t cpsr = 0, pc = 0, x; struct cp v = { 15, 0, 0, 12, 0, 0, 0, 0 }; if (number != 2) { s->fault = number; s->touched = 1; return; }
    s->rd(uc, s->reg_cpsr, &cpsr); s->rd(uc, s->reg_pc, &pc); s->rd(uc, s->reg_cp, &v);
    x = (cpsr & ~0x3Fu) | 0x93; s->wr(uc, s->reg_cpsr, &x); s->wr(uc, s->reg_spsr, &cpsr); x = pc | (cpsr & 0x20 ? 1 : 0); s->wr(uc, s->reg_lr, &x); x = ((uint32_t)v.val ? (uint32_t)v.val : 0x20100000) + 8; s->wr(uc, s->reg_pc, &x);
}
static void conditional(struct state *s, uint32_t pc) {  /* unicorn, stopped inside a Thumb IT block, forgets the condition of the rest of it: put it back */
    uint16_t w[4]; if (s->mrd(s->uc, pc - 8, w, 8)) return;
    for (int k = 1; k < 5; k++) {                       /* IT k halfwords back: mask with 4 - n trailing zeros */
        uint32_t it = w[4 - k], m = it & 15; if (it >> 8 != 0xBF || !m) continue;
        int n = 4 - __builtin_ctz(m), at = 4 - k + 1, done = 0;
        while (at < 4) { uint32_t h = w[at] >> 11; at += h == 0x1D || h == 0x1E || h == 0x1F ? 2 : 1; done++; }
        if (at == 4 && done < n) { uint32_t q = (it & 0xE0) | ((it & 0x1F) << done & 0x1F), c = 0; s->rd(s->uc, s->reg_cpsr, &c); c = (c & ~0x0600FC00u) | (q >> 2) << 10 | (q & 3) << 25; s->wr(s->uc, s->reg_cpsr, &c); }
        return;
    }
}
int run(struct state *s) {                              /* 1: the end of this step is for Python; 0: it is time to stop */
    static uint8_t ones[12] = { 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1 };
    while (s->t < s->end) {
        uint32_t pc = 0, cpsr = 0; s->cost = 0; s->touched = 0;
        if ((s->error = s->start(s->uc, s->pc, 0, 0, STEP))) return 1;
        s->rd(s->uc, s->reg_pc, &pc); s->rd(s->uc, s->reg_cpsr, &cpsr); if (cpsr & 0x20) conditional(s, pc);
        s->t += (STEP * 5 + s->cost * s->slow) * 1e-9; s->pc = pc;
        if (pc >= 0x2011FE00 && pc < 0x20120400) s->mwr(s->uc, 0x20800454, ones, 12);       /* its interrupts */
        int stop = s->touched || s->t >= s->due || pc < 0x10000 || (s->want && !(cpsr & 0x80)); for (int k = 0; k < s->hangs; k++) stop |= pc == s->hang[k];
        if (stop) return 1;
        /* the idle loop of main: nothing to run until the next event */
        if (!s->active && pc >= 0x2015433C && pc < 0x2015437C && (pc & ~0x7Fu) == s->prev && s->cost < 4) s->spins++; else s->spins = 0;
        s->prev = pc & ~0x7Fu; if (s->spins > 60 && s->due > s->t) s->t = s->due;
        if (cpsr & 0x20) s->pc = pc | 1;
    }
    return 0;
}
