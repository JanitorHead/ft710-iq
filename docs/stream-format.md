# Stream format

Everything that goes through the radio's USB bridge, for your own program: the I/Q and the status, and, with our display firmware, [orders to the panel](#orders-to-the-panel), [the screen](#the-screen) and [files](#a-file-to-the-sd-card).
[`viewer/stream.py`](../viewer/stream.py) cuts the stream into its units and needs only numpy.

## Reading

The FT-710 has an FT4222H (`0403:601c`, description `FT4222 A`). It shows up on USB when **SCU-LAN10** is ON in the radio's menu. Only one program can open it. As SPI master: one data line, clock idle high,
leading edge, 60 MHz / 8 = **7.5 MHz**, slave select 0, reads only. See [`viewer/reader.py`](../viewer/reader.py).

Use an SPI clock of 7.5 MHz for the stream. It also works with stock firmware, where 1.5 MHz is enough.

> [!CAUTION]
> Of the two serial ports of the CP2105, open only the CAT one (`if00`). On the other (`if01`) RTS and DTR are PTT and key, and Linux raises them when the port is opened.

## Turning it on

CAT, 38,400 baud. `SPSW` writes a register of the FPGA and `SPSR` reads it. The radio does not answer to `SPSW`.

```
SPSW002E6001;      on, for spans to 50 kHz
SPSW002E2001;      on, for 100 kHz and wider
SPSW002E0001;      off (also the state at power-up)
SPSR002E;          -> SPSR6001;
```

| Bit of `0x2E` | Meaning |
|---|---|
| 13 | stream on |
| 14 | samples of 16 bits; 0: 8 bits |
| 12 | link at 6.144 Mbit/s instead of 4.608. v13 only: display firmware cannot read it from v12 |
| 11 | v13: clock pin low for longer |
| 10 | v13: data one clock later |
| 0 | always 1, Yaesu's |

> [!WARNING]
> `SPSW` reaches **every** register of the FPGA, the transmit ones included, and nothing checks the value. Write `0x2E` and nothing else unless you know what you are doing.

Send the value that fits each span. Which span and centre the scope has is the radio's business (`SS05`, `SS06`, `FD002`), and the status says it.
The radio ignores a start (`FD002`) that is not in the same band segment as the dial. Segments change just above 2, 4 and 8 MHz, among others.

## Units

The byte stream carries three kinds of unit, in any order, with `FF` bytes between them now and then:

| Unit | Bytes | How to recognise it |
|---|---|---|
| FPGA frame | 1,700 | a header word at byte 0, or at byte 850 if it starts with one of Yaesu's traces |
| Status block | 1,184 | `IQ30` at byte 160 and `FF 01 EE 01` four times at the end |
| Yaesu's block | 4,096 | the same trailer at the end; only with the stream off |

Two things seen on the radio at 7.5 MHz that a decoder must survive: the whole stream may be shifted by some bits after the mode changes, and a few times a second at most an `FF` byte gets inside a frame.
`stream.py` repairs both.

## FPGA frame

377 words of 36 bits, most significant bit first (188 after a trace), and padding.

| Bits | 8-bit samples | 16-bit samples |
|---|---|---|
| 35..32 | exponent `e`, 0 to 14 | exponent `e`, 0 to 14 |
| 31..24 | I of sample 0 | I, high byte |
| 23..16 | Q of sample 0 | Q, high byte |
| 15..8 | I of sample 1 | I, low byte |
| 7..0 | Q of sample 1 | Q, low byte |

`value = (mantissa + 0.5) * 2^-e`, with the mantissa in two's complement. The half step matters: the FPGA rounds down, and without it there is a false line in the centre.

**Exponent 15 means no data:**

| Bits | Meaning |
|---|---|
| 31..24 | frame counter |
| 23 | header: the first word of a frame |
| 22 | `cont`: 1 if no sample was lost before it. **0 = a gap here: start a new FFT**. In v12 it comes one word early for each time the stream was turned off since power-up ([log](log.md#v12-every-stop-moves-the-queue-by-one-word)) |
| 21 | this frame starts with a trace |
| 20 | fast link |
| 19..1 | fixed pattern `0xA5C3`, then `111` |
| 0 | 1: samples of 16 bits |

A jump in the frame counter means that frames were lost on the way.

## Sample rates

125 MHz divided by a whole number, so nothing is rounded:

| Span | Divider | Samples/s |
|---|---|---|
| 1 kHz | 76,800 | 1,627.6 |
| 2 kHz | 38,400 | 3,255.2 |
| 5 kHz | 19,200 | 6,510.4 |
| 10 kHz | 9,600 | 13,020.8 |
| 20 kHz | 4,800 | 26,041.7 |
| 50 kHz | 1,600 | 78,125 |
| 100 kHz | 800 | 156,250 |
| 200 kHz | 400 | 312,500 |
| 500 kHz | 150 | 833,333.3 |
| 1 MHz | 100 | 1,250,000 |

The band is flat to 0.44 of the sample rate on each side of the centre.

## Status

151 bytes that the MAIN processor sends to the display: at byte 4 of the status block, at byte 2,916 of Yaesu's.

| Byte | Contents |
|---|---|
| 6 | bit 7: transmitting |
| 16 | bits 0..3 span, in the order of the table above; bits 6..7 scope mode: 0 CENTER, 1 CURSOR, 2 FIX |
| 44 | mode: LSB, USB, CW-L, CW-U, AM, AM-N, FM, FM-N, DATA-L, DATA-U, DATA-FM, D-FM-N, RTTY-L, RTTY-U, PSK |
| 94 | S-meter |
| 116..119 | frequency in Hz, big-endian |
| 124..127 | dial. The centre of the scope in CENTER |
| 128..131 | **start of the scope** in CURSOR and FIX: the centre is this plus half a span |

After a span change, new samples arrive before the status that says so. The viewer drops what comes in the first moments.

At byte 164 of the status block there are seven counters of the relay, 32 bits, little-endian: PC too slow, serial overruns cleared, interrupts crossed, nothing ready, unknown frames, frames received, SPI errors cleared.
Display 01-91 has only the first six.

## Orders to the panel

For [`display/remote.c`](../display/remote.c), display 01-93. Tested on the radio with `radio/test_panel.py`. [`viewer/remote.py`](../viewer/remote.py) builds the messages.

Use `FT4222_SPIMaster_SingleReadWrite` instead of `SingleRead` and fill the bytes you write with the same 16-byte message, over and over. Four 32-bit words, little-endian:

| Word | Contents |
|---|---|
| 0 | the letters `R710` |
| 1 | bits 0..15 x (0 to 799), bits 16..30 y (0 to 479), bit 31 finger on the screen |
| 2 | bits 0..15 key code or 0, bits 16..23 knob (1 dial, 2 FUNC, 3 STEP) or 0, bits 24..31 steps, with sign |
| 3 | bits 0..7 number, bits 8..31 checksum of words 1 and 2 and the number |

- **It says how things are, not what happened.** A key is down while the messages say so. Keep each state for 80 ms or more, and a second for a long press.
- A knob turns once for each **new** number. After a silence, the first number is only noted.
- Key codes go from `0x303` to `0x312`; the names are in `remote.py`. The others are ignored.

**Is it there?** At byte 192 of the status block, or 3,104 of Yaesu's: `RC01` for orders to the panel, `RC02` for a screen in the old format too, `RC03` for [files](#a-file-to-the-sd-card) too, `RC04` for [the screen](#the-screen) as it is here.
The next four bytes count the messages accepted.

x, y and the key codes leave free bits: 10..15 and 25..30 of word 1, and 10..15 of word 2. In that order, lowest first, they hold 18 bits with what the PC wants to look at (`look` in `remote.message`):

| Bits | Contents |
|---|---|
| 0 | the screen is wanted |
| 1..3 | another number: send all of it again |
| 4..5 | another number: something is missing from packet number 6..13 on, send again what went since then |
| 14 | a file is coming |

## The screen

From [`display/screen.c`](../display/screen.c), display 01-9A. [`viewer/screen.py`](../viewer/screen.py) puts it together: `screen.py PICTURE.png` takes one picture.
Display 01-94 and 01-95 sent it in another, much slower way, which this viewer no longer reads.

800 x 480 dots, RGB565, in three layers: background; scope, meter and frequency; menus and popups. Only rows that changed come, in packets between the other blocks. Little-endian:

| Bytes | Contents |
|---|---|
| 0..3 | the letters `SCR2` |
| 4..5, 6, 7 | size of the packet, its number, 0 |
| 8..11 | check: the sum of the words after it, XOR the sum of its running sums |
| 12..13, 14..15 | rows that the radio has looked at so far; its clock, in steps of 10 ms |
| 16..55 | the opaque windows of layers 2 and 3, 20 bytes each. In them black is black; elsewhere it is transparent |
| 56... | records, until the end. Each one starts with a word whose bits 0..1 say what it is |

**A row** (bits 0..1: its layer, 0 to 2):

| Bits | Contents |
|---|---|
| 2..10 | which row |
| 11..20 | how many new colours follow, 16 bits each, filled up to 4 bytes |
| 21..31 | how many tokens follow, a byte each; after them, which colour each one uses, 2 bits each from the lowest; all filled up to 4 bytes |

The low 6 bits of a token are a length: 0 to 47 are 1 to 48 dots, 48 to 63 are 50, 100, ... 800. The high 2 bits:

| | The next dots are |
|---|---|
| 0 | as in the row before in this packet; black in the first one |
| 1 | all of one colour |
| 2 | a colour each |
| 3 | as they were in this row until now |

The 2 bits of a colour: 0 is the last colour used in this packet, 1 the one before, 2 the one before that, 3 the next new one. The one chosen becomes the last. All three start as black.

**A block of rows that were already sent** (bits 0..1: 3), two words. Most of a waterfall is this: it has only moved down.

| Bits | Contents |
|---|---|
| 2..10, 20..31 | first row, and how many more |
| 11..12 | layer |
| 13, 14..19 | each row, one after another, takes the contents of the row this far above it: 0 what that one is now, 1 what it was before its last change |
| second word | the sum of the numbers of those rows, to check |

The number of a row is a hash of its dots: `numbers()` in `screen.py`, `row()` in `screen.c`. If the sum is different or something is missing, ask for it again with the `look` bits.

**A busy link adds a byte now and then.** With the I/Q on, some packets come with one byte too many inside. Instead of asking again, `mend()` in `stream.py` looks for the byte that makes the check right when it is taken out.

## A file to the SD card

For [`display/file.c`](../display/file.c), display 01-95 or later. [`viewer/sdcard.py`](../viewer/sdcard.py) does all of it: `sdcard.py FT-710_xxx_Vnnnn.SFL`.

Ask with bit 14 of the look bits until the answer says the radio listens. From then on, instead of messages, repeat the same frame without gaps until the answer has its number; then the next one. 16,404 bytes, little-endian:

| Word | Contents |
|---|---|
| 0 | the letters `FILE` |
| 1 | bits 0..7 command, 8..15 number (1 to 255, different from the last), 16..31 bytes of data |
| 2 | argument |
| 3, 4 | sum of words 1, 2 and the data; sum of its running sums |
| 5... | 16,384 bytes of data, zeros after the end |

| Command | Argument | Data |
|---|---|---|
| 1 open | size of the file | its name |
| 2 write | where this piece goes | the piece |
| 3 close | 0 | the two sums of the whole file. The radio reads it back from the card before it answers |
| 4 remove | 0 | the name |
| 5 leave | 0 | none |

The answer is 8 bytes after `RC03` or `RC04`: number of the last frame done, error, mode (0 not listening) and a zero byte; then the bytes written or checked, 32 bits.
Errors: 1 name not allowed, 2 no card or no such file, 3 out of order, 4 cannot be written, 5 what is on the card is different, 6 silence for 5 s. After an error the file is removed.
