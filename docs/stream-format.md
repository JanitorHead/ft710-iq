# Stream format

How to use the I/Q from your own program. [`viewer/stream.py`](../viewer/stream.py) implements all of it and needs only numpy.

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

For [`display/remote.c`](../display/remote.c), display 01-93. Simulated with Yaesu's real firmware, not on a radio yet. [`viewer/remote.py`](../viewer/remote.py) builds the messages.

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

**Is it there?** `RC01` at byte 192 of the status block, or 3,104 of Yaesu's. The next four bytes count the messages accepted.
