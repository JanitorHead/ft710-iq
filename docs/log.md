# Engineering log

Every image that reached the radio, and what it taught. The simulations passed each time.

| FPGA | Display | On the radio |
|---|---|---|
| v8 | 01-88 | Stock behaviour at power-up. The stream does not start |
| v9 | 01-88 | First I/Q over USB. After 17 s the radio switches itself off |
| v10 | 01-89 | Stable. 8 % of the frames lost, and the spectrum is mirrored |
| v10 | 01-90 | No frame lost |
| v11 | 01-90 | Clean I/Q. 60 s, 0 of 14,322 frames lost |
| **v12** | **01-91** | 16 bits, 100 kHz continuous, bursts to 1 MHz |
| **v13** | **01-93** | 200 kHz continuous: ten minutes, 3 of 261,058 frames lost. No false lines. The panel from the PC. No realigning in 15 changes of mode |

v7 had the fast link on from power-up. It was never flashed: if the display had not understood it, there would have been no way to reach the update menu.

## v8: a dead clock

The register took the value and nothing happened. The two flip-flops that carry the mode bit to the link's clock sat in a column that takes its clock from the tile next to it, and there
`ENABLE_BUFFER` was missing. The decoder shows the connection as good, so the simulation had a clock the chip did not. The fix was one bit. That is when `audit.py` was born.

## v9: the radio switched itself off

I/Q came, the link at 4.6 Mbit/s held. After 10.7 s the S-meter froze and at 16.9 s the radio went off. It came back on without trouble.

The relay built each block for the PC inside an interrupt. Meanwhile nobody read the serial port from the MAIN processor, whose queue holds half a millisecond. Once it overflows it stops for good, because Yaesu's code
never clears the error, and after three messages without an answer the display restarts the radio. It was reproduced by running the real display firmware with the FPGA, the PC and MAIN simulated around it
([`display/timed.py`](../display/timed.py)). Since then nothing is copied, and the relay clears that error.

The same run showed Yaesu's trace cut at the sides: its FFT was starting every 4.17 ms and writing a trace takes 8.6.

## v10: crossed interrupts and a mirror

- **8 % of the frames lost, always one at a time.** The end of the DMA and the end of the SPI select come 0.2 us apart and may be served in the wrong order; then the SPI stayed off for one frame. Fixed in 01-90.
- **Every signal had a twin on the other side.** Three memories took their address from the cascade, without the bit that enables it. I repeated its previous value 57 % of the time. v11 uses no cascades.

## v12: 6.1 Mbit/s is too fast for the display

At 4.6 everything works; at 6.1 it understands nothing. The clock is low for 54 ns and the display's manual asks for 60. v13 stretches it to 72.

Display 01-91 also loses its place when a byte is lost, which is common as the mode goes on or off, and does not find it again. The viewer notices and toggles the mode until it is right, in under 2 s. 01-93 fixes it at the source.

## v12: every stop moves the queue by one word

Found while making the pictures for this page: at 200 kHz and wider there were thin horizontal lines around strong stations. The phase of a carrier jumped 112 samples after each marked gap, not at it.

The words wait for the link in a RAM. Turning the stream off in the middle of a word counted it as taken, but the read address did not move. One word per stop, 56 since power-up that day. From then on the gaps are
announced 56 words early, and the full queue overwrites its own end. **Spans to 100 kHz are not affected**: there are no gaps, the samples only come a little later. In v12 a power cycle clears it.

The bench had never stopped the stream. Now it does (`OFFS=20 PER=150 bash fpga/bench.sh`): every run of samples was wrong before the fix, none is after it. Fixed in v13 before it was ever flashed.

## Display 01-94: rubbish instead of the screen

Every simulation was right, and on the radio the USB link gave nothing but 827 kB/s of memory. The radio itself worked well.

An update restarts the display without cutting its power, so the RAM keeps what was there. The relay knew that it had started by a mark in RAM, and 01-93 had left the same mark in the same place: 01-94 skipped its own start and the DMA
took its addresses from old data. A power cut of ten seconds cured it. Since 01-95 the mark is in the part of the program that each start loads again from flash, and a simulation starts with the RAM of the version before (`timed.py --stale`).

## Display 01-96 to 01-9A: the screen at the speed of the radio

01-95 sent the screen and it was of little use: 2.6 pictures of the scope a second, one every two seconds with the I/Q on. Three things were behind it.

- **The waterfall was sent whole, over and over.** It moves one row down with each line, so every row changes. Now it is an order to move them.
- **The radio did have time.** It draws 25 pictures a second. 01-97 sent less than 01-96 and was slower without the I/Q, 19 pictures of the scope instead of 27: it looked at more rows than fit between two pictures. The fix was to look less, not to pack faster.
- **One byte too many.** With the cable full, some packets came with a byte added inside and were thrown away. The check of the packet tells which byte to take out.

**Healthy I/Q was broken on the PC.** With the I/Q and the screen on at the same time, thin lines crossed the whole spectrum, some 25 a second. The radio was right: bytes too many came after whole frames, and the viewer, which only knew of
bytes inside, took a good one out. No frame was lost, so counting them showed nothing: 253 of 4,352 were bad. What a frame says has to be looked at, not only that it is there. Now there are none in the same recording.

**`-O2` could have stopped the radio.** It made the code no faster, and it joined two writes of 16 bits into one of 32 at an address that is not a multiple of 4. The simulation of a file to the card failed, which is how it was seen;
on the radio, that RAM may not allow such a write at all. `timed.py` now looks at every access of our code, and the build stays at `-Os`.

**01-98 passed every simulation and was slower than 01-96:** 7 pictures a second. It looked at still rows one time of eight, and counted its own waiting as rows looked at, so it always believed it had done enough and the task that draws never rested. The
simulator drew a scope that took little work; the radio's takes more. Now there is a case with the radio as busy as the real one (`screen_busy`): it gives 5 pictures a second with 01-98 and 25 with 01-99. 01-9A rests less after each picture and measures the same.

These five went into the radio through the USB cable: written on the card, chosen in the menu and started from the PC.

**Simulating took 25 minutes and now takes three, with the same results.** Nearly all of it was Python: each block of code and each access to memory called it. Those calls are in C now, and the radio starts once for all the cases instead of once for each.

## Lessons for the next person

- Measure on the radio what each thing costs before making it faster. Twice the slow part was not the one it seemed.
- RAM is not empty after an update. Test the start with what the last version left in it.

- Verilator 5.055 simulates this circuit wrongly. 5.006 gets it right; the sign is that the UART answers `r010437`.
- Test turning it off and on again, many times, not only turning it on.
- A simulation shorter than 67 ms shows nothing: the streamer waits for the next trace frame.
- 883 of the 5,408 configuration frames of the original bitstream carry no ECC. Leave them so.
- `synth -lut 6` in Yosys seems to save LUTs because it leaves multiplexers uncounted.
- Flip-flops duplicated on purpose need `keep`, or they are merged back.
- Plain Blackman windows have false lines of their own at -58 dB. The viewer uses Blackman-Harris.
- To compare I/Q with Yaesu's trace, correlate them, and then with the spectrum reversed: 0.78 to 0.91 against 0.17 or less. A mirrored spectrum looks fine to the eye.
