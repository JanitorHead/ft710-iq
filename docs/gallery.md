# Gallery

The same signals, seen with the scope data Yaesu sends to the PC and with the [raw I/Q](../README.md#the-raw-iq). Recorded on the radio, on 40 m and around 7.3 MHz.

In this mode the radio sends both together, so the two sides of every picture are **the same seconds of the same recording**, drawn by the same code.
The strip on top is the whole span the radio is watching, and the box is the piece shown below it.

- [200 kHz](#200-khz-span-253-hz-per-point-becomes-95) · [100 kHz](#100-khz-span-126-hz-per-point-becomes-48) · [50 kHz](#50-khz-span-63-hz-per-point-becomes-48) · [faster instead of finer](#or-faster-instead-of-finer-30-rows-per-second-become-120) · [500 kHz and 1 MHz](#500-khz-and-1-mhz-finer-but-not-by-as-much) · [10 kHz and below](#10-khz-span-and-below-hardly-any-difference)
- [The viewer](#the-viewer) and [its colours](#its-colours)

## 200 kHz span: 253 Hz per point becomes 9.5

An AM station with somebody talking, one thirtieth of what the radio is receiving. Every curved line on the right is a harmonic of the voice.

![200 kHz span, 7 kHz of it: a voice](img/span200_voice.webp)

## 100 kHz span: 126 Hz per point becomes 4.8

A voice on an AM station. Yaesu's data shows that there is something. The I/Q shows every harmonic of the voice, going up and down with it.

![100 kHz span, 4 kHz of it: a voice](img/span100_voice.webp)

The station next to it, with music: held notes, one line each.

![100 kHz span, 5 kHz of it: music](img/span100_music.webp)

## 50 kHz span: 63 Hz per point becomes 4.8

![50 kHz span, 3 kHz of it: a voice](img/span50_voice.webp)

![50 kHz span, 4.5 kHz of it: music](img/span50_music.webp)

Two CW stations 600 Hz apart, in the quiet end of 40 m:

![50 kHz span, 1.6 kHz of it: CW](img/span50_cw.webp)

## Or faster instead of finer: 30 rows per second become 120

The PC chooses, because it has the samples. One second of a 100 kHz span:

![100 kHz span, 12 kHz of it, one second: 30 rows against 120](img/speed_span100.webp)

## 500 kHz and 1 MHz: finer, but not by as much

There is no room in the cable for all the samples, so they come in bursts: 203 Hz per point instead of 632, and 610 instead of 1,264. Noise is smoother and the weak carriers between stations show.

![500 kHz span, 30 kHz of it](img/span500.webp)

![1 MHz span, 70 kHz of it](img/span1000.webp)

*From 200 kHz up these are from FPGA v13. While its I/Q is on, Yaesu's own data comes 15 times a second instead of 30, and that is what the left side shows.*

## 10 kHz span and below: hardly any difference

Yaesu's own data is already fine there: 13 Hz per point at 10 kHz, 2.5 at 2 kHz. A good viewer is most of the difference. An SSB QSO:

![10 kHz span, 3 kHz of it: SSB](img/span10_ssb.webp)

## The viewer

| | |
|:---:|:---:|
| ![FT8](img/viewer_ft8_5.webp)<br>**FT8 on 7.074 MHz**, 5 kHz, 1.6 Hz per point | ![SSB](img/viewer_ssb10.webp)<br>**An SSB QSO on 7.142 MHz**, 10 kHz |
| ![Broadcast](img/viewer_bc50.webp)<br>**Broadcast stations**, 50 kHz, 77 rows/s | ![1 MHz](img/viewer_w1000.webp)<br>**1 MHz at once**, in bursts |

## Its colours

**Look → Color** changes the whole display. From top to bottom: *Blue*, *Thetis* and *AnanSmart*; there are also *Fire* and *Greys*. With any of them, **Color by strength** (key S) gives the spectrum the colours of the waterfall:
the stronger the signal, the hotter; in the last one it is on. Same seconds of 40 m in the three.

![The same signals with three sets of colours](img/viewer_colors.webp)
