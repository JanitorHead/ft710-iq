# Flashing and risks

> [!WARNING]
> You can end up with a radio that neither receives nor transmits. Nobody here can fix it for you. This has been done on **one** radio.

The patches for FPGA v13 and display 01-9A are in [`patches/`](../patches/). v13 has run on that radio for some days and the display for **hours**. Read this page first and judge the risk.

## What can go wrong

**The FPGA writes its own flash with whatever logic it is running.** That is the root of the risk:

| Situation | Can the SD card repair it? |
|---|---|
| Our image starts, but the scope or the I/Q is wrong | yes: flash Yaesu's file again |
| Power fails while flashing, or the image does not load | probably: there should be a fallback image at address 0, but nobody has read it |
| The image starts, but the part that talks to the radio or writes the flash is broken | **no.** Open the radio and use its JTAG connector (J2001, "SDR") |

Without that FPGA there is no reception, scope or transmission. The JTAG way (load Yaesu's image into the FPGA's RAM, then flash it from there) has **not been tried** by us.

**The display** keeps the previous version in a second bank, and has a recovery screen: power on holding **DNR + A/B + QMB**. Two owners of other modified firmware have used it with success.

## What was done to lower the risk

- At power-up the FPGA image matches the original on every output pin and every clock, receiving and transmitting, in the simulation of the whole chip.
- Yaesu's own update sequence was simulated on the modified image, cold and after using the fast link: it erases, writes and verifies Yaesu's blocks correctly. Three blocks of 537 were simulated.
- **On the radio**, modified images have been replaced by newer ones from the SD card several times (v8 to v13). Going back to Yaesu's own image has been simulated, not done.
- **It transmits on the radio:** FPGA v13, CW up to 50 W and SSB up to 25 W, on seven bands from 80 to 10 m. Power, SWR and ALC read as usual, and distant receivers saw a clean signal down to about 30 dB below it.
  With display 01-95, and the code that sends the screen was different then, CW up to 50 W on 80 and 40 m, with the I/Q and the screen over USB on all the time: neither stopped.
- The boot code, the bank switching and the updater of the display are byte for byte Yaesu's.
- The new code does nothing until register `0x2E` turns the stream on.

## Not tested

- **Transmitting with display 01-9A:** this version has only received so far. Nothing in the transmit path was changed in any of them, and nobody has looked at the signal with a spectrum analyser.
- More than ten minutes of continuous streaming at a time.
- Any other radio, region or firmware version.
- The JTAG recovery.

## If you flash it

The patches hold only what changes, not Yaesu's firmware. You make the files for the SD card from Yaesu's own download, and the script stops if it is not the exact version:

```
git clone https://github.com/Reid-n0rc/FT-710_Firmware upstream      # its tools read and write the update files
python3 patch.py apply YAESU_DOWNLOAD.zip patches/FT-710_SDR_V0193.patch card/
python3 patch.py apply YAESU_DOWNLOAD.zip patches/FT-710_DISPLAY_V019A.patch card/
```

Display 01-9A also works on its own with Yaesu's FPGA, and gives the screen, files to the SD card, keys and knobs from the PC. That has been simulated, not tried on a radio.

1. Have Yaesu's original files for **exactly** MAIN V01-12, DISPLAY V01-08 and SDR V01-04 on another card, and a backup of your settings.
2. A steady power supply. **Disconnect the antenna and do not touch any control:** with a moving S-meter the update failed at once with `UPDATE ERROR` and nothing written. With the antenna off, it worked.
   Turning the RF gain down to zero (CAT `RG0000;`) also keeps the meter still, with the antenna on: every version since 01-94 went in that way.
3. Tick only the files you are changing. The FPGA and display images of one release go together.
4. Our files are named `V019x`, above Yaesu's numbers. The version is in hexadecimal: SOFT VERSION shows 01-9A, and CAT answers `VE1019:;`, because it has no letters. With both in the folder the radio picks ours, so to go back leave only Yaesu's.
5. From 01-95 on, the next files can go in [over USB](../README.md#new-firmware-without-touching-the-sd-card), without taking the card out.
6. Check reception before anything else. Make the first transmission at low power into a dummy load.

## Key combinations at power-up

From the display's code. The manual does not mention them.

| Keys | Effect |
|---|---|
| DNR + A/B + QMB | recovery. Do not turn the dial there: after four steps the next update would write the **loader** |
| FINE/FAST + STEP/MCH | **clears the settings** |
| QMB + NAR + BAND | **factory calibration** |
| FINE/FAST + MODE | **changes the region** |
