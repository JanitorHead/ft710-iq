/* A file from the PC to the SD card, over the same USB bridge (firmware V01-08): update files without taking the card out. It only puts them there: to install
   one, FIRMWARE UPDATE has to be chosen on the radio as always, and its own updater checks the file again.
   Asked for with bit 14 of remote.c's LOOK. While it lasts, what the PC sends is not 16-byte messages but the same frame over and over, and a DMA (channel 10,
   which Yaesu uses for this in its factory test only) keeps a bit more than two frames of it: one whole copy is always in them, at any bit. When the radio has
   dealt with a frame it says its number, and the PC goes on to the next. All of it is done by the task that draws (hook 5), as Yaesu's screen shots are.
   A frame, little-endian words: "FILE" | command, number << 8, bytes of data << 16 | argument | two sums of the two words before and of the data | 16,384 bytes.
   Only names FT-710_*.SFL, only in I:\FT-710. The whole file is read back from the card at the end, and removed if it is not what the PC says it sent, or if the
   PC goes silent for 5 s. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define REG(a) (*(volatile u32 *)(a))
#define LOOK REG(0x605F3128)
#define TICKS REG(0x208003C8)
#define REPLY ((volatile u32 *)0x60501C28)              /* after remote.c's: number done, error << 8, mode << 16 | bytes written or checked */
#define BUF 0x605F4000u                                 /* screen.c's packets: it rests meanwhile */
#define DATA 16384u
#define FRAME (DATA + 20)
#define KEPT (2 * FRAME + 64)
#define LEFT REG(0xE82004A0)                            /* bytes that DMA 10 still waits for */
#define SPSR0 (*(volatile u8 *)0xE800C803)
#define SPBFDR0 (*(volatile u16 *)0xE800C822)
#define gic_disable_irq     ((void (*)(u32))0x201177A0)
#define dmac10_rspi_rx_setup ((void (*)(int, u32, u32, u32))0x20137B04)
#define dmac10_stop         ((void (*)(void))0x20137E54)
#define fs_fopen            ((u32 (*)(const char *, const char *))0x20141ABC)
#define fs_fread            ((u32 (*)(u32, u32, u32, u32))0x20142A58)
#define fs_fwrite           ((u32 (*)(u32, u32, u32, u32))0x2014367C)
#define fs_fclose           ((int (*)(u32))0x20141FF0)
#define fs_remove           ((int (*)(const char *))0x20143B20)
#define sd_present          ((int (*)(void))0x20103BA0)
#define sd_ready            ((int (*)(void))0x20103BB0)
enum { OFF, REST, LISTEN, CHECK };
enum { OPEN = 1, WRITE, CLOSE, REMOVE, LEAVE };
enum { NAME = 1, CARD, ORDER, FULL, DIFFERENT, SILENT };  /* errors */
struct file { u32 mode, done, error, at, size, a, b, want_a, want_b, handle, since, number, what, arg; char path[64]; };
#define F ((struct file *)0x605F3300u)                  /* uncached; relay.c clears it at boot */
static u32 swap(u32 v) { return v >> 24 | (v >> 8 & 0xFF00) | (v & 0xFF00) << 8 | v << 24; }
int file_busy(void) { return *(volatile u32 *)&F->mode != OFF; }                                /* remote.c leaves the receiver alone */
static void tell(void) { REPLY[1] = F->at; REPLY[0] = F->done | F->error << 8 | F->mode << 16; }
static void drop(u32 error) { if (F->handle) { fs_fclose(F->handle); F->handle = 0; fs_remove(F->path); } F->error = error; }
static void leave(void) { dmac10_stop(); if (F->handle) drop(SILENT); LOOK = 0; F->mode = OFF; tell(); }
static void listen(void) {
    F->mode = LISTEN; dmac10_rspi_rx_setup(1, 0xE800C804, BUF, KEPT); gic_disable_irq(0x33);     /* looked at, no interrupt */
    for (u32 i = 0; i < 10000 && (SPBFDR0 & 63) > 8; i++) {}                                    /* the DMA empties what had been left there; then the receiver, stopped by the overrun, goes on */
    u8 s = SPSR0; if (s & 1) SPSR0 = s & ~1;
}
static u32 at(u32 q, u32 r) { u32 v = swap(REG(BUF + 4 * q)); return swap(r ? v << r | swap(REG(BUF + 4 * q + 4)) >> (32 - r) : v); }
static int frame(void) {                                /* a good copy: its data to the start of the buffer */
    for (u32 q = 0; q < FRAME / 4 + 15; q++) {
        u32 v = swap(REG(BUF + 4 * q)), next = swap(REG(BUF + 4 * q + 4));
        for (u32 r = 0; r < 32; r++) {
            if ((r ? v << r | next >> (32 - r) : v) != 0x46494C45) continue;
            u32 w = at(q + 1, r), arg = at(q + 2, r), a = w, b = w; a += arg; b += a;
            for (u32 k = 0; k < DATA / 4; k++) { a += at(q + 5 + k, r); b += a; }
            if (a != at(q + 3, r) || b != at(q + 4, r) || w >> 16 > DATA) continue;
            for (u32 k = 0; k < DATA / 4; k++) REG(BUF + 4 * k) = at(q + 5 + k, r);
            F->what = w; F->arg = arg; return 1;
        }
    }
    return 0;
}
static int name(void) {                                 /* the one in the data, if it is allowed, to F->path */
    static const char dir[] = "I:\\FT-710\\", head[] = "FT-710_", tail[] = ".SFL"; const volatile u8 *d = (const volatile u8 *)BUF; u32 n = 0, i;
    while (n < 40 && d[n]) { u8 c = d[n]; if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.')) return 0; n++; }
    if (n >= 40 || n < 12) return 0;
    for (i = 0; i < 7; i++) if (d[i] != head[i]) return 0;
    for (i = 0; i < 4; i++) if (d[n - 4 + i] != tail[i]) return 0;
    for (i = 0; i < 10; i++) F->path[i] = dir[i];
    for (i = 0; i <= n; i++) F->path[10 + i] = d[i];
    return 1;
}
static void obey(void) {
    u32 command = F->what & 255, number = F->what >> 8 & 255, len = F->what >> 16;
    if (number == F->done) return;                      /* the PC had not seen the answer yet */
    if (command == LEAVE) { F->done = number; leave(); return; }
    if (command == OPEN || command == REMOVE) {
        drop(0); F->at = 0; F->size = F->arg;
        if (!name()) F->error = NAME; else if (!sd_present() || !sd_ready()) F->error = CARD;
        else if (command == REMOVE) { if (fs_remove(F->path) < 0) F->error = CARD; } else if (!(F->handle = fs_fopen(F->path, "w"))) F->error = CARD;
    } else if (command == WRITE) {
        if (!F->handle || F->arg != F->at || !len || len > F->size - F->at) drop(ORDER);
        else if (fs_fwrite(BUF, 1, len, F->handle) != len) drop(FULL); else F->at += len;
    } else if (command == CLOSE) {
        if (!F->handle || F->at != F->size) drop(ORDER);
        else {
            int bad = fs_fclose(F->handle) < 0; F->handle = 0; F->want_a = REG(BUF); F->want_b = REG(BUF + 4); F->a = F->b = 0; F->number = number;
            if (bad || !(F->handle = fs_fopen(F->path, "r"))) { fs_remove(F->path); F->error = CARD; } else { F->at = 0; F->mode = CHECK; return; }          /* the number is said when it is checked */
        }
    } else F->error = ORDER;
    F->done = number;
}
static void check(void) {                               /* 64 KB of the file each time */
    F->since = TICKS;
    for (u32 i = 0; i < 4 && F->at < F->size; i++) {
        u32 n = F->size - F->at, a = F->a, b = F->b; if (n > DATA) n = DATA;
        REG(BUF + (n - 1 & ~3u)) = 0; if (fs_fread(BUF, 1, n, F->handle) != n) { F->want_a = ~a; F->size = F->at; break; }
        F->at += n; for (u32 p = BUF; p < BUF + n; p += 4) { a += REG(p); b += a; } F->a = a; F->b = b;
    }
    if (F->at < F->size) return;
    if (F->a != F->want_a || F->b != F->want_b) drop(DIFFERENT); else { fs_fclose(F->handle); F->handle = 0; }
    F->done = F->number; F->mode = REST;
}
void file_pass(void) {                                  /* hook 5, after each picture */
    if (F->mode == OFF) { if (!(LOOK & 0x4000)) return; F->done = F->error = F->at = 0; F->since = TICKS; listen(); }
    else if (F->mode == CHECK) check();
    else if (F->mode == REST) listen();                 /* one picture later: by now the PC sends the next frame */
    else if (!LEFT) { F->mode = REST; if (frame()) { F->since = TICKS; obey(); } else listen(); }
    if (F->mode != OFF && TICKS - F->since > 500) leave();
    tell();
}
