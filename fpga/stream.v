// Scope I/Q streamer for 100 and 200 kHz: it takes over the three wires of the scope link between two of Yaesu's traces.
// Frames keep Yaesu's 1,700 bytes. Every P frames of the x8 serializer (33.3 ms / 8 each) one trace frame: 850 bytes of Yaesu's own, then ours to
// the end of the frame; after it N frames of ours and a pause. turbo = 0: 4.608 Mbit/s, P 8, N 9 (100 kHz and below). turbo = 1: 6.144 Mbit/s, P 16, N 28.
// Word = 36 bits, two samples with one exponent: {e[3:0], I0, Q0, I1, Q1}, value = mantissa * 2^-e; with wide = 1, one sample of 16 + 16 bits in the
// same places: {e, I[15:8], Q[15:8], I[7:0], Q[7:0]}. e = 15: no data,
// {15, frame counter[7:0], header, cont, trace frame, turbo, 16'hA5C3, 3'b111, wide}. Each frame starts with a header word; one with header = 0 means that the
// queue was empty, and cont = 0 in it that samples were lost there. The bits after the last whole word are 0.
// The DISPLAY needs the clock low and the data held for 60 ns; at 6.144 Mbit/s they last one dsp_clk, 54 ns, and the radio showed that it reads nothing.
// cl = 1: the clock pin falls half a dsp_clk sooner (low 81 ns, data held 81). It is done after Yaesu's flip-flop, in the wire to the pin.
// dl = 1: the data change one dsp_clk later (held 108 ns, ready 54 before the clock falls). Both are free choices of the PC, to find what the radio takes.
// en = 0 (power-up): own = 0, fast = 0, ev = 0, hold = 0: the changed LUTs compute what the original ones did.
module stream #(parameter [31:0] F = 32'h20222322) (     // F: what Yaesu's last LUT of the data pin (SLICE_X12Y48/ALUT) computes from n
    input  wire        clk, dclk,      // 125 MHz; dsp_clk 18.432 MHz
    input  wire        strobe,         // new sample on i/q
    input  wire [21:0] i, q,           // scope sample bits 29..8
    input  wire [19:3] c,              // scope serializer counter 0..614,399, in steps of 8 when fast (dclk)
    input  wire        en, tu, wd, cl, dl,     // register 0x2E bits 13 (on), 12 (turbo), 14 (wide), 11 and 10
    output reg         fast, ev, hold, // Yaesu's link x8, start of Yaesu's FFT, do not change the trace bank at the next wrap
    input  wire [4:0]  n5,             // inputs of that LUT
    output reg         own,            // the three wires are ours; then clock = sck, select = ~act, data = Yaesu's ^ dx
    output reg         sck, output reg act, output wire dx,
    input  wire        ck, output wire pin,    // Yaesu's flip-flop of the clock pin, and the pin
    output reg  [10:0] wa, output wire [35:0] di, output wire we, output reg [10:0] ra, input wire [35:0] dout);     // RAM: port A clk, port B dclk
    // ---- write side: two samples, shifted together until one of the four numbers uses its top bit. The registers lie far apart in the chip: everything
    // they see is steady for 3 clocks or more when their enable comes (a step every 6 clocks, 11 steps at most; samples are >= 80 clocks apart)
    reg [21:0] ia = 0, qa = 0, ib = 0, qb = 0; reg [3:0] e = 0; reg [2:0] st = 0; reg s1 = 0, s2 = 0, s3 = 0, s4 = 0, sl = 0, odd = 0, busy = 0, nr = 0, pa = 0, pb = 0, wr = 0, gate = 0, wide = 0;
    wire ca1, ca2, cb1, cb2;                                   // four copies on purpose, each for 22 registers (yosys would merge plain ones)
`ifdef YOSYS
    (* keep *) \$_DFF_P_ fa1 (.C(clk), .D(pa), .Q(ca1)); (* keep *) \$_DFF_P_ fa2 (.C(clk), .D(pa), .Q(ca2));
    (* keep *) \$_DFF_P_ fb1 (.C(clk), .D(pb), .Q(cb1)); (* keep *) \$_DFF_P_ fb2 (.C(clk), .D(pb), .Q(cb2));
`else
    reg da = 0, db = 0; always @(posedge clk) begin da <= pa; db <= pb; end assign ca1 = da, ca2 = da, cb1 = db, cb2 = db;
`endif
    reg wt = 0, full = 0, zero = 0; reg [1:0] fs = 0, zs = 0;                              // full, zero: from the read side
    reg dec = 0, wi = 0; wire step = dec & ~nr;
    initial begin wa = 0; ra = 0; fast = 0; ev = 0; hold = 0; own = 0; act = 0; sck = 0; end
    assign di = {e, ia[21:14], qa[21:14], ib[21:14], qb[21:14]}; assign we = wr;
    always @(posedge clk) begin
        s1 <= strobe; s2 <= s1; s3 <= s2; s4 <= s3; if (s1) odd <= ~odd; sl <= s1 | sl & ~s4;
        wide <= wd; pa <= s2 & (odd | wide) | step; pb <= s2 & (~odd | wide) | step;
        if (ca1) ia <= sl ? i : {ia[20:0], 1'b0};
        if (ca2) qa <= sl ? q : {qa[20:0], 1'b0};
        if (cb1) ib <= sl ? (wide ? {i[13:0], 8'd0} : i) : {ib[20:0], 1'b0};
        if (cb2) qb <= sl ? (wide ? {q[13:0], 8'd0} : q) : {qb[20:0], 1'b0};
        nr <= ia[21] ^ ia[20] | qa[21] ^ qa[20] | ~wide & (ib[21] ^ ib[20] | qb[21] ^ qb[20]) | e == 11;
        if (s4 & (~odd | wide)) begin busy <= 1; st <= 0; e <= 0; end
        else begin st <= dec ? 3'd0 : st + 3'd1; if (step) e <= e + 4'd1; if (dec & nr) busy <= 0; end
        dec <= busy & st == 4 & ~dec; wr <= dec & nr & gate; wi <= wr;
        if (wi) begin wa <= wa + 1; wt <= ~wt; end
        fs <= {fs[0], full}; zs <= {zs[0], zero};
        if (fs[1]) gate <= 0; else if (zs[1]) gate <= 1;
    end
    // ---- Yaesu's FFT and trace memory at their own pace, 30 per second: the FFT starts and the bank changes once every 8 frames
    reg k0 = 0, k1 = 0, k2 = 0, t1 = 0, eqv = 0, ev0 = 0; reg [3:0] fr = 0;
    always @(posedge clk) begin k0 <= c[4]; k1 <= k0; k2 <= k1; t1 <= k1 & ~k2; eqv <= c[19:5] == 15'd14; ev0 <= t1 & eqv & fast & ~hold; ev <= ev0; hold <= fast & fr[2:0] != 0; end
    // ---- clock pin: low 24 to 32 ns after sck, which Yaesu's flip-flop passes on 54 after; it goes back up while that one is still low
    reg l1 = 0, l2 = 0, l3 = 0, low = 0; always @(posedge clk) begin l1 <= cl & ~sck; l2 <= l1; l3 <= l2; low <= l3; end
    assign pin = ck & ~low;
    // ---- read side, dsp_clk
    reg en0 = 0, tu0 = 0, turbo = 0; reg [2:0] ws = 0; reg [1:0] gs = 0; reg [11:0] lr = 0; reg ne = 0, lost = 0, brk = 0;     // brk: samples were lost and the queue ran out: say so before the next data
    reg eqt = 0, c1 = 0, eqf = 0, eqw = 0, ours = 0; reg [1:0] ph = 0; reg [5:0] b = 0; reg [8:0] w = 0; reg [4:0] n = 0; reg tx = 0, half = 0, gap = 0, lw = 0; reg [7:0] fc = 0; reg run = 0, owe = 0, dat = 0, mrk = 0, hdr = 0, so = 0;     // word being sent: data from the RAM, or header or empty mark, or zeros
    wire tick = turbo ? ph == 2 : ph == 3, bend = tick & b == 35, trace = fr[2:0] == 0 & (fr[3] == 0 | ~turbo);
    wire fend = tick & tx & lw & b == (half ? 6'd31 : 6'd27), gend = bend & gap & w == (turbo ? 9'd11 : 9'd47), more = n != (turbo ? 5'd28 : 5'd9);
    wire go = ne & ~brk;
    wire take = eqt & ~ours & trace & fast, start = take | gend & more, next = bend & tx & ~lw, pop = next & w != (half ? 9'd187 : 9'd376) & go;
    wire in = ws[2] ^ ws[1];
    assign dx = own & (F[n5] ^ so);
    wire [63:0] word = {dat ? dout : 36'd0, 28'd0}, mark = {4'hF, fc, hdr, hdr | mrk, half, turbo, 16'hA5C3, 3'b111, wide, 28'd0};
    always @(posedge dclk) begin
        en0 <= en; fast <= en0; tu0 <= tu; if (~fast) turbo <= tu0;                    // the speed is taken when the stream starts
        ws <= {ws[1:0], wt}; gs <= {gs[0], gate}; if (in ^ pop) lr <= pop ? lr - 12'd1 : lr + 12'd1; ne <= lr > 1 | lr == 1 & ~pop;
        full <= &lr[10:5]; zero <= lr == 0;
        if (pop) owe <= 1; else if (owe & (~fast | tx & b == 35 & ph == 1)) begin ra <= ra + 1; owe <= 0; end      // the next word is out of the RAM when its first bit is taken; a stop in the middle of a word counts it too
        eqt <= c[19:3] == 17'd27261; c1 <= c[19]; eqf <= c[19] & ~c1; eqw <= ~c[19] & c1;      // the wrap is seen 2 clocks late; Yaesu's select falls 60 after it
        if (~fast) fr <= 0; else if (eqf) fr <= fr + 4'd1;
        if (~fast | eqw & trace) ours <= 0; else if (take) ours <= 1;
        run <= fast & (take | ours & ~(eqw & trace)); own <= run & fast; sck <= ~(tx & ph[1]);
        if (start) begin fc <= fc + 8'd1; half <= take; n <= take ? 5'd0 : n + 5'd1; end
        if (~fast) begin tx <= 0; gap <= 0; end else if (start) begin tx <= 1; gap <= 0; end else if (fend) begin tx <= 0; gap <= 1; end else if (gend) gap <= 0;
        ph <= start | tick ? 2'd0 : ph + 2'd1;
        if (start | fend | bend) b <= 0; else if (tick) b <= b + 6'd1;
        if (start | fend) w <= 0; else if (bend) w <= w + 9'd1;
        if (start) lw <= 0; else if (next) lw <= w == (half ? 9'd187 : 9'd376);
        act <= fast & (tx | gap & more & w == (turbo ? 9'd11 : 9'd47) & b > 33);
        if (~gs[1]) lost <= 1; else if (next & ~go) lost <= 0;
        if (next & ~go) brk <= 0; else if (lost & lr == 0) brk <= 1;
        if (start) begin hdr <= 1; dat <= 0; mrk <= 1; end
        else if (next) begin hdr <= 0; dat <= pop; mrk <= ~brk; end
        if (ph == {1'b0, dl}) so <= lw ? 1'b0 : dat ? word[63 - b] : mark[63 - b];
    end
endmodule
