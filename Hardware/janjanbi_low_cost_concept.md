# Janjanbi spin-off: concept for a 5 to 10 board batch

> **Status:** proposal, revised 2026-12-26. No schematic yet, nothing built. Prices are in US dollars on that date, without shipping or tax.

**What the owner asked for:** 5 to 10 boards assembled locally, a cheap plug-in module with USB-C for data and power, easier audio streaming
than on the C3, and firmware on NuttX.

## 1. Recommendation

Replace the C3 SuperMini with a **USB-C "D1 Mini" ESP32 module** (original ESP32, about 39 x 31 mm). Keep the rest of the current circuit,
including the MAX98357A. At this quantity, cheaper chips save a few dollars in total and add design risk.

It is the only cheap option here whose radio can receive music from a phone like a normal Bluetooth speaker.
**On NuttX this still has to be proven.** Section 3 has the test, which needs no new hardware.

| Per board, at 10 boards | Price |
|---|---|
| Parts on the carrier, same as today | $3.08 |
| Module, two eBay listings before shipping | $2.81 to $4.45 |
| **Total** | **about $5.90 to $7.50** |

Not included: bare board, strip terminal, touch board. With a C3 SuperMini the same total is about $4.20 to $5.80.

## 2. Modules compared

| | C3 SuperMini (today) | S3 SuperMini | **D1 Mini ESP32, USB-C** |
|---|---|---|---|
| Listed price | $1.20 to $2.70 | $4.00 to $6.40 | $2.81 to $4.45 |
| Size | 22.5 x 18 mm | about 23.5 x 18 mm | about 39 x 31 mm |
| Processor | 1 core, 400 KB memory | 2 cores, 512 KB + 2 MB | 2 cores, 520 KB |
| USB-C data | built into the chip | built into the chip | through a converter chip on the module |
| Music over Wi-Fi | possible, little room | **best** | good |
| Phone sees it as a Bluetooth speaker | never, no such radio | never, no such radio | **radio can; NuttX work needed** |
| App control over Bluetooth LE | yes | yes | yes |

**If music over Wi-Fi is enough, choose the S3 SuperMini.** It is the same size as today's module and has the most room for buffering.

## 3. Audio streaming on NuttX

| Way to stream | State on 2026-12-26 |
|---|---|
| Phone to board, as a Bluetooth speaker (A2DP) | NuttX added the needed software (Bluedroid) on 2026-12-02. It is **not in 13.1.1**, the release we use |
| Uncompressed sound over Wi-Fi | NuttX's player can stream over HTTP, and its ESP32 sound example turns this on |
| MP3 radio over Wi-Fi | The player only reads MP3 headers. A decoder library (libmad) is available, but we must connect it |

**What is missing for the Bluetooth speaker**
1. NuttX documents Bluedroid for a separate Bluetooth chip, and its only example runs on a PC. Nobody is shown using it with the ESP32's own radio.
2. NuttX starts the ESP32's radio in Bluetooth LE mode only, and is set for zero classic connections. Both settings must change.
3. The ESP32 driver uses NuttX's general Bluetooth interface, which can appear as the device Bluedroid expects. So the pieces should
   connect. **This comes from reading the code, not from a test.**
4. Memory is the largest risk. The defaults give each of its tasks at least 8 KB, and this module has no extra memory.

**Test it before drawing the board.** An Echoes V1 board already has an ESP32 and a MAX98357A:
1. Build current NuttX with Bluedroid for the ESP32. Check that it fits in flash.
2. Start it on the Echoes board and see whether a phone finds it.
3. Play music for 10 minutes and note gaps and free memory.

If it fails at step 1 or 2, use Wi-Fi streaming and choose the S3 module instead.

**One radio job at a time:** Bluetooth speaker or Wi-Fi, switched by restarting, as Echoes does.

## 4. Pins

These are the Echoes V1 pins, so the firmware tested there also fits this board.

| GPIO | Use |
|---|---|
| 16, 17, 18 | sound: data, bit clock, word clock |
| 25 | light strip |
| 21, 22 | motion sensor: SDA, SCL |
| 4 | button and touch |
| 13 | power hold |
| 36 | battery voltage, divided by 4 |
| 1, 3 | USB converter, leave free |
| 0, 2, 5, 12, 15 | leave free, they are read at start-up |

## 5. Changes to the circuit

| Part | Change |
|---|---|
| Module | new footprint, on pin headers. Parts can go underneath |
| Supply diode D6 (SS34) | **fit the low-loss U4 (LM66100) instead.** Echoes has restarted from voltage dips when playback started at about 3.5 V, and the diode loses another 0.4 V |
| U4 status signal | gives USB detection, if wired to a free pin |
| Sound, motion, charger, power switch, touch header, strip | same as today |

## 6. Check on a real module before layout

- [ ] It says WROOM-32, not S2 or C3, and has 4 MB or more
- [ ] Pins 4, 13, 16, 17, 18, 21, 22, 25 and 36 reach the headers
- [ ] Exact size and header spacing. D1 Mini copies differ
- [ ] It charges from a C-to-C cable. Some cheap modules lack the two resistors this needs
- [ ] What sits between USB and the 5V pin: the charger takes up to 1 A through it
- [ ] The 3.3 V regulator stays stable while Bluetooth plays

Buy one or two first, then the rest from the same seller.

## 7. Kept for later: larger quantities

- **Certified module soldered on:** ESP32-C3-WROOM-02-N4, $2.19 at 100, has an ANATEL certificate on Espressif's site.
- **Cheaper sound chip:** NS4168, $0.45 against $0.82 at 100. Same I2S signals.
- **C3 firmware size, measured in test builds:** Wi-Fi and Bluetooth LE together take 1.15 MB of a 1.38 MB update slot.
  NuttX 13.1.1 needed four fixes to build with both on: the include path `esp_coex/include/private`, the argument
  `COEX_STATUS_GET_WIFI_BITMAP` in `coex_status_get()`, declarations in the board start-up file, and the function `coexist_printf`.
- **STM32:** the wireless ones have no Wi-Fi, and the chip alone costs $5 to $9.

## Sources

- [NuttX Bluedroid documentation](https://nuttx.apache.org/docs/latest/applications/wireless/bluedroid/index.html); NuttX source at `nuttx-13.1.1` and current `master`
- Modules: [D1 Mini, $4.45](https://www.ebay.com/itm/204472379663), [D1 Mini, $2.81](https://www.ebay.com/itm/296318650063), whose USB connector type is not confirmed, [S3 SuperMini comparison](https://qualityrcparts.com/supermini-vs-xiao-esp32/)
- Carrier parts: LCSC prices for 10 boards. Echoes voltage dips: `docs/battery-24h-2026-12-02.md` in its firmware folder
