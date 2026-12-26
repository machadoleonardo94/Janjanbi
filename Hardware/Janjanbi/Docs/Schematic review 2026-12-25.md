# Schematic review, 2026-12-25 (schematic saved 09:06)

Follows `Audit 2026-12-25.md`. Schematic only; the board file still matches the old schematic.
Nothing here was measured on hardware. "Calculated" and "datasheet" are marked.

## Result

| Level | Item | Action |
|---|---|---|
| **Stop** | Q3 lets USB 5 V into `V_REG`, and from there into the battery | Replace Q3 and R20 with LM66100 (below) |
| **Fix** | Button fix is not in this schematic (R1 2.2k, R3 100k, R19, D10 are still the old circuit) | Apply the button fix from the audit |
| **Fix** | R31 is 1M; the audit calls for 634k | Change value |
| **Fix** | No capacitor on `+5V` for the charger | Add 10 uF from `+5V` to GND, near U2 |
| **Fix** | Echoes' strip budget goes up to 2000 mA, F3 holds 1.5 A | Default 1000 mA, maximum 1200 mA on Janjanbi |
| Note | R21 uses the plain 0805 footprint, the other resistors use HandSolder | Make it match |
| Note | The drawing still says "1S 500mA charger" | Now about 1 A |

ERC: 45 messages, 8 errors, the same 8 errors as before. The parts you added bring only library/pin-type warnings.

## 1. Blocking USB

**Why Q3 does not block.** Its gate is held at GND, so it is on whenever either side has voltage, and a
MOSFET that is on conducts both ways. USB 5 V reaches `V_REG`, then the battery through Q1 (its body
diode, or its channel when latched). That bypasses the TP4056, so nothing limits current or stops at 4.2 V.

**Why moving the gate does not help.** The gate would need a "USB present" signal. The SuperMini 5V pin is
USB VBUS itself, and it is also Q3's output, so on battery the same node would switch Q3 off.

**Fix: LM66100DCKR** (LCSC C2869734, SC-70-6). It is a PMOS plus the comparator that is missing here.
KiCad symbol `Power_Management:LM66100DCK`, footprint `Package_TO_SOT_SMD:SOT-363_SC-70-6`.

| Pin | Name | Connect to |
|---|---|---|
| 1 | VIN | `V_REG` |
| 2 | GND | GND |
| 3 | CE | `+5V` (this makes it block) |
| 4 | N/C | GND or open |
| 5 | ST | GND, or see "USB detection" |
| 6 | VOUT | `+5V` |

Delete Q3 and R20.

| Situation | What happens |
|---|---|
| Battery, latched on | `+5V` starts at 0, CE is low, it turns on. Drop 0.03 V typical, 0.05 V worst case at 335 mA (calculated from 91 / 140 mOhm) |
| USB plugged in | `+5V` rises above `V_REG`; it turns off by 80 mV difference at most. Leakage 0.5 uA max at 25 C |
| USB, latch off | `V_REG` stays at 0; the C3 and charger run from USB |
| USB unplugged | `+5V` falls 0.08 to 0.25 V below `V_REG`, it turns on again |

Limits: 1.5 A continuous, 1.5 to 5.5 V. Turn-off time was not found, so check `V_REG` with an oscilloscope
while plugging USB in. One LCSC page snapshot marks the part "not recommended for new designs"; look at the
live page before ordering. Alternative: MAX40200AUK+T (C2649430, 1 A, SOT-23-5), pinout not checked.

**USB detection (optional).** ST goes low while the chip blocks. ST to GPIO20 (free) with 100k to `+3.3V`
gives the firmware "USB present" while the board is latched on.

### What the SuperMini schematic shows

From the schematic published by mischianti.org; clones may differ:
- the 5V pin is VBUS, with no diode in between, so the 1 A charge current does not cross the module's diode;
- a BAT60J diode sits **after** the 5V pin, ahead of the ME6211 3.3 V regulator;
- both CC pins have 5.1k resistors, so USB-C chargers recognise it.

Two consequences:
1. On battery the C3 still loses that diode's drop plus the regulator's. Estimate: Wi-Fi peaks need about
   3.5 V at the battery. Measure it, and set the firmware cutoff from the result.
2. While the board runs on battery, battery voltage is present on the USB connector. A USB-C to USB-C charger
   expects 0 V before it switches on and may not start charging until the board is off. USB-A to C is not
   affected. Test it with the first board.

Check on your module: continuity between the USB connector's VBUS and the 5V pin should read a short.

## 2. Fuse and charge current

**F3 = Brightking SMD1210B150TF/16, 16 V, 1.5 A.** Its trip current was not found; a sister part trips at 3 A.
It protects against a shorted strip. Between 1.5 A and about 3 A it may never trip, and it holds less when
hot, so **firmware does the limiting**. It does not cover the amplifier or the battery wires.

Echoes already has the limiter: `_led_ceiling_clamp()` in `led_config.h`, 60 mA per LED at full white.

**R21 = 1.2k gives about 1000 mA.**

| Point | Value | Verdict |
|---|---|---|
| R8, 0.22 ohm (C2683384, listed as 1 W) | 0.22 W | Good, and takes heat off U2 |
| U2 heat | about 1.1 W at 3.7 V, 1.8 W at 3.0 V | Will throttle on a flat cell; needs copper and vias in layout |
| USB current | about 1.35 A with a Wi-Fi peak | Needs a 1.5 A or better source |
| `+5V` tracks | 0.5 mm carries 1.45 A at +10 C; there is one single via | Widen, at least 2 vias, in layout |
| Cell | 1 A charge | Must allow it: 1000 mAh at 1C, better 2000 mAh |

With the board on, its load is taken from the charge current. Above roughly 100 mA of load the TP4056 may
never report "full".

## 3. Sound effects

### Recommended design

One I2S output that always runs at **32 kHz**, fed by a small mixer with two kinds of source:

1. **Synthesised tones** for buttons, motion and status: Echoes' cue engine.
2. **Recorded sounds** as IMA ADPCM WAV from LittleFS: the existing Janjanbi player.

A fixed rate avoids restarting I2S for each file, which today's player does whenever the rate changes.
32 kHz is supported by the MAX98357A. **22.05 kHz is not**, and it is the current converter default.

### Capabilities

| | |
|---|---|
| Recorded, 32 kHz ADPCM | about 65 s in the present 1088 KB |
| Recorded, 16 kHz ADPCM | about 130 s |
| Dropping the second update slot | adds 1472 KB, about 90 s more at 32 kHz, but loses Wi-Fi firmware updates |
| Tones | almost no storage |
| Simultaneous sounds | 1 today; 4 is a sensible mixer target (not written, not timed) |
| Loudness at 3.7 V | about 1.7 W into 4 ohm, 0.86 W into 8 ohm |
| Not possible | Bluetooth music (no Classic radio), microphone |
| Not advised | MP3 or web radio: no PSRAM, one core |

Quality test on four Echoes voice cues (signal to coding noise, higher is better):

| | 16 kHz | 32 kHz |
|---|---|---|
| Demon King | 29 dB | 32 dB |
| Sandrone | 19 to 20 dB | 28 to 31 dB |

So use 32 kHz for characters, and 16 kHz only for long recordings. The mixer doubles 16 kHz to 32 kHz.

Echoes voice packs converted to ADPCM (calculated):

| Pack | Length | 16 kHz | 32 kHz |
|---|---|---|---|
| Distorted Echo | 10.9 s | 89 KB | 177 KB |
| Demon King | 16.7 s | 136 KB | 271 KB |
| Sandrone | 20.6 s | 167 KB | 333 KB |
| Silvio Santos | 70.3 s | 569 KB | 1138 KB, does not fit |

The first three fit together at 32 kHz (781 KB).

### What carries over from Echoes

| Part | Verdict |
|---|---|
| Tone patterns and `cue_voice_render()` | Yes: integer maths, sine table built once |
| Voice pack idea and cue names | Yes, reading LittleFS instead of the SD card |
| Strip limiter | Yes, with the lower maximum |
| `cue_mix()` and I2S output code | No: tied to Bluetooth and the old I2S driver. Janjanbi uses the new one; do not mix them |
| ESP32-audioI2S (MP3/AAC/FLAC) | No |
| SD card features, Bluetooth | No: hardware is not there |
| The whole image | No: about 2.2 MB, a Janjanbi slot is 1472 KB. Port features one at a time |

### Loudness

At 9 dB gain and 3.7 V the amplifier clips above about -8.8 dBFS. Default volume 180 takes off 3 dB.
Echoes cues peak at -6 dBFS, so they reach -9 dBFS: just clean. The Janjanbi converter normalises to
-1.5 dBFS, which reaches -4.6 dBFS and **clips**. Set the converter to -6 dBFS and 32 kHz.
Reserve further headroom when several sounds play together, or limit the sum in the mixer.

### Checked

`tools/verify_codec.py` was run: all 24 test files decode exactly as ffmpeg does. That checks a Python copy of the
algorithm, not the C++ on the chip. No sound has been played on hardware, and the firmware does not link on
this PC because Windows Device Guard blocks one toolchain program.

## Not checked

LM66100 turn-off time and full maximum ratings; F3 trip current; exact battery cutoff; mixer CPU load;
size of Echoes features on the C3; your actual SuperMini against the published schematic.

## Sources

- LM66100: ti.com/document-viewer/lm66100/datasheet, lcsc.com/product-detail/C2869734.html
- F3: lcsc.com/product-detail/C269167.html (sister part C269165.html)
- R8: lcsc.com/product-detail/C2683384.html
- SuperMini: mischianti.org/wp-content/uploads/2025/07/esp32-c3-supermini-schematics.pdf

---

# Update, schematic saved 15:01

- **D6 = SS34** (C8678) replaces Q3/R20 and is the right way round. The **Stop** above is closed: USB no longer
  reaches `V_REG`, apart from the diode's small leakage.
- **F3** is in place.
- Remaining fixes were merged and are now in the main schematic. The board is not updated yet.

| Merged change | Detail |
|---|---|
| Button fix | R1 100k, R3 470k, D11 B5819W (C8598) in, R19 and D10 out, new net `WAKE` |
| U4 LM66100 (C2869734) | Alternate to D6, same two nets, marked "do not populate" |
| U4 ST to GPIO20 | USB detection when U4 is fitted; use `INPUT_PULLUP`, low = USB present |
| C4 10 uF (C15850) | `+5V` to GND, place near U2 |
| R31 | 634k, C235071; its LCSC field held "1" |
| R21 | HandSolder footprint like the others |
| Notes on the drawing | "1S 1A charger", "Rbias 634k" |

Checked: the netlist differs from the 15:01 one only by these changes. ERC 41 messages against 44, 6 errors against 8, none new.
Firmware must read the button with `INPUT`, not `INPUT_PULLDOWN`.

**Fit D6 or U4.** To fit U4, clear its "do not populate" and set it on D6.
With only D6 fitted, GPIO20 reads high all the time, so the firmware cannot detect USB.

**Cost of the SS34:** it drops roughly 0.3 V, and the module has a second diode behind the 5V pin. Estimate: Wi-Fi peaks
need about 3.8 V at the battery with SS34, against about 3.5 V with LM66100. Bluetooth-only use should be easier. Measure both.

## App control (later)

No board change is needed; the C3 has both radios.

| Link | Use it for |
|---|---|
| Bluetooth LE | Finding the board, everyday control, entering the Wi-Fi password |
| Local Wi-Fi | The same control, plus sound uploads and firmware updates |

- The C3 has Bluetooth **LE** only: control works, music streaming does not. iPhone and Android both support LE.
- Both radios share one antenna and take turns. Espressif lists the combination as supported. Its NimBLE plus Wi-Fi example
  leaves about 178 KB of memory free before tuning; Janjanbi itself has not been measured.
- Use NimBLE, not Bluedroid: it needs less flash and memory.
- The Echoes app (Android, Capacitor) is a good base: its link is one replaceable function in `transport.ts`.
  It has no Bluetooth control today, so that link would be new.
- Define **one command set** in the firmware (sound, volume, lights, power, status) and let both links call it.
- Set a pairing step and passwords first. The current firmware opens a Wi-Fi network and accepts updates without a password.
- Firmware size is the main risk: 1472 KB per slot must hold Wi-Fi, Bluetooth, sound and lights. Build a bare
  Wi-Fi plus NimBLE test early to see what is left.

Sources: docs.espressif.com (ESP32-C3 RF coexistence; BLE overview; ESP-Techpedia RAM usage).

---

# Update: touch module, D11 becomes R19 = 1k

What the Echoes boards do with the touch output (from their schematics):

| Board | Touch output to the button line | Button while the touch module is plugged in |
|---|---|---|
| V1 (`Echoes_of_Termina`) | direct | Does not work; the firmware says so in `main.cpp` |
| V2 (`Echoes_V2`) | R13 330 ohm + **D9 1N4148W** in series | Works |
| V3 and V3.1 (`Marajoara`) | R13 330 ohm + **D10 1N4148W** in series | Works |

Echoes needs the diode because its button reaches the shared line through 2.2k, too weak to overcome the touch output,
which drives low when idle. On Janjanbi BT1 now connects `+BATT` straight to `WAKE`, so a resistor is enough.

**R19 = 1k (C17513, 0805) from TOUCH1 pin 2 to `WAKE`, D11 removed.** It must not be a plain wire:
BT1 would then short the battery into the touch output.

Calculated, touch pressed (Q2 gate / GPIO3):

| Battery | D11 | R19 1k |
|---|---|---|
| 4.2 V | 3.33 / 3.24 V | 3.26 / 3.18 V |
| 3.7 V | 2.84 / 2.83 V | 2.81 / 2.81 V |
| 3.4 V | 2.54 / 2.59 V | 2.53 / 2.58 V |

With BT1 pressed, 1k passes about 4 mA into the idle touch output. TTP223 datasheet copies rate it for 8 mA; 330 ohm would pass
about 11 mA, so use 1k, not the 330 ohm from Echoes. Not measured on hardware. Assumes a push-pull module
that is high when touched, the TTP223 default.

---

# Update: R6 is now 100k (C149504), was 10k

Q2's gate is fed from `WAKE` through D2 only; the R1/R3 divider feeds GPIO3, not the gate. R6 loaded the gate, and touch at low
battery fell below the 2N7002K's worst-case 2.5 V threshold. Calculated gate voltage, pressed by touch:

| Battery | R6 10k | R6 100k |
|---|---|---|
| 3.7 V | 2.81 V | 3.21 V |
| 3.2 V | 2.37 V | 2.72 V |
| 3.0 V | 2.20 V | 2.53 V |

GPIO4 latch at 3.3 V: 2.65 V before, 2.85 V now. The touch table in the previous update was calculated with R6 = 10k.
Test touch power-on at about 3.2 V on the first board.
