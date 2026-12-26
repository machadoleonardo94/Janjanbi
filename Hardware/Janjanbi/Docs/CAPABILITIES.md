# Janjanbi — hardware capabilities

**What this is:** the reference sheet for what the board *can do*, with the numbers the firmware and
the bench are allowed to expect. Written 2026-11-21, before the first fabrication run, so every claim
here is either read out of `Janjanbi.kicad_sch` / `Janjanbi.kicad_pcb`, taken from a datasheet, or
computed — estimates are marked ≈.

**Status:** schematic closed 2026-11-21 (**48 components**, 47 nets); layout routed and DRC-clean —
**48 footprints, all on `F.Cu`** (single-sided assembly), **254 track segments**, **0 arcs**,
**54 vias** (0.6/0.3 mm), a **`GND` pour on both layers plus an antenna keep-out**, **170 pads**,
**0 unconnected items**, **60 × 35 mm**, 2 copper layers, 1.6 mm.

Revision of record: **20:57** (power at 1.0 mm, ground stitch ring, antenna keep-out, speaker pair
0.4/0.3 mm, U2 thermal vias, silkscreen labels).

The review that produced these numbers is in [`Production review.md`](Production%20review.md)
(schematic §4, layout §5). The firmware side is `Firmware/Janjanbi_devboard/`, whose `pinout.h`
matches this board exactly.

---

## 1. Identity

| | |
|---|---|
| Board | Janjanbi — battery-powered sound-and-light toy module |
| MCU module | **ESP32-C3 SuperMini** (2 × 8, 2.54 mm), mounted on a pin header on the carrier |
| Radios | Wi-Fi 802.11 b/g/n 2.4 GHz + **Bluetooth 5 LE only** (no Classic) |
| Audio out | 1 × MAX98357A (I²S, mono BTL) → PicoBlade J3 |
| Audio in | **none** |
| Light | one addressable-LED strip port on J1 (data = GPIO1 via 330 Ω) |
| Sensor | LSM6DS3TR-C 6-axis IMU on I²C (address 0x6A) |
| Storage | 4 MB internal flash (no SD card, no external memory) |
| Power | 1 S Li-ion/LiPo on BATT1, TP4056 charger, PMOS soft-latch, no protection circuit |
| UI | one momentary button (BT1) + one touch-module header (TOUCH1), two LEDs |
| Size | 60 × 35 mm, 2 layers, 1.6 mm, 2 × M3 NPTH |

---

## 2. Compute and memory

| | Value | Notes |
|---|---|---|
| CPU | 1 × RISC-V (RV32IMC) @ 160 MHz | single core, 4-stage pipeline |
| **FPU** | **none** | float is software (`__mulsf3` & co.); `cosf()` costs **≈2 377 cycles**, `float + 10` ≈100 ([Espressif](https://developer.espressif.com/blog/2025/10/cores_with_fpu/)) |
| Internal SRAM | **400 KB** total | ≈150–250 KB free heap with Wi-Fi up; the scarce resource |
| PSRAM | **not available on any ESP32-C3** | the die has no PSRAM interface — this is not a module choice |
| Flash | **4 MB** (SuperMini) | app 2 × 1 472 KB + 1 088 KB LittleFS, see §3 |
| GPIO | 22 on the die, **13 on the module header** (16 pins − 3V3/GND/5V) | 9 wired, see §12 |

### What "no PSRAM" means in practice

The C3's 400 KB is the *whole* budget, and Wi-Fi takes ~45 KB of it plus the DMA rings. There is no
external buffer to hide behind, so every design decision is "does this fit in internal SRAM":

| Consumer | Where it lives | Size |
|---|---|---|
| Wi-Fi + lwIP (when up) | internal | ≈45 KB |
| I²S DMA ring (8 × 256 frames) | internal, DMA-capable | **8 KB** |
| LittleFS cache + WAV read buffer | internal | 2–16 KB |
| NeoPixel buffer (96 px) | internal | 288 B |
| MP3/AAC decoder (if ever added) | internal | 30–60 KB, plus most of the core |

**The practical answer:** §6 is limited by RAM and CPU, not by the I²S peripheral.

---

## 3. Storage — and how ten effects fit

`partitions.csv` (checked, and it adds up to exactly 0x400000):

| Partition | Offset | Size |
|---|---|---|
| `nvs` | 0x009000 | 20 KB |
| `otadata` | 0x00E000 | 8 KB |
| `app0` (OTA) | 0x010000 | **1 472 KB** |
| `app1` (OTA) | 0x180000 | **1 472 KB** |
| `spiffs` (LittleFS) | 0x2F0000 | **1 088 KB** |

The player (`src/services/audio_player.h`) reads canonical RIFF/WAVE, either PCM (8/16-bit) or
**IMA ADPCM**, and streams it straight into I²S DMA. MP3 is deliberately absent (§7).

| Format (mono) | Bytes/s | 1 088 KB holds | 10 effects of |
|---|---|---|---|
| PCM 16-bit @ 22.05 kHz | 44.1 KB/s | ≈24 s | ≈2.4 s each |
| PCM 8-bit @ 22.05 kHz | 22.0 KB/s | ≈49 s | ≈4.9 s each |
| **IMA ADPCM @ 22.05 kHz** | **11.1 KB/s** | **≈98 s** | **≈9.8 s each** |
| IMA ADPCM @ 16 kHz | 8.0 KB/s | ≈136 s | ≈13.6 s each |

**So: ten sound effects are not a storage problem.** Ten 1–2 s effects cost 110–220 KB in ADPCM
(10–20 % of the partition) or 440–880 KB as 16-bit PCM. The workflow is already in the repo:

1. drop source files in a folder, run `tools\convert_samples.ps1 -InputDir ..\raw -Mode adpcm -Rate 22050`;
2. `pio run -t uploadfs` (erases and rewrites LittleFS);
3. `audio_play("/effects/chime.wav")` from any trigger.

Three caveats:

- **The partition is the limit, not the sample count.** LittleFS allocates 4 KB blocks, so ten tiny
  files waste up to 40 KB. If more space is ever needed, the cheapest lever is dropping the second
  OTA slot (1 472 KB freed), not changing hardware.
- **Only one sound plays at a time.** The queue is depth 1 and a new request aborts the current one
  ("newest wins"). Simultaneous effects would need a mixer — cheap in CPU, not written.
- **Updating samples needs USB** (the module's own USB-C) unless an OTA-LittleFS path is added.

---

## 4. Audio output

| | |
|---|---|
| Bus | I²S0 (the C3 has one), 3 wires: **BCLK GPIO6, DOUT GPIO5, LRC GPIO10** (module pins 2/1/6) |
| Amplifier | **MAX98357AETE+T** (U7, TQFN-16 + EP), LCSC C910544 |
| Supply | `V_REG` = switched battery, 3.0–4.2 V (part range 2.5–5.5 V) |
| Channel select | `SD_MODE` = **1 MΩ to `V_REG`** ⇒ **(L+R)/2** (see below) |
| Gain | solder jumper **JP2**: open = **9 dB**, bridge B–C = **6 dB**, bridge A–C (through 100 k) = **3 dB** |
| Output | mono BTL, OUTP/OUTN → **J3** (Molex PicoBlade 2-pin) |
| Format | I²S (Philips), 16/24/32-bit, LRCLK 8–96 kHz, no MCLK required |
| Quiescent | ≈2.4 mA while enabled |

**`SD_MODE` is right, and it is worth knowing why.** The MAX98357A's channel select is an *absolute*
three-level input: >1.4 V = left, 0.77–1.4 V = right, 0.16–0.77 V = (L+R)/2, <0.16 V = shutdown, and
the pin has a ~100 kΩ internal pulldown. One megohm to the battery gives 0.27–0.38 V across the whole
3.0–4.2 V range — inside the (L+R)/2 band with room to spare, and independent of the battery voltage.
That is the correct choice for a mono amp, and it is the same 1 M default the Echoes project documents.
Consequence: a stereo file is *downmixed*, not truncated; the firmware's mono→duplicate-to-both-slots
handling is equivalent.

**Output power is set by the battery, not by the amp:**

| `V_REG` | 4 Ω load | 8 Ω load |
|---|---|---|
| 3.0 V | ≈1.1 W | ≈0.56 W |
| 3.7 V (nominal) | **≈1.7 W** | ≈0.86 W |
| 4.2 V (full) | **≈2.2 W** | ≈1.1 W |

(BTL ideal = V²/2R; the 5 V / 4 Ω "3.2 W" headline is only reachable on USB, which does *not* feed
`V_REG` — see §9.)

**Input compatibility:** VIH is a fixed 1.3 V (not ratiometric to VDD), so the C3's 3.3 V outputs
drive it with >2 V of margin at every battery voltage.

---

## 5. Audio input

**There is none.** No microphone, no I²S input header, no line-in. The only pins that could carry one
are GPIO20/21 (UART0), which are unconnected; I²S RX would have to share BCLK/LRC with the amplifier
(the C3's single I²S can do full duplex) and take DIN on a freed pin. Not available on this revision.

---

## 6. Can the C3 stream audio into I²S? (Bluetooth, Wi-Fi, external source)

Short answer: **the I²S side is not the problem; the radio and the RAM are.** Three separate
questions hide in one:

| Path | Possible? | Why |
|---|---|---|
| **Bluetooth audio from a phone (A2DP)** | **No** | The ESP32-C3 has **Bluetooth 5 LE only**. A2DP is a Bluetooth *Classic* profile, and LE has no media-streaming profile the C3 can use (no LE Audio / ISO on C3). This is exactly the limitation Echoes documents for the ESP32-S3: *"Bluetooth mode cannot be built on an S3 at all"* — the C3 is in the same position. More flash and PSRAM would not change it; it is the radio. |
| **Wi-Fi streaming (HTTP/RTSP, local network)** | **Yes, with a small budget** | The C3 does 2.4 GHz 802.11n; 1 088 KB of flash holds the samples; playback from RAM-streamed PCM/ADPCM is essentially free. The constraints are RAM and CPU (§2): no PSRAM means the jitter buffer *is* the 8 KB I²S DMA ring — **≈93 ms at 22.05 kHz**. A Wi-Fi retry burst longer than that is an audible gap. Compressed decode (MP3) on one 160 MHz core with no FPU is borderline and competes with the LED strip. |
| **External I²S source (A2DP receiver module, another MCU)** | **No, not on this board** | The amplifier's BCLK/LRC/DIN are point-to-point from the module's pins to U7 — there is no header, jumper or 0 Ω link to insert a second I²S master. Making this possible is a board change: a 4-pin header (BCLK/LRC/DIN/GND) with 0 Ω links that can open the C3's three lines (or, better, feed the module into the C3's I²S RX and let it pass through). |

**What "handling" a stream would actually cost**, in the numbers this board has:

- I²S output itself: DMA-paced, no CPU involvement per sample beyond the copy. 16-bit stereo at
  44.1 kHz is BCLK 1.41 MHz — trivial for the peripheral.
- The firmware already has the right architecture for streaming: a persistent task blocking in
  `i2s_channel_write()`, which paces the producer exactly to the sample rate. Pointing that producer
  at a socket instead of a `File` is the whole change.
- The 8 KB ring is the thing to enlarge if Wi-Fi is ever used in earnest, and there is nowhere to
  enlarge it to without PSRAM: 400 KB total, ~150–250 KB free.

**Verdict:** a "sound effects toy" with local flash is the right product for this chip. A
"stream from your phone" product needs either an ESP32 (Classic BT, like Echoes) or an S3/C6 with
PSRAM **and** an external A2DP-to-I²S module — plus a board revision to accept it.

---

## 7. Generating sound from equations instead of storing it

**Verdict: yes, and on this chip it is nearly free — but do the maths in fixed point.**

The budget per sample at 22.05 kHz is **160 000 000 / 22 050 ≈ 7 256 cycles**. A wavetable
oscillator (32-bit phase accumulator, 256-entry table, linear interpolation, integer envelope) costs
roughly 20–40 cycles per sample — under **0.5 % of one core** for one voice, so 8–10 voices still
fit. The trap is the C library:

| Operation | Cost on the C3 | Verdict |
|---|---|---|
| `sinf()` per sample | ≈2 377 cycles (Espressif's benchmark) | **1/3 of the core** — never in the audio loop |
| table lookup + interpolate | ≈20–40 cycles | fine |
| `xorshift` noise | ≈5 cycles | fine |
| integer ADSR (shifts, adds) | ≈10 cycles | fine |

So a "10 sounds" bank can be ten *patches* — waveform id, pitch envelope, amplitude envelope,
duration, a little noise/LFSR mixing — a few hundred bytes of tables plus ~1–2 KB of code, instead of
110–220 KB of samples. Quality is chiptune: excellent for beeps, zaps, chirps, chimes, coin, laser;
poor for voices, real instruments or anything recorded.

**Recommended split** (this is a product decision, not a hardware one): synthesis for UI/feedback
sounds, ADPCM samples for the one or two "character" sounds that define the toy. The two coexist in
the same player; a synthesised voice would be a second source feeding the same I²S ring.

---

## 8. Light output

| | |
|---|---|
| Port | **J1** 3-pin 2.54 mm screw terminal: `V_REG`, data (GPIO1 via **R17 330 Ω**), `GND` |
| Drive | GPIO1 → RMT (Adafruit_NeoPixel in the current firmware: 96 px, 800 kHz) |
| Power | `V_REG` — i.e. behind the latch, so the strip is dark when the board is off |
| Timing | 30 µs/px at 800 kHz ⇒ 96 px ≈ 2.9 ms, 144 px ≈ 4.3 ms per `show()` |

**Logic level:** the strip runs from `V_REG` (3.0–4.2 V), so its VIH is `0.7 × VDD` = 2.1–2.94 V
against a 3.3 V drive. Comfortable at 3.0 V, **≈0.36 V of margin at 4.2 V**. Do not add series
resistance beyond R17.

**Current:** there is no limiter. One WS2812B draws up to ~20 mA per channel at full white, so a
96-pixel strip at full white is ≈5.8 A — more than the cell and the latch PMOS will deliver. The
brightness ceiling is a firmware responsibility (§13); the current firmware's 96 px at colour value
25/255 red-only is ≈2–3 mA per pixel ⇒ **≈150–280 mA**, which is the largest steady load on the board.

---

## 9. Power

### Rails

| Rail | Source | Range | Consumers |
|---|---|---|---|
| `+BATT` | BATT1 (Molex KK 2-pin) and TP4056 `BAT` | 3.0–4.2 V | Q1 source, R2, BT1, TOUCH1 |
| `V_REG` | `+BATT` through **Q1 PMOS** (soft latch) | `+BATT` − I·Rds | U7 (amp), J1 (strip), C12/C13/C14, ADC divider |
| `+5V` | `V_REG` through **D1 (SS14)**; **or** the module's USB-C VBUS | 3.7–5.0 V | U1 pin 16 (module LDO in), R8 → TP4056 |
| `+3.3V` | the SuperMini's own LDO | 3.3 V (sagging near 3.6 V cell) | U3, I²C pull-ups, C3 |

### How power actually flows

- **On battery:** `+BATT` → Q1 → `V_REG` → (amp, strip) and → D1 → `+5V` → module LDO → `+3.3V`.
  D1's ≈0.3 V drop sits in front of the LDO, so the 3.3 V rail loses regulation when the cell falls
  below ≈3.6–3.7 V (see L5).
- **On USB:** VBUS on the module's USB-C feeds the module's LDO and, through R8 (0R22), the TP4056.
  **D1 blocks USB from `V_REG`**, so the system keeps running from the battery while it charges —
  there is no power path and no "run from USB" mode. Charging while playing is therefore possible but
  slow, and termination can be prevented if the load exceeds ≈55 mA.
- **Board off:** Q1 off ⇒ `V_REG` = 0 ⇒ amp, strip and ADC divider are dead. Only the touch module
  (on `+BATT`) and the cell are alive. The C3 is *not* dead if USB is plugged in — VBUS powers the
  module, which boots and (per `main.cpp`) immediately asserts the latch. **Plugging USB turns the
  board on.**

### Charging

| | |
|---|---|
| Charger | TP4056 (U2, ESOP-8), 1 S CC/CV 4.2 V |
| Charge current | **≈545 mA** (PROG = R10 2.2 k) |
| Input | module USB-C 5 V → R8 (0R22) → `VCC`; `CE` tied to `VCC` (always enabled) |
| Termination | 1/10 C, by the TP4056 |
| Indicators | D5 red on `CHRG#`, D4 blue on `STDBY#` — **visible only, not readable by the MCU** |
| Temperature | `TEMP` tied to GND ⇒ **no temperature guard** |
| Dissipation | (5.0 − 3.7) × 0.545 ≈ **0.7 W** in U2 at the start of a charge — expect thermal foldback, see L7 |

### Latch and wake

| | |
|---|---|
| Latch | GPIO4 → R7 330 → D3 → Q2 gate; Q2 pulls Q1's gate low. R6 10 k holds it off, R2 100 k holds Q1 off |
| Wake sources | BT1 (`+BATT` → R1 10 k → GPIO3 node) and the touch module (`+BATT`-powered, → R19 330 → same node), OR-ed by D2 |
| Off | GPIO4 low **and** button/touch released ⇒ Q1 off ⇒ `V_REG` = 0 |
| Failure mode | a **latching** touch-module output keeps Q2 on permanently: the board cannot be switched off |

### Current budget (battery, `V_REG` = 3.7 V)

| Load | Typical | Peak |
|---|---|---|
| C3 module (Wi-Fi off / on) | 25–40 mA | 350 mA (TX) |
| IMU | 0.5 mA | 0.6 mA |
| Amp quiescent (never shut down) | 2.4 mA | — |
| Amp at ≈1.7 W into 4 Ω | ≈510 mA | ≈900 mA |
| Strip, 96 px, red @ 25/255 | 150–280 mA | — |
| TP4056, charging | 545 mA from `+5V` | — |
| **Idle, lights on, silent** | **≈200–320 mA** | — |
| **Playing at full scale** | **≈700–830 mA** | **≈1.4 A** |

Per 1 000 mAh of cell: **≈3–5 h idle**, **≈1.2–1.4 h** playing continuously. Cell capacity is not
fixed by the design — BATT1 takes any 1 S pack — so quote runtime per mAh, not hours.

---

## 10. Measurement

| | Channel `ADC1_0` (GPIO0, module pin 9) |
|---|---|
| Divider | R11 + R12 + R13 = 300 kΩ from `V_REG`, R18 100 kΩ to GND ⇒ **0.25 × V_REG** |
| At 3.0 / 3.7 / 4.2 V | 0.75 / 0.93 / 1.05 V |
| Resolution | ≈0.61 mV/code at 12 bit ⇒ ≈2.4 mV at the cell; ≈490 codes across the whole 3.0–4.2 V range |
| Source impedance | **≈167 kΩ** — high; C5 100 nF must be allowed to settle (sample ≤ 50 Hz) |
| What it measures | `V_REG`, i.e. the *cell under load*, and only while the board is on |

**What the firmware cannot see:** USB presence, charge state, and the cell with the board off. There
is no VBUS sense and no `CHRG#`/`STDBY#` tap. Charge state has to be inferred from a rising cell
voltage — and the divider is on the *switched* rail, so it reads 0 V when the board is off even
though the charger is working. GPIO20/21 are free and could carry a `+5V` sense divider on a future
revision.

---

## 11. Connectors and UI

| Port | What | Notes |
|---|---|---|
| BATT1 | Molex KK 2.54, 2-pin | keyed housing; **no polarity marking on silk, no protection** |
| J1 | 2.54 mm screw terminal, 3-pin | `V_REG`, strip data, `GND` — **no pin labels on silk** |
| J3 | PicoBlade 1.25 mm, 2-pin | speaker, BTL — do not ground either side |
| TOUCH1 | 2.54 mm 1×3 header | `+BATT`, signal, `GND` — the touch module is powered **always** |
| BT1 | PTS647 side-actuated momentary | wake + user input (GPIO3) |
| USB-C | on the **module**, not the board | flashing, console, charging |
| D4/D5 | blue / red 0805 | charger status |
| — | **no UART header, no test points, no reset button** | GPIO20/21 unconnected |

---

## 12. Pin map (final)

**9 GPIOs carry circuitry**; 2 carry only a label (GPIO2 and GPIO9, both strapping pins, deliberately
open); 2 are entirely unconnected (GPIO20/21, the UART). Nothing is free in the sense of "wired to a
connector but unused".

| GPIO | Module pin | Net | Function | Constraint |
|---|---|---|---|---|
| 0 | 9 | `ADC1_0` | rail/cell ADC | — |
| 1 | 10 | `Strip_out` | LED strip data → R17 330 → J1 | — |
| 2 | 11 | `GPIO_2` | **open, by design** | **strapping: must be high at reset** |
| 3 | 12 | `Button_GPIO` | button + touch input, and the latch wake node | RTC-capable |
| 4 | 13 | `Latch_enable` | power latch hold | RTC-capable |
| 5 | 1 | `I2S_DOUT` | amp DIN | — |
| 6 | 2 | `I2S_BCLK` | amp BCLK | — |
| 7 | 3 | `SDA` | IMU SDA (R5 2.2 k) | — |
| 8 | 4 | `SCL` | IMU SCL (R4 2.2 k) | **strapping: held high by the pull-up, OK** |
| 9 | 5 | `OB_Button` | the module's own BOOT button | **strapping: download mode** |
| 10 | 6 | `I2S_LRC` | amp LRCLK | — |
| 20 | 7 | *unconnected* | UART0 RX — free | ROM console |
| 21 | 8 | *unconnected* | UART0 TX — free | ROM drives it at boot |
| 3V3 | 14 | `+3.3V` | module LDO out | — |
| GND | 15 | `GND` | | |
| 5V | 16 | `+5V` | module LDO in / USB VBUS | — |

**Watch the numbering.** The symbol and footprint are numbered in *GPIO* order (pin 1 = GPIO5 …
pin 16 = 5V), not in the order printed on the module's silkscreen. The footprint carries silk labels
(`5V`, `GND`, `3V3`, `0`, `21`) that match this mapping — verify them against the physical module
before soldering (§16).

---

## 13. Firmware contract

Things the hardware expects the firmware to do — violating one is a defect, not a tuning choice:

1. **Assert the latch within a few ms of boot**, and never hold it through a deliberate power-off.
2. **Drive the strip at a current the cell can supply.** No hardware limit exists; the number to
   budget is the strip's, e.g. 96 px red at 25/255 ≈ 150–280 mA.
3. **Stop the I²S clocks before going quiet** — `auto_clear` pushes silence, but the amp stays
   enabled (2.4 mA) because `SD_MODE` is hard-strapped.
4. **Keep gain staging inside the battery envelope**: at 9 dB (JP2 open) and `V_REG` = 3.7 V the
   amp clips above ≈−8.8 dBFS, so a −1.5 dBTP normalised sample needs the volume control at ≤ 0.4
   (see `audio_set_volume()`).
5. **Sample the ADC slowly** (≤50 Hz) — the divider's 167 kΩ source impedance needs C5 to settle.
6. **Do not assume USB can be detected.** There is no VBUS sense; only a rising `V_REG` while the
   board is on suggests charging.
7. **Poll the IMU over I²C — there is no interrupt, by decision.** ODR 104 Hz, polled at 100–200 Hz
   off `STATUS_REG` (0x1E) with `BDU` set in `CTRL3_C`; if a task ever blocks the loop for seconds,
   drain the 4 kB FIFO instead of widening the poll (see `Production review.md` §4.1).
8. **Zero the strip before a rail-off sleep** — pixels latch their last frame.

---

## 14. Limitations

Each line is a decision baked into the schematic or the module choice; none of them is a firmware fix.

| # | Limitation | Because | Consequence |
|---|---|---|---|
| L1 | **No Bluetooth audio (A2DP)** | the C3 has BT 5 **LE only**; A2DP is Classic | a phone cannot stream audio to the board; Wi-Fi or a local file only |
| L2 | **No PSRAM, 400 KB SRAM** | no ESP32-C3 variant has PSRAM | the audio jitter buffer is the 8 KB DMA ring (≈93 ms); compression decode is borderline |
| L3 | **4 MB flash, no SD** | SuperMini module | ≈98 s of ADPCM at 22.05 kHz; changing the sound bank means reflashing |
| L4 | **No audio input** | no mic, no I²S-in, no line-in | no clap detection, no recording, no AEC reference |
| L5 | **3.3 V rail is downstream of D1 + the module LDO** | D1 blocks USB from `V_REG`; the module regulates 5 V → 3.3 V | below ≈3.6 V cell the LDO runs out of headroom and the 3.3 V rail follows the cell down — the C3 keeps running to ≈3.0 V, but everything on 3.3 V is unregulated from there, so the low-battery cutoff belongs at 3.5–3.6 V |
| L6 | **The system always runs from the battery** | no power-path controller, D1 | playing while charging slows charging and can prevent termination; there is no "run on USB" mode |
| L7 | **Charger runs at 545 mA with no temperature guard** | PROG 2.2 k, TEMP tied to GND | ≈0.7 W in U2 at a depleted cell → thermal foldback; never charge cold |
| L8 | **No cell protection, no fuse, no reverse-polarity protection** | BATT1 goes straight to TP4056 and Q1 | a reversed pack or a shorted strip connector is a direct battery fault; the pack must have its own PCM |
| L9 | **No hardware undervoltage cutoff** | nothing compares the cell to a threshold | the C3 browns out and drops the latch; a deeply discharged cell relies on its PCM |
| L10 | **No gas gauge, no charge status to the MCU** | one divider on the switched rail; `CHRG#`/`STDBY#` only drive LEDs | state of charge is a voltage model with ~490 codes of span, and reads 0 V when off |
| L11 | **The amp is never in shutdown** | `SD_MODE` hard-strapped high | 2.4 mA quiescent whenever the board is on, silent or not |
| L12 | **Mono, fixed gain in hardware, no limiter** | single MAX98357A, JP2 strap | stereo sources are downmixed; clipping protection is software only |
| L13 | **Output power falls with the cell** | BTL from `V_REG` | ≈1.1 W at 3.0 V vs ≈2.2 W at 4.2 V into 4 Ω |
| L14 | **No spare GPIO** | 9 wired, plus GPIO2 strap, GPIO9 BOOT, GPIO20/21 UART | a new feature costs the UART pins or an I²C expander |
| L15 | **No UART header, no test points, no reset button** | GPIO20/21 unconnected | the only console and flashing path is the module's own USB-C |
| L16 | **IMU interrupt not connected — by decision** | 0x1C/0x1B/0x1D event flags are latched and the 4 kB FIFO holds ≈3.3 s, so polling loses nothing; and the only spare RTC pin is the boot strap, so an INT could not wake the board anyway | motion triggers are polled at 100 Hz (≈4 % CPU, see §13.7) |
| L17 | **No VBUS sense** | nothing from `+5V` reaches the MCU | the firmware cannot tell charging from running, or USB from battery |
| L18 | **Strip and amp share `V_REG` with no isolation** | one latch output feeds both | a long strip's PWM current rides on the amp's supply; C13/C14 (10 µ + 100 n) are the only local decoupling |
| L19 | **J1's power pin is the battery rail** | strip port wired to `V_REG`, behind only Q1's body diode | an external 5 V on J1's power pin back-feeds the cell through the PMOS body diode, unlimited |
| L20 | **The module header is symmetric** | 2 × 8 header | the module can be fitted 180° out during assembly and destroy itself; silk has `USB` but no pin-1 key |
| L21 | **No ESD protection on the external connectors** | only D10's 3.3 V zener on the touch line | the strip, speaker and touch ports are user-accessible |

---

## 15. Failure modes

| # | Mode | Trigger | Symptom | Mitigation |
|---|---|---|---|---|
| F1 | Brownout at a low cell | `V_REG` < ≈3.6 V, Wi-Fi TX, amp at full scale | reset loop, LED flicker | shut down at 3.5–3.6 V; cap the brightness; avoid Wi-Fi + full-scale audio |
| F2 | Clipped audio | 9 dB gain (JP2 open) + a −1.5 dBTP sample | harsh distortion at any volume above ≈0.4 | bridge JP2 for 6 dB, or default the volume to ≤120 |
| F3 | Amp thermal foldback / hot board | 2 W into 4 Ω for minutes in a small shell | volume drops, U7 hot | 4 Ω only in short bursts; more copper/vias on U7's EP; vented shell |
| F4 | Charger thermal foldback | depleted cell, 0.7 W in U2 | charge current drops, charge time grows, U2 hot | accept, or lower PROG to 0.3–0.4 A |
| F5 | Cannot power off | a **latching** touch module on TOUCH1 | GPIO4 low does not drop Q2 | use a momentary (TTP223 default) module |
| F6 | Battery drained while "off" | touch module with a power LED on `+BATT` | days-to-weeks drain | low-Iq module; measure the off current |
| F7 | Module destroyed on insertion | module fitted 180° out | 5 V into GPIO21, GND into GPIO5 | pin-1 mark + `USB` arrow, keyed socket, or solder the module once |
| F8 | Strip tail glitches / dead first pixel | long strip leads, 4.2 V cell | colour noise | short leads, R17 at the driver, keep the strip current moderate |
| F9 | Cell back-fed from J1 | external 5 V on the strip port | uncontrolled charging, heat | label J1; add a PTC in series with J1.1 |
| F10 | Latch stuck on | firmware hang with GPIO4 high | cell drains to the PCM cutoff | watchdog on, never hold the latch outside a deliberate restart |
| F11 | No console | module USB damaged / module soldered SMD | cannot flash or debug | keep the module on a header; add a UART header on GPIO20/21 |

---

## 16. Verify after layout (and before the first power-up)

| # | Check | Pass condition |
|---|---|---|
| 1 | Module orientation | pad 1 (GPIO5) is at the **USB end of the left column**; pad 16 (`5V`) is at the **USB end of the right column**; silk `5V/GND/3V3`, `0`, `21` agree — **continuity-test the module against the board before fitting it** |
| 2 | `SD_MODE` divider | 1 MΩ from U7.4 to `V_REG`, no other load: 0.27–0.38 V at the pin over 3.0–4.2 V |
| 3 | `GAIN_SLOT` | JP2 open = 9 dB, B–C = 6 dB, A–C = 3 dB; decide the default **before** assembly |
| 4 | Speaker | 4 Ω or 8 Ω, both leads floating (BTL); mark pin 1 on J3 |
| 5 | Rails | `+BATT` → Q1 → `V_REG` → D1 → `+5V` → module; nothing else on `V_REG` beyond amp/strip/divider |
| 6 | Latch | power-up on BT1 only; GPIO4 low + release ⇒ `V_REG` collapses; no path from `+BATT` around Q1 |
| 7 | Charging | 545 mA into a depleted cell; `V_REG` stays at the cell (no USB feed-through); D4/D5 behave |
| 8 | Off-state current | with the board latched off and the cell connected: **< 100 µA**, and the 3.3 V rail at 0 V (button not pressed) |
| 9 | Amp | silence with no BCLK; 2.4 mA quiescent; no click on power-up |
| 10 | Strip | first pixel clean at 4.2 V and 3.0 V |
| 11 | ADC | `0.25 × V_REG` at the pin, ≤50 Hz sampling, no crosstalk from the strip |
| 12 | Thermal | U2 and U7 skin temperature after 10 min at full load |

---

## 17. Sources

- MAX98357A/MAX98357B datasheet (local: `C:\Github\Echoes of Termina\Datasheets\max98357a-max98357b.pdf`) —
  `SD_MODE` trip points (1.4 / 0.77 / 0.16 V), R<sub>SMALL</sub>/R<sub>LARGE</sub> formulas, `GAIN_SLOT`
  table, 2.4 mA quiescent, <0.6 µA shutdown, VIH 1.3 V.
- ESP32-C3 product page and FPU benchmark: <https://www.espressif.com/en/products/socs/esp32-c3>,
  <https://developer.espressif.com/blog/2025/10/cores_with_fpu/>.
- LSM6DS3TR-C datasheet and the wiring notes in `../Notes/LSM6DS3TR-C_board_notes.md`.
- `Firmware/Janjanbi_devboard/partitions.csv`, `tools/README.md`, `src/services/audio_player.h`.
- Echoes `README.md` §"Status and known limitations" (the A2DP/Classic-Bluetooth argument, and the
  1 MΩ `(L+R)/2` default).
