/* The radio's own screen, sent to the PC over the USB bridge it reads (firmware V01-08): 800 x 480 dots, RGB565, in three layers that the PC puts together:
   1 background, 2 scope, meter and frequency, 3 menus and popups. The last two have two buffers each, and the firmware says which one is being shown.
   The link carries one layer per second at most, so only what has changed goes, and packed: 8 rows at a time, as runs of dots of the same colour.
   All the work is done in the kernel's idle hook, which the firmware leaves empty: no task or interrupt waits for it. With the scope moving fast the radio may
   have no time to spare at all, so while the PC looks, and only then, the task that draws rests up to 10 ms after a picture (hook 5) if there was too little.
   The interrupt of the link only takes the packets that are ready.
   A packet, in words: "SCRN" | bytes in all, number << 16 | check of what follows | the two windows, 10 words | rows, until the end:
   layer - 1, group << 8, runs << 16 | lengths, a byte each | colours, 16 bits each, both filled up to a word. Runs 0: the 6,400 dots as they are.
   The PC says with remote.c's messages that it wants the screen, and which packet did not arrive well: its rows are sent again. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define LOOK REG(0x605F3128)                            /* remote.c. Bit 0: wanted; 3..1: another number, everything again; 5..4: another number, packet 13..6 again; 14: a file is coming, see file.c */
#define TICKS REG(0x208003C8)                           /* the kernel's clock, 10 ms */
#define TICK_WAITS (*(volatile u8 *)0x208003DD)         /* the idle loop has to attend to it */
#define IDLE_HOOK REG(0x208003B0)
#define SHOWN(l) REG(0x208F4D40 + 16 * (l))             /* what the firmware last gave the video controller for layers 1 and 2 (from 0) */
#define WINDOW(l) (0x209080E4u + 0x24 * ((l) + 3))      /* their alpha windows: there black is black, not transparent */
#define GROUPS 60u                                      /* of 8 rows */
#define ENOUGH 160u                                      /* rows looked at for each picture the radio draws; all of them, some more than once, are 1,200 */
#define MOST 4200u                                      /* runs: with more, the dots as they are take less */
struct queue { u32 wr, rd, sending, size[3]; };
#define Q ((volatile struct queue *)0x605F3200u)        /* shared with the interrupt; relay.c clears it at boot */
#define PACKET(n) (0x605F4000u + 0x4000u * ((n) % 3))   /* uncached, up to the end of that block */
struct work { u32 look, on, done, seen_done, fill, step, round, used, since, a, b, row, runs, last, len, hash, from, l, g, seen[3][GROUPS]; u8 sent[3][GROUPS], count[MOST]; u16 colour[MOST]; u32 dots[400]; };
#define W ((struct work *)0x2043C000u)                  /* cached; the boot copies flash up to here, but no image reaches it */

u32 screen_next(u32 *n) {                               /* interrupt: the packet sent is free now; the next one, if there is */
    if (Q->sending) { Q->sending = 0; Q->rd++; }
    u32 r = Q->rd; if (r == Q->wr) return 0;
    Q->sending = 1; *n = Q->size[r % 3]; return PACKET(r);
}
static void row(u32 from) {                             /* 1,600 bytes from uncached RAM, eight words at a time */
    u32 *to = W->dots, *end = to + 400;
    __asm__ volatile("1: ldmia %0!, {r3-r10}\n stmia %1!, {r3-r10}\n cmp %1, %2\n bne 1b" : "+r"(from), "+r"(to) : "r"(end) : "r3", "r4", "r5", "r6", "r7", "r8", "r9", "r10", "memory", "cc");
}
static void pack(void) {
    u32 last = W->last, len = W->len, n = W->runs, h = W->hash;
    for (u32 i = 0; i < 400; i++) {
        u32 w = W->dots[i]; h = h * 0x01000193 ^ w;
        if (w == (last | last << 16) && len < 254) { len += 2; continue; }
        for (u32 k = 0; k < 2; k++, w >>= 16) {
            u32 d = w & 0xFFFF; if (d == last && len < 255) { len++; continue; }
            if (len) { if (n < MOST) { W->count[n] = len; W->colour[n] = last; } n++; }
            last = d; len = 1;
        }
    }
    W->last = last; W->len = len; W->runs = n; W->hash = h;
}
static void put(const u32 *from, u32 words) {           /* to the end of the packet being filled, with its check */
    u32 to = PACKET(Q->wr) + W->used, a = W->a, b = W->b; W->used += 4 * words;
    while (words--) { u32 w = *from++; REG(to) = w; to += 4; a += w; b += a; }
    W->a = a; W->b = b;
}
static void begin(void) { W->used = 12; W->a = W->b = 0; for (u32 l = 1; l < 3; l++) { const u32 *w = (const u32 *)WINDOW(l); put(w, 1); put(w + 5, 4); } }
static void finish(void) {                              /* it goes to the queue */
    u32 p = PACKET(Q->wr), n = W->used;
    REG(p) = 0x4E524353; REG(p + 4) = n | (Q->wr & 255) << 16; REG(p + 8) = W->a ^ W->b; Q->size[Q->wr % 3] = n;
    __asm__ volatile("dsb"); Q->wr++; W->used = W->since = 0;
}
static void forget(u32 number, u32 all) { if (all) W->fill = 0; for (u32 l = 0; l < 3; l++) for (u32 g = 0; g < GROUPS; g++) if (all || W->sent[l][g] == number) W->seen[l][g] = 0; }
static void start(void) { W->row = W->runs = W->len = W->last = 0; W->hash = 1; W->from = W->l ? SHOWN(W->l) : 0x600BB800; }
static void choose(void) {                              /* first everything once; then two groups of each of the layers that move, then one more of the top, where the frequency and the meter are, or of the background */
    if (W->fill < 3 * GROUPS) { W->l = W->fill / GROUPS; W->g = W->fill++ % GROUPS; start(); return; }
    u32 s = W->step++, k = s % 5, t = s / 5; if (s == 149) { W->step = 0; W->round++; W->seen[W->round % 3][W->round / 3 % GROUPS] = 0; }         /* and one is sent again, changed or not */
    if (k < 4) { W->l = 1 + (k & 1); W->g = 2 * t + (k >> 1); } else if (t & 1) { W->l = 0; W->g = (W->round * 15 + t / 2) % GROUPS; } else { W->l = 1; W->g = (W->round * 15 + t / 2) % 12; }
    start();
}
static int some_rows(void) {                            /* one row; 0: nothing to do for now */
    if (Q->wr - Q->rd >= 3) { W->done += ENOUGH; return 0; }                                    /* the PC has not read them yet */
    if (W->row == 8) choose(); else if (W->l && W->from != SHOWN(W->l)) start();                /* the other buffer is shown now: the same rows from there */
    if (W->from < 0x60000000 || W->from > 0x605048A0) { W->row = 8; return 0; }
    row(W->from + 1600 * (8 * W->g + W->row)); pack(); W->done++; if (++W->row < 8) return 1;
    u32 *seen = &W->seen[W->l][W->g], h = W->hash | 1; W->since++;
    if (*seen != h) {
        if (W->runs < MOST) { W->count[W->runs] = W->len; W->colour[W->runs] = W->last; } W->runs++;
        u32 n = W->runs, raw = n > MOST, size = 4 + (raw ? 12800 : (n + 3 & ~3u) + (2 * n + 3 & ~3u)); if (raw) n = 0;
        if (W->used + size > 0x4000) { finish(); if (Q->wr - Q->rd >= 3) { start(); return 0; } }
        if (!W->used) begin();
        u32 what = W->l | W->g << 8 | n << 16; put(&what, 1);
        if (raw) for (u32 r = 0; r < 8; r++) { row(W->from + 1600 * (8 * W->g + r)); put(W->dots, 400); }
        else { put((u32 *)W->count, (n + 3) / 4); put((u32 *)W->colour, (n + 1) / 2); }
        *seen = h; W->sent[W->l][W->g] = Q->wr;
    }
    if (W->used > 6000 || (W->used && W->since >= 20)) finish();
    return 1;
}
static void idle(void) {
    u32 look = LOOK, was = W->look; W->look = look;
    if (!(look & 1)) { W->on = 0; return; }
    if (W->on != 0x4E524353) { W->on = 0x4E524353; W->step = W->round = W->since = W->used = W->l = 0; W->row = 8; forget(0, 1); }
    if ((look ^ was) & 14) forget(0, 1); else if ((look ^ was) & 0x30) forget(look >> 6 & 255, 0);
    while (!TICK_WAITS && some_rows()) {}
}
void screen_start(void) { if (IDLE_HOOK != (u32)idle) { W->on = 0; W->look = 0; IDLE_HOOK = (u32)idle; } }         /* task */
void file_pass(void);                                   /* file.c */
int on_drawn(int ticks) {                               /* hook 5: the task that draws has finished a picture and sleeps until the next. A wake-up that comes meanwhile is kept by the kernel */
    if ((LOOK & 1) && W->done - W->seen_done < ENOUGH) ((int (*)(int))0x20150740)(1);         /* itron_dly_tsk */
    W->seen_done = W->done; file_pass(); return ((int (*)(int))0x201525F8)(ticks);                           /* itron_tslp_tsk */
}
