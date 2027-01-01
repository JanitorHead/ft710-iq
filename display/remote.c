/* The radio's screen, keys and knobs driven from the PC, over the same USB bridge the PC reads (firmware V01-08). It stands on its own: call remote()
   every 10 ms from a task and it works with a stock FPGA too.
   The SPI bridge writes one byte for each one it reads, and that wire (MOSI) reaches the CPU; Yaesu uses it in a factory test only. The receiver has 32
   bytes and stops when they are full, so every 10 ms there are 32 bytes that came together. The PC repeats the same 16-byte message all the time: one
   whole copy is always in them, at any bit. No interrupt, no DMA.
   Message, four little-endian words: "R710" | x, y << 16, bit 31 = finger down | key code, knob << 16, steps << 24 | number, check << 8.
   In the bits those leave free, 6 and 6 and 6 of them, what screen.c is asked for: word 1 at 10 and 25, word 2 at 10.
   It is a state, not an event: what is pressed stays pressed while the messages say so, and is let go 0.2 s after they stop coming. A knob turns once for
   each new number. A message counts when it has come twice in a row.
   The events go through the firmware's own functions for the USB mouse, the front keys and the knobs.
   Not accepted from the PC: TUNE, MOX, PTT and power, and FUNC on the menu line FIRMWARE UPDATE. The screen can still start a transmission by itself: a voice or CW memory. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
struct remote { u32 on, a, b, c, quiet, key, held, down, number, count, look; };
#define R ((volatile struct remote *)0x605F3100u)       /* after relay.c's state, in the same free RAM */
#define SPDR0 (*(volatile u8 *)0xE800C804)
#define SPSR0 (*(volatile u8 *)0xE800C803)              /* bit 0: overrun; it receives nothing until it is cleared */
#define SPBFDR0 (*(volatile u16 *)0xE800C822)           /* bits 5..0: bytes received */
#define SCREEN ((volatile u8 *)0x208F0B2A)              /* what MAIN wants on the screen: number of the screen; at +0x9C the selected line, at +0x11C the lines, 45 bytes each */
#define REPLY ((volatile u32 *)0x60501C20)              /* unused bytes of the block the PC reads: 3104, or 192 of a status block */
#define mouse_set_down      ((void (*)(u32, u32))0x20102348)
#define mouse_set_up        ((void (*)(void))0x2010239C)
#define mainlink_send_key   ((void (*)(u32, u32))0x20113294)
#define mainlink_renc_event ((void (*)(u8 *))0x20115B04)
static u32 check(u32 a, u32 b, u32 n) { u32 h = 0x811C9DC5u; h = (h ^ a) * 0x01000193u; h ^= h >> 15; h = (h ^ b) * 0x01000193u; h ^= h >> 15; h = (h ^ n) * 0x01000193u; return (h ^ h >> 15) & 0xFFFFFF; }
static u32 swap(u32 v) { return v >> 24 | (v >> 8 & 0xFF00) | (v & 0xFF00) << 8 | v << 24; }
static int allowed(u32 k) {                             /* 0x303 NB .. 0x312 DSP; 0x300 power, 0x301 TUNE, 0x302 MOX and 0x340 PTT are not in it */
    if (k < 0x303 || k > 0x312) return 0;
    if (k != 0x30F || SCREEN[0] != 0x40) return 1;
    volatile u8 *l = SCREEN + 0x11C + 45u * (SCREEN[0x9C] & 15); return !(l[0] == 'F' && l[1] == 'I' && l[2] == 'R' && l[3] == 'M');
}
static void apply(u32 a, u32 b, u32 n) {
    u32 k = b & 0x3FF, x = a & 0x3FF, y = a >> 16 & 0x1FF; u8 id = b >> 16 & 255, e[8] = { id, b >> 24, 0, 0, 0 };
    R->look = (a >> 10 & 63) | (a >> 25 & 63) << 6 | (b >> 10 & 63) << 12;
    if (a >> 31 && x < 800 && y < 480) { mouse_set_down(x, y); R->down = 1; } else if (R->down) { mouse_set_up(); R->down = 0; }
    if (k != R->key) {
        if (R->key) mainlink_send_key(R->key, 0);
        k = allowed(k) ? k : 0; R->key = k; R->held = 0; if (k) mainlink_send_key(k, 1);
    } else if (k && ++R->held == 100) mainlink_send_key(k, 2);                                  /* a second: the long press */
    if (n != R->number) { R->number = n; if (id >= 1 && id <= 3 && e[1]) mainlink_renc_event(e); }
}
int file_busy(void);                                    /* file.c */
void remote(void) {
    u32 w[8], v = 0;
    if (R->on != 0x30313752) { for (u32 i = 1; i < sizeof(struct remote) / 4; i++) ((volatile u32 *)R)[i] = 0; R->quiet = 99; R->on = 0x30313752; }
    REPLY[0] = 0x34304352; REPLY[1] = R->count;                                                 /* "RC04": this module is here, with screen.c and file.c (RC02 and RC03: with the first screen.c, which no viewer reads any more; RC01: without both); messages accepted */
    if (file_busy()) return;                            /* what comes now is a file */
    if ((SPBFDR0 & 63) >= 32) {
        for (u32 i = 0; i < 8; i++) { u32 t = 0; for (u32 j = 0; j < 4; j++) t = t << 8 | SPDR0; w[i] = t; }
        u8 s = SPSR0; if (s & 1) SPSR0 = s & ~1;
        for (u32 i = 0; i <= 128; i++) {
            u32 q = i >> 5, r = i & 31;
#define AT(k) swap(r ? w[q + k] << r | w[q + k + 1] >> (32 - r) : w[q + k])
            if (AT(0) != 0x30313752) continue;
            u32 a = AT(1), b = AT(2), c = AT(3); if (c >> 8 != check(a, b, c & 255)) continue;
            v = a == R->a && b == R->b && c == R->c; R->a = a; R->b = b; R->c = c;
            if (v) { if (R->quiet > 20) R->number = c & 255; R->quiet = 0; R->count++; apply(a, b, c & 255); }
            break;
        }
    }
    if (!v && R->quiet < 99 && ++R->quiet == 21) apply(0, 0, R->number);
}
