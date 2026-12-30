// Scope SPI check. Decodes frames as the DISPLAY does (T18 low, data sampled on the falling edge of R18) and hashes
// every other output pad on every clock, so two images can be compared. Logs the truth: each ring write (I, Q).
#include "Vft710_sdr.h"
#include "verilated.h"
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <sstream>
#include <string>
#include <vector>
#include <sys/wait.h>
#include <unistd.h>
#include "outs.h"
static Vft710_sdr* top = new Vft710_sdr;
#include "probe_ports.h"
static double phase = 0, freq = 0, amp = 0; static uint64_t clk = 0; static std::deque<int> bits; static double nextb = 60000; static int level = 1, p15 = 1;
static CData *c1[7], *c2[7];
static void frame(std::string f) {
    if (f[0] == 'z') { if (bits.empty() && clk > nextb) nextb = clk; for (int i = atoi(f.c_str() + 1); i--;) bits.push_back(1); return; }      // zN: pause of N bits
    unsigned s = 0; for (char c : f) s += (unsigned char)c; char t[4]; snprintf(t, 4, "%02X", s & 255); f += t; f += '\r';
    if (bits.empty() && clk > nextb) nextb = clk;
    for (unsigned char c : f) { bits.push_back(0); for (int i = 0; i < 8; i++) bits.push_back(c >> i & 1); bits.push_back(1); }
    for (int i = 0; i < 6; i++) bits.push_back(1);
}
static int tm[4] = {9999, 9999, 9999, 9999}; static uint64_t t0 = 0; static FILE *fo, *ft; static std::string cur; static int pr18 = 1, pt18 = 1, nb = 0, by = 0; static uint64_t h = 1469598103934665603ull;
static std::vector<std::string> fl;      // configuration-flash transactions of the FPGA: start clock, bits on the two data-out candidates at each SCK rise
static void flash_log() {
    static int pcs = 1, psck = 0; static std::string a, b; static uint64_t t0; static long n = 0;
    int cs = top->flash_cs_n, sck = PROBE_WORD(2) >> 9 & 1;
    if (pcs && !cs) { t0 = clk; a.clear(); b.clear(); n = 0; }
    if (!cs && sck && !psck) { n++; if (n <= 48) { a += '0' + (PROBE_WORD(2) >> 6 & 1); b += '0' + (PROBE_WORD(2) >> 7 & 1); } }
    if (!pcs && cs && fl.size() < 100000) { char t[400]; snprintf(t, 400, "%llu FLASH %ld %s %s", (unsigned long long)t0, n, a.c_str(), b.c_str()); fl.push_back(t); }
    pcs = cs; psck = sck;
}
static void tick() {
    clk++;
    if (!bits.empty() && clk >= nextb) { level = bits.front(); bits.pop_front(); nextb += 125e6 / 115200.0; }
    top->uart_b_rx = level; top->io_R15 = 1; top->io_P15 = p15;
    phase += freq / 125e6; phase -= floor(phase); unsigned u = (unsigned)(int)lround(amp * sin(2 * M_PI * phase)) & 0x3FFF;
    for (int k = 0; k < 7; k++) *c1[k] = *c2[k] = u >> (2 * k + 1) & 1;
    top->adc_clk_p = 0; top->adc_clk_n = 1; top->adc_dco_p = 0; top->adc_dco_n = 1; top->eval();
    flash_log();
    if (fo) {
#define B(i) ((PROBE_WORD((i) >> 5) >> ((i) & 31)) & 1)
        if (B(64)) { uint32_t I = 0, Q = 0; for (int i = 0; i < 32; i++) I |= B(i) << i, Q |= B(32 + i) << i; fprintf(ft, "%llu %d %d\n", (unsigned long long)clk, (int)I, (int)Q); }
#define X(p) h = (h ^ top->p) * 1099511628211ull;
        static uint64_t hp[128];     // PADS=1: one hash per pad, printed every 100,000 clocks
        if (getenv("PADS")) {
            int np = 0;
#define X2(p) hp[np] = (hp[np] ^ top->p ^ (uint64_t)np << 8) * 1099511628211ull; np++;
            OUTS(X2) for (int i = 68; i < 73; i++) { hp[np] = (hp[np] ^ B(i)) * 1099511628211ull; np++; }
            if (clk % 100000 == 0) { fprintf(fo, "%llu PADS", (unsigned long long)clk); for (int i = 0; i < np; i++) fprintf(fo, " %08x", (unsigned)(hp[i] >> 32)); fprintf(fo, "\n"); }
        }
        int n14 = B(65), t18 = B(66), r18 = B(67); OUTS(X) h = (h ^ (PROBE_WORD(2) >> 2)) * 1099511628211ull;   // bits 66..72: bidirectional pads
        if (t18 != pt18) { pt18 = t18; if (pt18) { fprintf(fo, "%llu %016llx %s\n", (unsigned long long)clk, (unsigned long long)h, cur.c_str()); fflush(fo); } cur.clear(); nb = by = 0; }
        if (pr18 && !r18 && !pt18) { by = by << 1 | n14; if (++nb == 8) { char t[3]; snprintf(t, 3, "%02x", by & 255); cur += t; nb = by = 0; } }
        // the link as the DISPLAY sees it, in clocks of 8 ns: clock low and high, data ready before and held after its falling edge; shortest inside a frame
        static uint64_t fell = 0, rose = 0, chg = 0; static int pn14 = 0; auto mn = [](int& m, uint64_t v) { if ((int)v < m) m = v; };
        if (n14 != pn14) { chg = clk; if (!t18 && fell > t0) mn(tm[3], clk - fell); }
        if (t18) t0 = clk; else if (pr18 && !r18) { if (rose > t0) mn(tm[1], clk - rose); if (chg > t0) mn(tm[2], clk - chg); fell = clk; } else if (!pr18 && r18) { rose = clk; if (fell > t0) mn(tm[0], clk - fell); }
        pn14 = n14; pr18 = r18;
    }
    for (int k = 0; k < 7; k++) *c1[k] = *c2[k] = u >> (2 * k) & 1;
    top->adc_clk_p = 1; top->adc_clk_n = 0; top->adc_dco_p = 1; top->adc_dco_n = 0; top->eval();
}
int main(int argc, char** argv) {   // OUTPREFIX "cfg frames" "name;freq;amp;clocks;p15;extra frames" ...
    CData* a[7] = {&top->io_H1_p, &top->io_H2_p, &top->io_G4_p, &top->io_J4_p, &top->io_J3_p, &top->io_K2_p, &top->io_H6_p};
    CData* b[7] = {&top->io_B1_p, &top->io_B3_p, &top->io_C2_p, &top->io_E2_p, &top->io_F1_p, &top->io_D5_p, &top->io_B7_p};
    memcpy(c1, a, sizeof a); memcpy(c2, b, sizeof b); top->uart_a_rx = top->uart_b_rx = 1;
    std::istringstream cf(argv[2]); std::string f; while (clk < 59000) tick();
    while (cf >> f) frame(f);
    while (!bits.empty()) tick();
    int maxp = getenv("PAR") ? atoi(getenv("PAR")) : 6, run = 0;
    for (int i = 3; i < argc; i++) {
        if (run >= maxp) { wait(0); run--; }
        if (fork() == 0) {
            std::vector<std::string> t; std::string x; std::istringstream s(argv[i]); while (std::getline(s, x, ';')) t.push_back(x);
            freq = atof(t[1].c_str()); amp = atof(t[2].c_str()); uint64_t n = strtoull(t[3].c_str(), 0, 10); p15 = atoi(t[4].c_str());
            fo = fopen((std::string(argv[1]) + t[0] + ".frames").c_str(), "w"); ft = fopen((std::string(argv[1]) + t[0] + ".truth").c_str(), "w");
            if (t.size() > 5) { std::istringstream e(t[5]); while (e >> f) frame(f); }
            for (uint64_t k = 0; k < n; k++) tick();
            printf("%s: ns, shortest: clock low %d, high %d; data ready %d, held %d\n", t[0].c_str(), tm[0] * 8, tm[1] * 8, tm[2] * 8, tm[3] * 8); fflush(stdout); fclose(ft); for (auto& x : fl) fprintf(fo, "%s\n", x.c_str()); fprintf(fo, "%llu %016llx END\n", (unsigned long long)clk, (unsigned long long)h); fclose(fo); fprintf(stderr, "%s done\n", t[0].c_str()); _exit(0);
        }
        run++;
    }
    while (wait(0) > 0) {} return 0;
}
