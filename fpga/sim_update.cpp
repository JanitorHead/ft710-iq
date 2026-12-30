// Can this image still rewrite its own configuration flash? Plays MAIN (UART5), the DISPLAY (4 KiB blocks on the scope pins, SDR_UPDATE low)
// and the SPI flash, and runs Yaesu's update sequence (display/update.md section 8) for some blocks of a given file.
//   Vft710_sdr OUT.log FILE.bin cold|warm "block block ..."      warm: the image first runs as in normal use, then SDR_UPDATE falls
//   Vft710_sdr OUT.log FILE.bin peek "hexaddress ..."            normal use, SDR_UPDATE high: only command 5 (CRC-16 of 4 KiB of flash), first without the unlock
// env V10=1: pin V10 (it restarts the internal reset when it rises) low for 5,000 clocks and high from then on; HALF: clocks per half SPI bit
#include "Vft710_sdr.h"
#include "verilated.h"
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <sstream>
#include <string>
#include <vector>
static Vft710_sdr* top = new Vft710_sdr;
#include "probe_ports.h"
typedef unsigned char u8; static uint64_t clk = 0; static FILE* lg; static int r15 = 1, tick_err = 0, v10 = 0, half = 31;
static void say(const char* f, ...) { va_list a; va_start(a, f); fprintf(lg, "%10llu ", (unsigned long long)clk); vfprintf(lg, f, a); fputc('\n', lg); fflush(lg); va_end(a); }
// ---- flash: W25Q-like. Counts what it is told; a write without WREN or while busy is an error, as in the real chip
static std::vector<u8> mem(1 << 24); static std::map<int, long> ops; static uint64_t busy = 0; static bool wel = false; static std::map<int, int> erased; static long programmed = 0;
static void fl_end(std::vector<u8>& in, long nbits) {
    if (in.empty()) return;
    int c = in[0]; ops[c]++; int ad = in.size() >= 4 ? in[1] << 16 | in[2] << 8 | in[3] : -1; bool wr = c == 0x02 || c == 0x20 || c == 0x52 || c == 0xD8 || c == 0xC7 || c == 0x60 || c == 0x01 || c == 0x32 || c == 0x31 || c == 0x11;
    if (wr) { if (!wel) { say("FLASH ERROR: %02X at %06X without write enable", c, ad); tick_err++; } if (clk < busy) { say("FLASH ERROR: %02X at %06X while busy", c, ad); tick_err++; } }
    if (c == 6) wel = true; else if (c == 4) wel = false;
    else if ((c == 0x20 || c == 0x52 || c == 0xD8) && wel) { int n = c == 0x20 ? 4096 : c == 0x52 ? 32768 : 65536, b = ad & ~(n - 1); memset(&mem[b], 255, n); erased[b] = n; busy = clk + 40000; wel = false; say("erase %02X %06X (%d KiB)", c, b, n >> 10); }
    else if (c == 0x02 && wel) { int p = ad & ~255; for (size_t i = 4; i < in.size(); i++) { mem[p | ((ad + i - 4) & 255)] &= in[i]; programmed++; } busy = clk + 6000; wel = false; }
    else if (wr) { say("FLASH ERROR: unexpected write command %02X", c); tick_err++; }
}
static void flash() {
    static int pcs = 1, psck = 0; static std::vector<u8> in; static long n; static int sh; static u8 out; int cs = top->flash_cs_n, w = PROBE_WORD(2), sck = w >> 9 & 1, d0 = w >> 6 & 1;
    if (pcs && !cs) { in.clear(); n = 0; sh = 0; }
    if (!cs) {
        if (sck && !psck) { sh = sh << 1 | d0; n++; if (n % 8 == 0) { if (in.size() < 300) in.push_back(sh & 255); } }
        if (!sck && psck && n % 8 == 0 && !in.empty()) {          // next output byte
            int c = in[0]; long k = n / 8; out = 255; int ad = in.size() >= 4 ? in[1] << 16 | in[2] << 8 | in[3] : 0;
            if (c == 5) out = (clk < busy ? 1 : 0) | (wel ? 2 : 0); else if (c == 0x35 || c == 0x15) out = c == 0x35 ? 2 : 0;
            else if (c == 0x9F) out = k == 1 ? 0xEF : k == 2 ? 0x40 : 0x18; else if (c == 0x03 && k >= 4) out = mem[(ad + k - 4) & 0xFFFFFF]; else if (c == 0x0B && k >= 5) out = mem[(ad + k - 5) & 0xFFFFFF];
        }
        if (!sck && psck) {
            if (in.size() >= 4 && in[0] == 0x6B) {                // quad read: 8 dummy clocks, then 4 bits per clock on D3..D0
                long k = n - 40; if (k >= 0) { u8 v = mem[((in[1] << 16 | in[2] << 8 | in[3]) + k / 2) & 0xFFFFFF]; v = k & 1 ? v & 15 : v >> 4; top->flash_d0 = v & 1; top->flash_d1 = v >> 1 & 1; top->flash_d2 = v >> 2 & 1; top->flash_d3 = v >> 3 & 1; }
            } else top->flash_d1 = out >> (7 - n % 8) & 1;
        }
    }
    if (!pcs && cs) fl_end(in, n);
    pcs = cs; psck = sck;
}
// ---- clock, UART, scope pins as SPI input
static std::deque<int> bits; static double nextb = 60000; static int level = 1; static std::string rxs; static uint64_t rxlast = 0;
static void uart_in() {
    static int st = 0; static double t; static int v; int b = top->uart_b_tx;
    if (!st) { if (!b) { st = 1; t = clk + 1.5 * 125e6 / 115200; v = 0; } }
    else if (clk >= t) { if (st <= 8) { v |= b << (st - 1); st++; t += 125e6 / 115200; } else { rxs += (char)v; rxlast = clk; st = 0; } }
}
static void tick() {
    clk++; if (!bits.empty() && clk >= nextb) { level = bits.front(); bits.pop_front(); nextb += 125e6 / 115200.0; }
    top->uart_b_rx = level; top->io_R15 = r15; top->io_P15 = 1; top->io_V10 = v10 && clk > 5000; int u = (int)lround(500 * sin(clk * .7)) & 0x3FFF;
    top->io_H1_p = top->io_B1_p = u >> 1 & 1; top->io_H2_p = top->io_B3_p = u >> 3 & 1;
    top->adc_clk_p = 0; top->adc_clk_n = 1; top->adc_dco_p = 0; top->adc_dco_n = 1; top->eval(); flash(); uart_in();
    if (r15) { top->io_N14 = PROBE_WORD(2) >> 1 & 1; top->io_T18 = PROBE_WORD(2) >> 2 & 1; top->io_R18 = PROBE_WORD(2) >> 3 & 1; }      // it hears what it sends, as on the board
    top->adc_clk_p = 1; top->adc_clk_n = 0; top->adc_dco_p = 1; top->adc_dco_n = 0; top->eval();
}
static void run(uint64_t n) { while (n--) tick(); }
static std::string cmd(std::string f) {
    std::string g = f; unsigned s = 0; for (char c : f) s += (u8)c; char t[4]; snprintf(t, 4, "%02X", s & 255); f += t; f += '\r'; rxs.clear(); nextb = clk;
    for (u8 c : f) { bits.push_back(0); for (int i = 0; i < 8; i++) bits.push_back(c >> i & 1); bits.push_back(1); }
    while (!bits.empty()) tick();
    uint64_t t0 = clk; while (clk - t0 < 600000 && (rxs.empty() || clk - rxlast < 15000)) tick();
    return rxs;
}
static bool wr(int r, int v) { char t[16]; snprintf(t, 16, "w%04X%04X", r, v); std::string a = cmd(t); if (a.find('\x06') == a.npos && a.find(t) == a.npos) { say("no ACK to %s", t); return false; } return true; }
static int rd(int r) { char t[16]; snprintf(t, 16, "r%04X", r); std::string a = cmd(t); if (a.size() < 5 || a[0] != 'r') { say("bad reply to %s (%zu bytes)", t, a.size()); return -1; } return strtol(a.substr(1, 4).c_str(), 0, 16); }
static bool ready(const char* w) { for (int i = 0; i < 1000; i++) { int s = rd(0x32); if (s < 0) return false; int k = s >> 12; if (k == 0 || k == 8) { if (i) say("ready after %s: %04X, %d polls", w, s, i + 1); return true; } } say("never ready after %s", w); return false; }
// Verilator 5.006 ties the bidirectional pad D0 to 0, so the FPGA reads the flash back without bits 0 and 4: the CRC it must answer is of that
static unsigned crc16(const u8* p, int n) { unsigned c = 0xFFFF; while (n--) { c ^= *p++ & 0xEE; for (int i = 0; i < 8; i++) c = c & 1 ? c >> 1 ^ 0xA001 : c >> 1; } return c ^ 0xFFFF; }
static bool block(const u8* d, int idx) {
    unsigned ad = 0x240000 + idx * 0x1000; if (!wr(0x30, ad >> 16) || !wr(0x31, ad & 0xFFFF) || !wr(0x32, 3) || !ready("3") || !wr(0x32, 1)) return false;
    top->io_T18 = 0; run(300);
    for (int i = 0; i < 4096; i++) for (int b = 7; b >= 0; b--) { top->io_R18 = 1; top->io_N14 = d[i] >> b & 1; run(half); top->io_R18 = 0; run(half); }     // 31: 2 MHz, mode 1
    run(300); top->io_T18 = 1; run(300);
    if (!ready("1") || !wr(0x32, 4) || !ready("4") || !wr(0x32, 5) || !ready("5")) return false;
    int c = rd(0x33); unsigned w = crc16(d, 4096); bool same = !memcmp(&mem[ad], d, 4096); say("block %d at %06X: CRC of the FPGA %04X, expected %04X or %04X; flash %s", idx, ad, c, w, w ^ 0xFFFF, same ? "IDENTICAL" : "DIFFERENT");
    return same && (c == (int)w || c == (int)(w ^ 0xFFFF));
}
int main(int argc, char** argv) {
    v10 = getenv("V10") != 0; if (getenv("HALF")) half = atoi(getenv("HALF")); lg = fopen(argv[1], "w"); std::vector<u8> f(0x219000, 255); FILE* i = fopen(argv[2], "rb"); size_t n = fread(f.data(), 1, f.size(), i); fclose(i); bool peek = !strcmp(argv[3], "peek"), fast = !strcmp(argv[3], "fast"), warm = peek || fast || !strcmp(argv[3], "warm"); say("file %zu bytes", n);
    for (size_t k = 0; k < mem.size(); k++) mem[k] = (k * 7 + (k >> 8)) & 255;          // old contents: the update must erase before it writes
    std::vector<u8> before = mem; top->uart_a_rx = top->uart_b_rx = 1; top->flash_d1 = top->flash_d2 = top->flash_d3 = 1; top->io_R18 = 0; top->io_T18 = 1; r15 = warm;
    run(60000); say("version %04X", rd(0));
    if (warm) { const char* c[] = {"w0003E63D", "w0004E519", "w000A0004", "w00152000", "w00180098", "w00199680", "w002000D5", "w00219F80", "w00220032", "w00238000", "w00240317", "w00260610", "w00278044"}; for (auto x : c) cmd(x); if (fast) say("link x8: reg 2E = %04X", (wr(0x2E, 0x2001), rd(0x2E))); run(peek ? 300000 : 1500000);
        if (peek) {
            std::istringstream s(argv[4]); unsigned a; bool ok = true;
            for (int u = 0; u < 2; u++) { if (u) wr(0x37, 0xBCC5); s.clear(); s.seekg(0); while (s >> std::hex >> a) { ops.clear(); wr(0x30, a >> 16); wr(0x31, a & 0xFFFF); wr(0x32, 5); ready("5"); unsigned c = rd(0x33), w = crc16(&mem[a], 4096); ok &= c == w || c == (w ^ 0xFFFF);
                std::string o; for (auto& x : ops) { char t[32]; snprintf(t, 32, " %02X:%ld", x.first, x.second); o += t; } say("%s: 4 KiB at %06X: CRC %04X, flash has %04X or %04X; flash commands%s", u ? "unlocked" : "locked", a, c, w, w ^ 0xFFFF, o.c_str()); } }
            say("flash %s; RESULT: %s", mem == before ? "UNTOUCHED" : "CHANGED", ok ? "PEEK WORKS EVEN LOCKED" : "see above"); fclose(lg); _Exit(0);
        }
        say("scope was running; now SDR_UPDATE = 0"); r15 = 0; top->io_R18 = 0; top->io_T18 = 1; run(100000); }
    say("unlock %d, reg 2 = %04X", wr(0x37, 0xBCC5), rd(2)); bool ok = true; std::istringstream s(argv[4]); int b; std::vector<std::pair<int, int>> done;
    while (s >> b) { ok &= block(b == 0x240 ? &f[0] : &f[0x1000 + b * 0x1000], b); done.push_back({0x240000 + b * 0x1000, 4096}); }
    long stray = 0; for (size_t k = 0; k < mem.size(); k++) { bool in = false; for (auto& d : done) in |= (int)k >= d.first && (int)k < d.first + d.second; if (!in && mem[k] != before[k]) { if (!stray) say("first byte changed outside the blocks: %06zX", k); stray++; } }
    std::string o; for (auto& x : ops) { char t[32]; snprintf(t, 32, " %02X:%ld", x.first, x.second); o += t; } say("flash commands%s; bytes programmed %ld; changed outside the blocks %ld; flash errors %d", o.c_str(), programmed, stray, tick_err);
    ok &= !stray && !tick_err; say("%s", ok ? "RESULT: UPDATE WORKS" : "RESULT: FAILED"); fclose(lg); _Exit(!ok);
}
