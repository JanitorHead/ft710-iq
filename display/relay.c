/* I/Q relay for the DISPLAY CPU (firmware V01-08) and the modified FPGA (fpga/stream.v): FPGA frames of 1,700 bytes, up to 435 per second, 70 us apart -> PC.
   The serial link with MAIN needs a task to run every few bytes and its FIFO holds 0.5 ms; an overrun stops it for good and the DISPLAY then
   restarts the radio. So nothing is copied: a DMA writes the FPGA frames into a ring, another reads them from there to the PC, and the interrupts
   only move pointers.
   Hook 1 replaces "bl scope_store_frame" in sdr_rx_done_cb (0x20133120); hook 2 the final "b pclink_tx_dma_start" of pclink_tx_done_cb (0x201121A4);
   hook 3 "bl itron_dly_tsk" in the loop of task_spi_slave (0x20112300, every 10 ms tick); hook 4 the final "b dmac5_enable" of sdr_rx_done_cb (0x2013313C);
   hook 5 (screen.c) "bl itron_tslp_tsk" at the end of each picture in gui_main_loop (0x2013056C).
   While the FPGA sends its normal frames (second half = filler 0xCC, as at power-up) they only call what they replaced.
   To the PC in stream mode, in any order: groups of 4 FPGA frames as they came, and status blocks of 1,184 bytes: bytes 2912..4095 of the firmware's own
   block (status at +4, trailer FF 01 EE 01 x4 at the end) with "IQ30" and the counters diag[] at +160. After 8 groups one status block; also one whenever no group is ready. */
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
#define SLOTS 32u                       /* 74 ms at the highest speed; a multiple of 4 */
#define SLOT(n) (0x605E1000u + 1700u * ((n) % SLOTS))   /* uncached; the firmware's SD cluster map is 0x605C0C60..0x605E0C5F, nothing after it */
#define ON    0x49513330u
/* Nobody clears this RAM at boot: the task does, before it sets start.running */
struct state { u32 live, wr, rd, busy, run, trace, odd, diag[7]; };
#define S ((volatile struct state *)0x605F3000u)
enum { DROPS, OVERRUNS, CROSSED, EMPTY, ODD, FRAMES, LINK };   /* diag[]: times the PC was too slow, serial overruns cleared, interrupts crossed, nothing ready, frames of no known kind, FPGA frames, SPI errors cleared */
#define OLD 0x60501000u                 /* the firmware's transmit block, refreshed by it every 40 ms */
#define REG(a) (*(volatile u32 *)(a))
#define HALF(a) (*(volatile u16 *)(a))
#define N0DA5 REG(0xE8200144)           /* where the DMA puts the next FPGA frame */
#define SCLSR5 HALF(0xE8009824)
#define SPSR2 (*(volatile u8 *)0xE800D803)     /* bit 0: overrun, bit 2: mode fault; the channel receives nothing until they are cleared */
#define scope_store_frame   ((void (*)(u32))0x201342EC)
#define pclink_tx_dma_start ((void (*)(void))0x20112158)
#define dmac5_enable        ((void (*)(void))0x20137D84)
#define rspi_start          ((void (*)(int))0x2011F138)
#define SS_WAITING (REG(0xE8201240) & 1 << 23)  /* interrupt 535, the FPGA's select line going up, not served yet */
#define dmac9_enable        ((void (*)(void))0x20137DEC)
#define itron_dly_tsk       ((int (*)(int))0x20150740)
u32 screen_next(u32 *n); void screen_start(void); int on_drawn(int);        /* screen.c */
void on_sdr_frame(u32); void on_pc_frame(void); int on_task(int); void on_sdr_rearm(void);
/* The start of the added code: the hooks, for build.py, and whether the state below has been cleared since the radio started. That word has to be here: this is
   copied from flash at each start, while the rest of the RAM keeps what it had, also from another version, when the radio restarts after an update. */
__attribute__((section(".text.tab"), used)) struct { void *hooks[5]; volatile u32 running; } start = { { on_sdr_frame, on_pc_frame, on_task, on_sdr_rearm, on_drawn }, 0 };
static int mark(u32 p, u32 kind) { return HALF(p + 2) == 0xC3A5 && (HALF(p) & 0x0EF0) == kind; }       /* header word of the streamer: 0x0CF0 whole frame, 0x0EF0 after a trace */
static int filler(u32 p) { for (u32 e = p + 32; p != e; p += 2) if (HALF(p) != 0xCCCC) return 0; return 1; }

void on_sdr_frame(u32 b) {                      /* interrupt: the DMA has ended and the firmware re-arms it after this; the next frame starts within 70 us */
    if (!start.running) { scope_store_frame(b); return; }
    u32 w = S->wr, f = N0DA5 == SLOT(w) ? SLOT(w) : b, own = mark(f, 0x0CF0), trace = !own && mark(f + 850, 0x0EF0);          /* b: normal mode, or the firmware set the DMA up again */
    S->trace = 0; S->odd = 0;
    if (!own && !trace) {
        if (filler(f + 850)) { S->live = 0; if (f != b) N0DA5 = b; scope_store_frame(f); return; }
        S->diag[ODD]++; S->odd = 1;                                             /* damaged, or the DMA out of step with the frames after a lost byte */
        if (f == b) return;
    }
    S->diag[FRAMES]++;
    if (f == b) { S->live = 0; S->wr = w = (w + 3) & ~3u; S->rd = w; S->busy = 0; S->live = ON; }             /* start: this frame is not kept */
    else S->wr = ++w;
    N0DA5 = SLOT(w);
    if (trace) S->trace = f;                                                    /* for the panel, after the DMA is ready again */
}
void on_sdr_rearm(void) {                       /* interrupt: last step of the firmware's DMA callback, which has just stopped the SPI */
    dmac5_enable();
    if (!start.running || S->live != ON) return;
    /* After a byte was lost the DMA ends in the middle of a frame. Started now, the SPI would go on out of step for ever (01-91 did, in the radio);
       left stopped, as Yaesu does after every frame, the select interrupt starts it at the end of a frame and the next one comes whole. */
    if (S->odd) return;
    /* The select interrupt starts the SPI again and must come second. It is 0.2 us behind the last byte and can be served first; the SPI then stayed stopped for a whole frame. */
    if (!SS_WAITING) S->diag[CROSSED]++;
    rspi_start(2);
    if (S->trace) scope_store_frame(S->trace);
}
static void send(u32 from, u32 n) { REG(0xE8200440) = from; REG(0xE8200444) = 0xE800C804; REG(0xE8200448) = n; dmac9_enable(); }
static void send_status(void) {
    for (u32 k = 0; k < 7; k++) REG(OLD + 3076 + 4 * k) = S->diag[k];
    REG(OLD + 3072) = 0x30335149; send(OLD + 2912, 1184);
}
void on_pc_frame(void) {                        /* interrupt: the PC has read a block, the next one must be ready at once */
    if (!start.running) { pclink_tx_dma_start(); return; }
    u32 w = S->wr, r = S->rd, n, p;
    if (S->live != ON) {                                                        /* packets of the screen, if it is wanted, and a whole block of the firmware after 24,000 bytes of them or when there is none */
        S->busy = 0; p = S->run < 24000 ? screen_next(&n) : 0;
        if (p) { S->run += n; send(p, n); } else { S->run = 0; pclink_tx_dma_start(); }
        return;
    }
    if (S->busy) r += 4;
    if ((int)(w - r) > 24) { r = (w - 8) & ~3u; S->diag[DROPS]++; }             /* the PC does not read fast enough: the frame numbers tell it */
    if ((int)(w - r) >= 4 && S->run < 8) { S->rd = r; S->busy = 1; S->run++; send(SLOT(r), 6800); return; }
    S->rd = r; S->busy = 0;
    if ((int)(w - r) < 4) {                                                     /* the samples come first: the screen only when no group is ready, and in turns with the status */
        S->diag[EMPTY]++; if (S->run && (p = screen_next(&n))) { S->run = 0; send(p, n); return; }
        S->run = 1; send_status(); return;
    }
    S->run = 0; send_status();
}
void remote(void);                              /* remote.c */
int on_task(int ticks) {
    if (!start.running) { for (u32 p = (u32)S; p != 0x605F3400; p += 4) REG(p) = 0;      /* and the state of remote.c, screen.c and file.c */
        __asm__ volatile("dsb"); start.running = 1; }
    if (SCLSR5 & 1) { SCLSR5 = 0; S->diag[OVERRUNS]++; }                         /* the firmware never clears an overrun: the link with MAIN would stay dead */
    remote(); screen_start();
    u8 e = SPSR2;
    if (e & 5) { SPSR2 = e & ~5; S->diag[LINK]++; }
    return itron_dly_tsk(ticks);
}
