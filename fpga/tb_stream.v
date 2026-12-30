`timescale 1ns/1ps
// stream.v with Yaesu's serializer (its counter and pin equations) and a receiver like the DISPLAY's: 1,700 bytes per select, data on the falling clock
module tb; reg clk=0,dclk=0; reg pc=1,ps=1,pd=1; wire pin; always #4 clk=~clk; always #27.127 dclk=~dclk;
reg log=0,en=0,tu=0,wd=0,cl=0,dl=0,st=0; reg [21:0] i=0,q=0; reg [19:0] c=0; wire fast,ev,hold,own,sck,act,dx,we; wire odat; wire [10:0] wa,ra; wire [35:0] di; reg [35:0] dout; reg [35:0] mem[0:2047];
stream #(32'hAAAAAAAA) u(clk,dclk,st,i,q,c[19:3],en,tu,wd,cl,dl,fast,ev,hold,{4'd0,odat},own,sck,act,dx,pc,pin,wa,di,we,ra,dout);
always @(posedge clk) if (we) mem[wa]<=di; always @(posedge dclk) dout<=mem[ra];
always @(posedge dclk) c <= c + (fast?8:1) >= 614400 ? 0 : c + (fast?8:1);
wire oa = c>=480 && c<435712; wire osel=~oa, osck=~(oa && c>=528 && ((c-528)&31)<16); wire [13:0] k=(c-512)>>5; wire [7:0] by = k<6800 ? (k[13:3]*7+3)&255 : 8'hCC; assign odat = oa&&c>=512 ? by[7-k[2:0]] : 1'b0;
 always @(posedge dclk) begin pc<=own?sck:osck; ps<=own?~act:osel; pd<=odat^dx; end
real rise=0,fall=0,last=0; integer per=1600,cnt=0,f,t,seed=5; always @(posedge clk) begin st<=0; cnt<=cnt+1; if (cnt>=per-1) begin cnt<=0; st<=1; i<=$random(seed)>>>($random(seed)&15); q<=$random(seed)>>>($random(seed)&15); end end
reg st1=0; always @(posedge clk) begin st1<=st; if (st) $fwrite(t,"%h %h\n",i,q); end
reg [13599:0] fb; integer nb=0; 
real fe=0,re=0,ch=0,lo=1e9,hi=1e9,su=1e9,ho=1e9; always @(pd) begin ch=$realtime; if (!ps&&fe>fall&&own&&ch-fe<ho) ho=ch-fe; end
always @(posedge pin) begin re=$realtime; if (!ps&&fe>fall&&own&&re-fe<lo) lo=re-fe; end
always @(negedge pin) begin fe=$realtime; if (!ps&&own&&re>fall) begin if (fe-re<hi) hi=fe-re; if (ch>fall&&fe-ch<su) su=fe-ch; end end
always @(negedge pin) if (!ps) begin if (nb<13600) fb[13599-nb]=pd; nb=nb+1; if (nb>1 && $realtime-last<100) $fwrite(f,"FASTBIT %f\n",$realtime-last); last=$realtime; end
always @(negedge ps) begin fall=$realtime; nb=0; end
always @(posedge ps) begin if ($time>100 && log) $fwrite(f,"F %0d %0.0f %0.1f %h\n",nb,fall,(fall-rise)/1000.0,fb); rise=$realtime; end
integer evs=0,tog=0; reg e0=0; always @(posedge clk) begin e0<=ev; if (ev&&!e0) begin evs=evs+1; if (log) $fwrite(f,"EV %0d\n",c); end end
always @(posedge dclk) if (fast && c==614392 && !hold) begin tog=tog+1; if (log) $fwrite(f,"BANK\n"); end
integer mode, offs, r; initial begin f=$fopen("out/tb_stream.txt","w"); t=$fopen("out/tb_truth.txt","w"); if (!$value$plusargs("per=%d",per)) per=1600; if (!$value$plusargs("tu=%d",mode)) mode=0; tu=mode; if (!$value$plusargs("wd=%d",mode)) mode=0; wd=mode; if (!$value$plusargs("cl=%d",mode)) mode=0; cl=mode; if (!$value$plusargs("dl=%d",mode)) mode=0; dl=mode; #50000; if (!$value$plusargs("offs=%d",offs)) offs=0;
    for (r=0; r<offs; r=r+1) begin en=1; #(9000000+$urandom%5000000) en=0; #(300000+$urandom%900000); end    // stopped in the middle of a word: the queue must not lose its place
    log=1; en=1; #150000000 $display("ns, shortest: clock low %0.1f, high %0.1f; data ready %0.1f, held %0.1f",lo,hi,su,ho); en=0; #1000000 $finish; end
endmodule
