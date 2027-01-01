# How it works

Where each statement comes from: **[radio]** measured on a real FT-710, **[sim]** simulation of the original or modified circuit or program, **[code]** read in the firmware by
[Reid-n0rc](https://github.com/Reid-n0rc/FT-710_Firmware) or by us, **[inferred]** reasoned, not checked. Addresses and cell names are for MAIN V01-12, DISPLAY V01-08, IFDSP V01-01 and
**SDR V01-04** only.

## The path of the scope data

The spectrum does not go through the CAT port or the sound card. It leaves by a chip of its own, an FT4222H on Hi-Speed USB, and that is what makes all of this possible.

| Leg | Stock | Now |
|---|---|---|
| FPGA to display CPU (RZ/A1H): SPI, the FPGA is master. Pins R18 clock, T18 select, N14 data | 576 kbit/s; a frame of 1,700 bytes 30 times a second, of which 850 bytes are padding that nobody reads [code] | 4.608 Mbit/s in v12 [radio], 6.144 Mbit/s in v13 [radio] |
| Display CPU to FT4222H: SPI, **the PC is master** | blocks of 4,096 bytes ending in `FF 01 EE 01` four times | the same pins; units of 1,700 and 1,184 bytes |
| FT4222H to PC | USB Hi-Speed | the same |

**How fast the PC can read** depends only on the clock it asks the FT4222 for, stock firmware included [radio]:

| SPI clock | Read | Frames with extra bytes at the edge | Frames damaged inside |
|---|---|---|---|
| 3 MHz | 2.72 Mbit/s | 0 of 251 | 0 |
| 5 MHz | 4.73 | 290 of 435 | 0 |
| **7.5 MHz** | **6.75** | all (619) | **0** |
| 10 and 12 MHz | 8.9 and 8.5 | no frame recognised | |

The extra bytes are one to four `FF` between two frames, sent while the display re-arms its DMA. Readers that expect frames back to back lose sync there; dropping them is enough.

### The frequency scale of Yaesu's trace

**Point 425 is the centre and the span covers 791 points**, not 800 or 850 [radio]. Two values are 1 dB: 1.98 measured by moving LEVEL from -10 to +20 dB.
In CURSOR and FIX the centre of the scope is not the frequency you are listening to: it is the start plus half a span.

## Where the I/Q is

Right before Yaesu's FFT there is a ring of 4,096 samples of I and Q, 32 bits each, centred on the scope and filtered to its span. It was found by simulating the whole chip with a tone at the
ADC and looking for the memories that followed it [sim].

| | Position in the chip |
|---|---|
| I, 9 bits per memory, low to high | RAMB36 `X1Y26`, `X0Y34`, `X1Y34`, `X2Y26` |
| Q | RAMB36 `X1Y36`, `X2Y34`, `X1Y24`, `X0Y48` |
| New sample | `SLICE_X5Y124/AFF` |

At a 50 kHz span the response is flat to 30 kHz on each side of the centre and signals 60 kHz away are 109 dB down [sim]. On the radio, the usable band at that span is 37 % wider than it.
On transmit it is all zeros [sim].

## The FPGA circuit: `fpga/stream.v`

- **It takes over the three wires of the scope link between two of Yaesu's traces.** Every 33.3 ms (66.7 with the 6.1 Mbit/s link) one frame carries Yaesu's 850 bytes and then I/Q; the 9 (or 28) that
  follow are all I/Q. Every frame is 1,700 bytes, as the original ones.
- **A word is 36 bits:** a common exponent of 4 bits and either two samples of 8 + 8 bits or one of 16 + 16. With the exponent nothing saturates. False lines stay 60 to 65 dB below the strongest
  signal with 8 bits; with 16 none are seen.
- **A queue of 2,048 words.** If the link cannot keep up it fills and drains, and the result is bursts, with every gap marked.
- **Yaesu's FFT still runs 30 times a second,** although the link that paces it is 8 times faster: only 1 in 8 of its start signals gets through. Without that, traces came out half written.

### Eight times faster with five lookup tables

The serializer is a counter. Making it count in steps of 8, with the bit rate that follows, takes new contents for five LUTs (`SLICE_X14Y50` A, B, C; `X15Y50` C; `X15Y48` A) and no change in wires
([`fpga/fast.py`](../fpga/fast.py)). In the final image four of them get the mode bit on an input that was free, so that with the bit at 0 they compute what Yaesu's did. The fifth had none free and is left as it was: `stream.v` does its job in the fast mode.

### Grafting into a finished bitstream

The original design fills 82 % of the LUTs and all but one of the DSPs, and there is no source. So nothing of it moves:

1. Reid-n0rc's tools turn the bitstream into a netlist (63,735 cells) and a list of the wires in use.
2. Yosys maps `stream.v` to LUTs and flip-flops.
3. [`graft.py`](../fpga/graft.py) places them in free slices and routes them with [`fabric.py`](../fpga/fabric.py), an A* router with negotiated congestion that only uses free wires. Delays come from Project X-Ray.
4. [`bitpatch.py`](../fpga/bitpatch.py) sets the bits and rebuilds every checksum: the ECC of each frame, both configuration CRCs and the ones in Yaesu's header.
5. The result is decoded again and compared with the original cell by cell.

v13 has about 330 LUTs, 230 flip-flops and 4 RAMB18. The worst path is 7.68 ns of the 8 available. **No original flip-flop or memory changes.** 12 LUTs get one or two more inputs, and the wire to the clock pin of the scope link now passes through a new LUT.

### What a netlist simulation does not see

Three bugs passed every simulation and showed up on the radio. [`audit.py`](../fpga/audit.py) now looks for all of them, by requiring that each new connection has the enables that the original design always has in the same place:

- a clock taken from the neighbouring tile needs `ENABLE_BUFFER` there. Without it, a dead clock that the simulator believes in;
- block RAM addresses taken from the cascade need `CASCOUT_*_ACTIVE` in the tile they come from. Without it, I repeated its previous value and the spectrum was mirrored;
- an unconnected reset on a RAMB18 means "always in reset".

## The display relay: `display/relay.c`

10,750 bytes added after the end of the image with everything below, five changed instructions and a larger stack for one task:

| Address | Before | Now |
|---|---|---|
| `0x20133120` | `bl scope_store_frame` | `bl on_sdr_frame` |
| `0x201121A4` | `b pclink_tx_dma_start` | `b on_pc_frame` |
| `0x20112300` | `bl itron_dly_tsk`, in the loop of `task_spi_slave` | `bl on_task` |
| `0x2013313C` | `b dmac5_enable` | `b on_sdr_rearm` |
| `0x2013056C` | `bl itron_tslp_tsk`, in the loop that draws | `bl on_drawn` |
| `0x20165564` | stack of `task_spi_slave`: 256 bytes | 1,024 |

**Nothing is copied.** One DMA writes the FPGA's frames into a ring of 32 (`0x605E1000`, 74 ms) and another reads them from there to the PC. The interrupts only move pointers. This is not elegance:
the first relay built each block inside an interrupt, starved the serial link with the MAIN processor and [the radio switched itself off](log.md#v9-the-radio-switched-itself-off).

While the FPGA sends its normal frames, the hooks only call what they replaced.

**Why after the end of the image:** the boot code copies flash to RAM up to `0x2043FFFF` whatever the length of the image, and the original ends at `0x2042BC0F` [code].

## The panel from the PC: `display/remote.c`

About 1 KB more, on its own: it does not need the modified FPGA.

**The wire was already there.** An SPI bridge writes one byte for each byte it reads, and the bridge's output reaches the display CPU. Yaesu only listens to it in a factory test. The receiver holds 32 bytes and then stops,
so every 10 ms the relay's task finds 32 bytes that arrived together, takes them and lets it start again. The PC repeats one 16-byte message all the time, so one whole copy is always in there. No interrupt and no DMA were added.

**Then it calls Yaesu's own functions:** those of the USB mouse (`mouse_set_down`, `mouse_set_up`), of the front keys (`mainlink_send_key`) and of the knobs (`mainlink_renc_event`). The radio cannot tell the difference, so every menu works.

**What the radio refuses, whatever the PC sends:** TUNE, MOX, PTT and power, and FUNC on the menu line FIRMWARE UPDATE. **That last one is not a lock:** a touch on the same line, then on UPDATE and OK, does start an update from the PC. A message must arrive twice in a row, with a checksum. If the PC goes silent for 0.2 s,
whatever it held is let go. One way to transmit remains: the screen can play a voice or CW memory, as a finger can.

The message is in [Stream format](stream-format.md#orders-to-the-panel).

## The screen over USB: `display/screen.c`

The link has no room for the picture: one layer takes a second, and with the I/Q on, eight. What makes it follow the radio are the tricks of old games, whose machines could not redraw a screen either:

- **Only what changed goes.** The CPU keeps a number, a hash, for each of the 1,440 rows of the three layers, and compares.
- **A waterfall is scrolled, not sent.** Each line of it moves the whole picture one row down. An order of 8 bytes says "these 90 rows are the ones above", and only the new line travels.
- **Each row is told from the one above it.** A filled trace is the same as the row above nearly everywhere.
- **Tiles.** The meter and the figures share rows. Each row is remembered in ten pieces, so the needle moves without sending the frequency again.
- **Three colours are enough.** Nine in ten colours of a trace are one of the last three used: 2 bits instead of 16.
- **It looks less, too.** That RAM has no cache, and reading it is the slow part. Of eight rows that have been still, only one is looked at, another each time. When the waterfall moves, one row in eight says whether the others moved with it.

**It works in time nobody wants.** The kernel has an idle hook that Yaesu leaves empty; the comparing and packing is done there, so no task or interrupt waits for it. The task that draws can leave no idle time at all,
so while the PC looks, and only then, it rests after a picture until the next tick of the clock, 10 ms at most, if there is something left to send; and one tick more if nothing at all was sent since the one before.

**The three layers go apart** and the PC puts them together with the transparency the video controller uses, as Yaesu's own screen shots do.

## Files to the SD card: `display/file.c`

To install an update the card had to go to the PC and back each time. The same wire that carries the touches can carry the file:

- **A DMA that Yaesu only uses in its factory test** (channel 10) takes what the PC sends, two frames and a bit. The PC repeats each frame, so one whole copy is always there, starting at any bit.
- **The task that draws writes it** with the functions of Yaesu's screen shots, one frame each time.
- **It is read back.** At the end the radio reads the whole file from the card and compares two sums with the PC's. If they differ, or the PC goes silent for 5 s, it removes the file.
- **Only `FT-710_*.SFL` in the folder `FT-710`.** Nothing is installed by this: FIRMWARE UPDATE is still a choice on the radio, and Yaesu's updater checks the file again.

### Merging with other firmware

- **MAIN and IFDSP are not touched**, so changes there do not conflict.
- **Other display firmware uses the same free space.** `display/build.py --image YOURS.bin` puts the relay after the end of your image and stops with an error if one of the five hooks is already changed.
  To take only the panel, call `remote()` every 10 ms from any task and leave the rest out.
  If your code keeps variables after its own end, choose another address with `--at`. What has been tested is that it builds and refuses correctly, not a radio with two modifications.
- **RAM in use:** `0x605E1000` to `0x605FFFFF`, right after the SD card's cluster map, part of it by its cached name (`0x207E...`), and `0x2043C000` to `0x2043FFFF`: an image must end before that. In the boot emulator nothing else touches it.
- **The FPGA image stands alone.** With stock display firmware it behaves like the original, because the stream is off until register `0x2E` turns it on.

## Limits

| Span | Samples/s | v12, on the radio | v13, on the radio |
|---|---|---|---|
| to 50 kHz | to 78,125 | 16 bits, continuous | 16 bits, continuous |
| 100 kHz | 156,250 | 8 bits, continuous | 16 bits, continuous |
| 200 kHz | 312,500 | 8 bits, 69 % of the time | 8 bits, continuous |
| 500 kHz | 833,333 | 8 bits, 26 % | 8 bits, 39 % |
| 1 MHz | 1,250,000 | 8 bits, 17 % | 8 bits, 26 % |

The FPGA ran at 6.1 Mbit/s already in v12, but the display read nothing: its manual asks for 60 ns of clock low and data hold and it had 54 [radio, inferred]. v13 stretches both to 72 ns, and the radio reads it without errors [radio].
