/* The radio's own screen, sent to the PC over the USB bridge it reads (firmware V01-08): 800 x 480 dots, RGB565, in three layers that the PC puts together:
   1 background, 2 scope, meter and frequency, 3 menus and popups. The last two have two buffers each, and the firmware says which one is being shown.
   The link carries one layer per second at most, so a row goes only when it changes, and then in the cheapest way. Most rows that change are the waterfall's, which
   only moves down, or go back to what they were: for those, an order to copy a block of rows, from the two last contents the PC has of each row. The others go as
   what differs from the row before in the same packet (a trace with its area filled is the same nearly everywhere) and from what this row was.
   To look at a row is slow too, as that RAM has no cache: of eight rows that have been still only one is looked at, another each time; the same in the waterfall, and
   when it moves, one of each eight says whether the other seven have moved with it. What that misses is seen a few pictures later.
   All the work is done in the kernel's idle hook, which the firmware leaves empty: no task or interrupt waits for it. With the scope moving fast the radio may
   have no time to spare at all, so while the PC looks, and only then, the task that draws rests for a tick after a picture (hook 5), or two.
   The interrupt of the link only takes the packets that are ready.
   A packet, in words: "SCR2" | bytes in all, number << 16 | check of what follows | rows looked at so far, ticks << 16 | the two windows, 10 words | records, until the end.
   A row: layer - 1, row << 2, new colours << 11, tokens << 21 | the new colours, 16 bits each, filled up to a word | tokens, a byte each, and after them which
   colours, 2 bits each from the lowest of a byte, filled up to a word. Which colour: 0 the last one of this packet, 1 the one before, 2 the one before that, 3 a new one;
   the one chosen is the last one then. They start as black. In a trace nine of each ten are one of those three.
   A token: 6 bits for how many dots (0..47: 1..48; 48..63: 50, 100 .. 800) and above them 0: as in the row before in this packet (black in the first), 1: all of one
   colour (a long run is several tokens, each with its colour), 2: a colour each, 3: as they were in this row until now. For that last one the scope's layer is
   remembered in tiles of 80 dots: the needle of the meter moves and the figures next to it do not go again.
   A block: 3, first row << 2, layer - 1 << 11, which << 13, how far << 14, rows - 1 << 20 | sum of the numbers of the rows. One after another, each row takes what
   the one that far above it is now (which 0) or was before its last change (which 1). The number of a row is that of row(): the PC makes the same sum to check.
   The PC says with remote.c's messages that it wants the screen, and since which packet it has missed something: what went from that one on is forgotten. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define LOOK REG(0x605F3128)                            /* remote.c. Bit 0: wanted; 3..1: another number, everything again; 5..4: another number, from packet 13..6 on again; 14: a file is coming, see file.c */
#define TICKS REG(0x208003C8)                           /* the kernel's clock, 10 ms */
#define TICK_WAITS (*(volatile u8 *)0x208003DD)         /* the idle loop has to attend to it */
#define IDLE_HOOK REG(0x208003B0)
#define SHOWN(l) REG(0x208F4D40 + 16 * (l))             /* what the firmware last gave the video controller for layers 1 and 2 (from 0) */
#define WINDOW(l) (0x209080E4u + 0x24 * ((l) + 3))      /* their alpha windows: there black is black, not transparent */
#define ROWS 480u
#define GROUPS 60u                                      /* of 8 rows: looked at or not together */
#define DOTS 800u
#define STILL 8u                                        /* times looked at without a change: from then on, only one row, and not always */
#define TILE 80u
#define TILES (DOTS / TILE)
#define TILED 304u                                      /* rows of layer 1 remembered in tiles: below is the waterfall, that changes whole or not at all */
#define FAR 48u                                         /* rows a waterfall can have moved since the last time: with the I/Q on there may be half a second between two */
struct queue { u32 wr, rd, sending, size[3]; };
#define Q ((volatile struct queue *)0x605F3200u)        /* shared with the interrupt; relay.c clears it at boot */
#define PACKET(n) (0x605F4000u + 0x4000u * ((n) % 3))   /* uncached, up to the end of that block */
struct work { u32 look, on, block, block_sum, done, ends, seen_ends, pass, at, row, whole, open, last[3], front, since, used, a, b, windows, seen[3][ROWS], old[3][ROWS]; u8 still[3 * GROUPS]; u32 tile[TILES]; u16 *dots, *above, buf[2][DOTS + 4]; };
#define W ((struct work *)0x2043C000u)                  /* cached; the boot copies flash up to here, but no image reaches it */
struct more { u8 sent[3][ROWS]; u8 tokens[DOTS + DOTS / 4 + 4], which[DOTS / 4]; };
#define M ((struct more *)0x207F3400u)                  /* cached too: the other name of 0x605F3400, which nobody uses under either */
#define TILE_OF(y) ((u32 *)0x207EE480u + TILES * (y))   /* and too: after the 32 slots of relay.c's ring, up to its state */
_Static_assert(0x207EE480u + 4 * TILES * TILED <= 0x207F3000u, "no room"); _Static_assert(sizeof(struct work) <= 0x4000 && sizeof(struct more) <= 0xC00, "no room");

u32 screen_next(u32 *n) {                               /* interrupt: the packet sent is free now; the next one, if there is */
    if (Q->sending) { Q->sending = 0; Q->rd++; }
    u32 r = Q->rd; if (r == Q->wr) return 0;
    Q->sending = 1; *n = Q->size[r % 3]; return PACKET(r);
}
static u32 row(u32 from) {                              /* 1,600 bytes from uncached RAM to dots[], eight words at a time, and the number of those contents, never 0; and of each tile. Two chains, so that the multiplier is not waited for, mixed after each eight */
    u32 *to = (u32 *)W->dots, h = 1;
    for (u32 k = 0; k < TILES; k++) {
        u32 *end = to + TILE / 2, a = 1, b = 2;
        __asm__ volatile("1: ldmia %0!, {r3-r10}\n stmia %1!, {r3-r10}\n mla %2, %2, %5, r3\n mla %3, %3, %5, r4\n mla %2, %2, %5, r5\n mla %3, %3, %5, r6\n mla %2, %2, %5, r7\n mla %3, %3, %5, r8\n mla %2, %2, %5, r9\n mla %3, %3, %5, r10\n"
            " ldr r3, %4\n cmp %1, r3\n eor %2, %2, %3, ror #15\n add %3, %3, %2, ror #17\n bne 1b" : "+r"(from), "+r"(to), "+&r"(a), "+&r"(b) : "m"(end), "r"(0x9E3779B1) : "r3", "r4", "r5", "r6", "r7", "r8", "r9", "r10", "memory", "cc");
        W->tile[k] = a = (a ^ a >> 15) * 0x85EBCA77 + b; h = ((h ^ h >> 15) * 0x9E3779B1) ^ a;
    }
    return (h ^ h >> 16) | 1;
}
static void put(const u32 *from, u32 words) {           /* to the end of the packet being filled, with its check */
    u32 to = PACKET(Q->wr) + W->used, a = W->a, b = W->b; W->used += 4 * words;
    while (words--) { u32 w = *from++; REG(to) = w; to += 4; a += w; b += a; }
    W->a = a; W->b = b;
}
static u32 windows(void) { u32 h = 1; for (u32 l = 1; l < 3; l++) { const u32 *w = (const u32 *)WINDOW(l); h = h * 31 + w[0]; for (u32 k = 5; k < 9; k++) h = h * 31 + w[k]; } return h; }
static void begin(void) {
    u32 s = (W->done & 0xFFFF) | TICKS << 16; W->used = 12; W->a = W->b = 0; W->windows = windows(); put(&s, 1); for (u32 l = 1; l < 3; l++) { const u32 *w = (const u32 *)WINDOW(l); put(w, 1); put(w + 5, 4); }
    for (u32 i = 0; i < DOTS / 2; i++) ((u32 *)W->above)[i] = 0;
    W->last[0] = W->last[1] = W->last[2] = 0;
}
static void flush(void) { if (W->block) { u32 b[2] = { W->block, W->block_sum }; W->block = 0; put(b, 2); } }       /* the block that was growing */
static void finish(void) {                              /* it goes to the queue */
    flush();
    u32 p = PACKET(Q->wr), n = W->used;
    REG(p) = 0x32524353; REG(p + 4) = n | (Q->wr & 255) << 16; REG(p + 8) = W->a ^ W->b; Q->size[Q->wr % 3] = n;
    __asm__ volatile("dsb"); Q->wr++; W->used = 0;
}
static int full(void) { return Q->wr - Q->rd >= 2; }    /* one on its way and one waiting: more would only be older when they arrive */
static void forget(u32 back) {                          /* what went in the last packets, this many and the one being filled; 256: everything */
    for (u32 l = 0; l < 3; l++) for (u32 y = 0; y < ROWS; y++) if (back > 255 || (Q->wr - M->sent[l][y] & 255) <= back) { W->seen[l][y] = W->old[l][y] = 0; W->still[l * GROUPS + y / 8] = 0; }
}
static u8 *token(u8 *t, u32 kind, u32 n) {
    while (n) if (n < 50) { u32 k = n > 48 ? 48 : n; *t++ = kind | (k - 1); n -= k; } else { u32 k = n * 1311 >> 16; *t++ = kind | (47 + k); n -= 50 * k; }
    return t;
}
static u32 equal(const u16 *d, const u16 *p, u32 j) {   /* from j on, until where are they the same? two dots at a time; they differ after the last */
    if (j & 1) { if (d[j] != p[j]) return j; j++; }
    while (*(const u32 *)(d + j) == *(const u32 *)(p + j)) j += 2;
    return j + (d[j] == p[j]);
}
static u32 run(const u16 *d, u32 v, u32 j) {            /* and until where this colour? */
    u32 w = v | v << 16; if (j & 1) { if (d[j] != v) return j; j++; }
    while (*(const u32 *)(d + j) == w) j += 2;
    return j + (d[j] == v);
}
struct colours { u16 *fresh; u32 c, m, a, b, z; };      /* new ones, how many, and how many in all; the last three */
static inline void colour(struct colours *k, u32 v) {
    u32 q = 0; if (v != k->a) { if (v == k->b) q = 1; else { if (v == k->z) q = 2; else { q = 3; k->fresh[k->c++] = v; } k->z = k->b; } k->b = k->a; k->a = v; }
    u32 s = k->m & 3, i = k->m++ >> 2; M->which[i] = s ? M->which[i] | q << 2 * s : q;
}
static void code(u32 l, u32 y, u32 as_was) {            /* the row in dots[], from above[]: there are packed its new colours, never past what is still to be compared; and dots[] is the next above[]. as_was: a bit for each tile that has not changed */
    u16 *d = W->dots, *p = W->above; u8 *t = M->tokens; u32 i = 0, e = d[DOTS - 1]; struct colours K = { p, 0, 0, W->last[0], W->last[1], W->last[2] }; d[DOTS] = ~e; d[DOTS + 1] = e; p[DOTS] = e; p[DOTS + 1] = ~e;
    for (u32 k = 0; k < TILES;) {
        u32 was = as_was >> k & 1, end; do k++; while (k < TILES && (as_was >> k & 1) == was); end = k * TILE;
        if (was) { t = token(t, 0xC0, end - i); i = end; }
        while (i < end) {
            u32 j, v = d[i];
            if (v == p[i]) { j = equal(d, p, i + 1); if (j > end) j = end; t = token(t, 0, j - i); i = j; continue; }
            if (v == d[i + 1] && v == d[i + 2]) { u8 *first = t; j = run(d, v, i + 3); if (j > end) j = end; t = token(t, 0x40, j - i); while (first++ < t) colour(&K, v); i = j; continue; }
            j = i; do j++; while (j < end && !(d[j] == p[j] && (j + 1 == DOTS || d[j + 1] == p[j + 1])) && !(d[j] == d[j + 1] && d[j] == d[j + 2]));
            t = token(t, 0x80, j - i); while (i < j) colour(&K, d[i++]);
        }
    }
    u32 c = K.c, n = t - M->tokens, head = l | y << 2 | c << 11 | n << 21; for (u32 k = 0; k < (K.m + 3) / 4; k++) M->tokens[n++] = M->which[k];
    while (n & 3) M->tokens[n++] = 0; if (c & 1) p[c] = 0;
    W->last[0] = K.a; W->last[1] = K.b; W->last[2] = K.z;
    flush(); put(&head, 1); put((u32 *)p, (c + 1) / 2); put((u32 *)M->tokens, n / 4); W->above = d; W->dots = p;
}
static u32 tiles(u32 l, u32 y) {                        /* which are as they were; and they are remembered */
    if (l != 1 || y >= TILED) return 0;
    u32 *was = TILE_OF(y), same = 0; for (u32 k = 0; k < TILES; k++) { if (was[k] == W->tile[k]) same |= 1 << k; was[k] = W->tile[k]; }
    return W->seen[l][y] ? same : 0;
}
static int known(u32 l, u32 y, u32 h) {                 /* does the PC have it, here or a few rows above? Then it is part of a block */
    const u32 *s = W->seen[l], *o = W->old[l]; u32 b = W->block, k = b >> 14 & 63, which = b >> 13 & 1;
    if (b && (b >> 11 & 3) == l && (b >> 2 & 511) + (b >> 20) + 1 == y && (which ? o : s)[y - k] == h) { W->block = b + (1 << 20); W->block_sum += h; return 1; }
    if (o[y] == h) { k = 0; which = 1; goto new; }
    for (k = 1; k <= FAR && k <= y; k++) { if (o[y - k] == h) { which = 1; goto new; } if (s[y - k] == h) { which = 0; goto new; } }
    return 0;
new:
    flush(); W->block = 3 | y << 2 | l << 11 | which << 13 | k << 14; W->block_sum = h; return 1;
}
static void news(u32 l, u32 y, u32 h) { W->old[l][y] = W->seen[l][y]; W->seen[l][y] = h; M->sent[l][y] = Q->wr; W->open = 1; }
static void follow(u32 y) {                             /* the waterfall: its row y has just joined a block of rows that have moved; then so have the others of its group */
    u32 b = W->block, k = b >> 14 & 63; if ((b & 3) != 3 || (b >> 2 & 511) + (b >> 20) != y || b >> 20 < 4 || !k) return;
    while (W->row < 7) { u32 h = (b >> 13 & 1 ? W->old : W->seen)[1][++y - k]; if (!h) return; W->block += 1 << 20; W->block_sum += h; news(1, y, h); W->row++; }
}
static int some_rows(void) {                            /* one row; 0: nothing to do for now */
    static const u8 order[3] = { 1, 2, 0 }, shift[3] = { 3, 1, 1 }; if (full()) return 0;
    if (W->at >= 3 * GROUPS) {                          /* again from the top, if there is another picture */
        if (SHOWN(1) == W->front && TICKS - W->since < 2) return 0;
        W->front = SHOWN(1); W->since = TICKS; W->at = W->row = W->whole = W->open = 0; W->pass++;
        if (!(W->pass & 15)) { u32 g = (W->pass >> 4) % (3 * GROUPS); for (u32 y = 0; y < 8; y++) W->seen[g / GROUPS][g % GROUPS * 8 + y] = W->old[g / GROUPS][g % GROUPS * 8 + y] = 0; W->still[g] = 0; }       /* one is sent again, changed or not */
    }
    u32 l = order[W->at / GROUPS], g = W->at % GROUPS, k = l * GROUPS + g, still = W->still[k] >= STILL, fall = l == 1 && 8 * g >= TILED;
    u32 from = l ? SHOWN(l) : 0x600BB800, y = 8 * g + W->row; if (from < 0x60000000 || from > 0x605048A0) goto next;
    if (!W->whole) {
        if (still && (k + W->pass & (1 << shift[l]) - 1)) goto next;
        if (still || fall) {                            /* one row, another each time */
            y = 8 * g + ((still ? W->pass >> shift[l] : W->pass) & 7); W->done++;
            if (row(from + 1600 * y) == W->seen[l][y]) { if (!still) W->still[k]++; goto next; }
        }
        W->whole = 1; W->open = 0; return 1;
    }
    u32 h = row(from + 1600 * y); W->done++;
    if (W->seen[l][y] != h) {
        if (W->used > 0x4000 - 2640) { finish(); if (full()) return 0; }
        if (!W->used) begin();
        u32 as_was = tiles(l, y), part = known(l, y, h); if (!part) code(l, y, as_was);
        news(l, y, h); if (part && fall) follow(y);
    }
    if (++W->row < 8) return 1;
    if (W->open) { if (l != 1 && still) for (u32 i = 0; i < GROUPS; i++) W->still[l * GROUPS + i] = 0; W->still[k] = 0; }        /* a menu opens: look at all of it */
    else if (!still) W->still[k]++;
next:
    W->row = W->whole = 0;
    if (++W->at < 3 * GROUPS) return 1;
    W->ends++;
    if (!W->used && W->windows != windows()) begin();
    if (W->used) finish();
    return 1;
}
static void idle(void) {
    u32 look = LOOK, was = W->look; W->look = look;
    if (!(look & 1)) { W->on = 0; return; }
    if (W->on != 0x32524353) { W->on = 0x32524353; W->pass = W->row = W->whole = W->used = W->block = W->since = W->front = W->windows = 0; W->at = 3 * GROUPS; W->dots = W->buf[0]; W->above = W->buf[1]; forget(256); }
    if ((look ^ was) & 14) forget(256); else if ((look ^ was) & 0x30) forget(Q->wr - (look >> 6) & 255);
    while (!TICK_WAITS && some_rows()) {}
}
void screen_start(void) { if (IDLE_HOOK != (u32)idle) { W->on = 0; W->look = 0; IDLE_HOOK = (u32)idle; } }         /* task */
void file_pass(void);                                   /* file.c */
static int behind(void) { return !full() && (W->at < 3 * GROUPS || SHOWN(1) != W->front); }      /* is there something left to look at in this picture? */
int on_drawn(int ticks) {                               /* hook 5: the task that draws has finished a picture and sleeps until the next. A wake-up that comes meanwhile is kept by the kernel */
    /* One tick is enough with the scope moving, which takes some 7 ms. But a tick can end at once: if nothing was finished since the last picture, another. Without this the
       screen stopped nearly (01-98), and with always as many as it took the radio's own one was a quarter slower */
    if ((LOOK & 1) && behind()) { ((int (*)(int))0x20150740)(1); if (behind() && W->ends == W->seen_ends) ((int (*)(int))0x20150740)(1); }         /* itron_dly_tsk */
    W->seen_ends = W->ends;
    file_pass(); return ((int (*)(int))0x201525F8)(ticks);                                       /* itron_tslp_tsk */
}
