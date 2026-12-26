# Janjanbi firmware on NuttX

Decided on 2026-12-26: this board runs Apache NuttX. `../Janjanbi_devboard/` (Arduino) stays unchanged as a reference.
Status, 2026-12-26: milestones 1 and 2 are written and build with NuttX 13.1.1 (about 282 KB). **Never run on a board.**

## Build on GitHub
Every push that changes this folder is built by `.github/workflows/nuttx.yml`. Open the run under Actions and download
`janjanbi-nuttx`. It holds `nuttx.bin`, which is written to flash address 0x0.

## Build, on Linux (x86-64)
Copy this folder to a path without spaces. Allow about 30 GB of disk (estimate) and an internet connection.

    sudo apt install build-essential git curl python3-venv xxd kconfig-frontends
    ./build.sh
    ./build.sh flash /dev/ttyACM0

`build.sh` runs the logic tests, puts NuttX, the compiler (515 MB download) and the flashing tool in `work/`, then builds.
Everything stays in this folder. If flashing is refused, add your user to the `dialout` group and sign in again.
To enter flashing mode by hand: hold BOOT on the SuperMini while plugging in USB.

## First test on a board
Start on USB. Open the console with `picocom /dev/ttyACM0` and type `janjanbi` for the commands.
1. `janjanbi status`: compare the supply voltage with a multimeter. `dmesg` shows start-up errors.
2. Red wave on the strip. Then `janjanbi color 255 255 255`: measure the current, expect at most about 1 A.
3. Hold the button 3 s: the strip goes dark, and power goes off on release.
4. On battery, with no USB: hold to switch on, keep holding 10 s, release. It must stay on.
5. On battery: leave it on for some minutes, then switch off with the button. This checks that nothing waits for a PC.

## Files
- `boards/janjanbi/`: pins, latch at start-up, devices, `configs/main/defconfig`
- `apps/janjanbi/`: `logic.c` makes the decisions, `janjanbi_main.c` connects them to the hardware
- `tests/`: tests for `logic.c`

## NuttX traps this code avoids (13.1.1)
- The example GPIO code drives outputs low at start-up. Here that would switch the board off.
- ADC channels 1 to 3 are on by default, and they are the strip, a free pin and the button. Channel 4 is the latch. Only channel 0 may be on.
- With the USB console and no PC, the system log waits forever. The log goes to memory instead, and the control task never prints.
- The strip driver miscounts positions in partial updates, so every frame writes the whole strip.

## Base
NuttX and nuttx-apps, both at tag `nuttx-13.1.1`. A custom board outside the NuttX tree, based on its `esp32c3-devkit`,
plus one application. NuttX itself is not modified, so updating it stays simple.

| Board function | Pins | NuttX 13.1.1 source |
|---|---|---|
| Power latch | GPIO4 | `esp_gpio.c`, set high in the board's start-up code |
| Button and touch | GPIO3 | `esp_gpio.c` |
| Battery voltage, divided by 4 | GPIO0, ADC1 channel 0 | `esp_adc.c` |
| WS2812 strip | GPIO1 | `esp_rmt.c`, `esp_ws2812.c` |
| MAX98357A sound | GPIO5 data, 6 bit clock, 10 word clock | `esp_i2s.c`, `audio_i2s.c` |
| LSM6DS3TR-C motion, address 0x6A | GPIO7 SDA, GPIO8 SCL | `esp_i2c.c`, `lsm6ds3trc_uorb.c`; no interrupt line needed |
| Console | USB | `esp_usbserial.c` |
| Wi-Fi, Bluetooth LE | | `esp_wlan_netdev.c`; example configurations `sta_softap`, `ble`, `nimble` |
| Wi-Fi updates | | MCUboot, example configuration `mcuboot_update_agent` |

"Source" means the driver exists in that release. None has been tried on this board.

## Rules from the hardware
1. Set the latch first thing at start-up. The user holds the button until then.
2. GPIO3 is a plain input, with no pull-up or pull-down. The internal pull-down would hide the button.
3. Ignore the button until it has been released once after start-up, so a long power-on press does not switch off again.
4. Power off: strip and sound off, wait for release, then latch low. On USB the chip keeps running: a new press must set the latch again.
5. Strip limit: 1000 mA by default, 1200 mA at most. F3 holds 1.5 A.
6. Low battery: power off at about 3.5 V, averaged. The SS34 is fitted, so Wi-Fi peaks need about 3.9 V (calculated). Prefer Bluetooth
   on battery or lower Wi-Fi power. Measure both limits.
7. GPIO20 cannot report USB, because U4 is not fitted.
8. Sound at 32 kHz with peaks at -6 dBFS or lower. The amplifier does not support 22.05 kHz.
9. No open Wi-Fi network and no updates without a password.

## Milestones
1. Start-up, latch, button, power off, USB console (written)
2. Battery reading and cutoff, strip with current limiter (written)
3. Sound: 32 kHz output, recorded sounds (the IMA ADPCM decoder in `audio_player.h` is plain integer code), then tones and mixing
4. Motion sensor
5. File storage and Wi-Fi updates
6. One command set, over Bluetooth LE and Wi-Fi, for the app

Each milestone is built, then tried on hardware before the next.

## Flash, 4 MB
NuttX's default MCUboot layout: two application slots of about 1.3 MB, 256 KB scratch, 1 MB storage. Close to the Arduino layout.
Main risk: Wi-Fi, Bluetooth, sound and lights must fit in one slot. Measure a bare Wi-Fi plus Bluetooth build early.

Sources: [NuttX ESP32-C3](https://nuttx.apache.org/docs/13.0.0/platforms/risc-v/esp32c3/index.html), [NuttX 13.1.1 source](https://github.com/apache/nuttx/tree/nuttx-13.1.1)
