# Sanity check before fabrication — Janjanbi

Written 2026-12-10, before the first order. This is an independent pass over the current
`Janjanbi.kicad_sch` / `Janjanbi.kicad_pcb` (not a re-read of the 2026-11-21 review), focused on
**wrong footprints, wrong pinouts, and hardware limits**.

**Verdict:** the pinouts are right — every IC, diode and connector maps to its datasheet pinout, and the
firmware pin map matches the copper. The board is buildable as designed. Three things should be fixed
before the files go to the fab (fab package is one edit stale; the recommended audio sample rate is not
supported by the amplifier; the `SD_MODE` divider is outside the guaranteed band), and one simulator-grade
symbol (`Q1`) needs its part number nailed down.

---

## 1. How this was checked

| Step | Tool |
|---|---|
| Netlist from the closed schematic | `kicad-cli` 10.0.4 `sch export netlist` |
| DRC / ERC on the current files | `kicad-cli pcb drc`, `sch erc` |
| Board parsed directly (footprints, pads, drills, zones, vias, silk) | s-expression parser, 48 footprints / 170 pads / 55 vias / 3 zones |
| Pad → net compared to schematic pin → net, ref by ref | 165 net-assigned pads, **0 real mismatches** (6 differences are only `/` vs `{slash}` net-name escaping) |
| IC pinouts against datasheets | LSM6DS3TR-C (ST PDF, `../Notes/`), TP4056 (REV_2.4), MAX98357A (local PDF), BZX84, ESP32-C3 SuperMini header |
| Firmware | `Firmware/Janjanbi_devboard/src/shared/pinout.h` vs the netlist |

DRC: **5 warnings, all "Aleoexpress library not installed"; 0 unconnected.** ERC: **8 errors (5
`PWR_FLAG`, 3 intentional unconnected pins), 41 warnings** — same shape as the November review.

---

## 2. Pinout audit — all correct

| Ref | Part | Datasheet pinout | Board | Verdict |
|---|---|---|---|---|
| **U1** | ESP32-C3 SuperMini 2×8 | 1 GPIO5 · 2 GPIO6 · 3 GPIO7 · 4 GPIO8 · 5 GPIO9 · 6 GPIO10 · 7 GPIO20 · 8 GPIO21 · 9 GPIO0 · 10 GPIO1 · 11 GPIO2 · 12 GPIO3 · 13 GPIO4 · 14 3V3 · 15 GND · 16 5V, `5V`/`GPIO5` at the USB end | pads 1–8 on the USB-end column, 9–16 mirrored; silk `USB`, `5V`, `GND`, `3V3`, `0`, `21` agree | ✅ |
| **U2** | TP4056 ESOP-8 | 1 TEMP · 2 PROG · 3 GND · 4 VCC · 5 BAT · 6 STDBY · 7 CHRG · 8 CE, EP=GND | TEMP→GND (disables sensing), PROG→2.2k, VCC+CE→+5V via R8, BAT→+BATT, STDBY→D4, CHRG→D5, EP→GND (4 vias) | ✅ |
| **U3** | LSM6DS3TR-C LGA-14 | 1 SDO/SA0 · 2 SDx · 3 SCx · 4 INT1 · 5 VDDIO · 6/7 GND · 8 VDD · 9 INT2 · 10/11 NC · 12 CS · 13 SCL · 14 SDA, CCW from pin 1 | SA0 10k→GND (0x6A), SDx/SCx 10k→GND, CS→3V3 (I²C mode), SDA/SCL → GPIO7/8, INT1 dangling | ✅ |
| **U7** | MAX98357A TQFN-16 | 1 DIN · 2 GAIN_SLOT · 3 GND · 4 SD_MODE · 5/6 NC · 7/8 VDD · 9 OUTP · 10 OUTN · 11 GND · 12/13 NC · 14 LRCLK · 15 GND · 16 BCLK · EP | exactly that, OUTP/OUTN → J3, VDD → V_REG | ✅ |
| **Q1** | P-MOSFET SOT-23 | G/S/D on 1/2/3 | 1 gate, 2 source = `+BATT`, 3 drain = `V_REG` | ✅ (part ID open — §3) |
| **Q2** | 2N7002K SOT-23 | G/S/D | gate ← D2/D3/R6, source GND, drain → Q1 gate | ✅ |
| **D1** | SS14 SMA | 1 = K, 2 = A | K = `+5V`, A = `V_REG` — blocks USB from `V_REG` | ✅ |
| **D2/D3** | 1N4148W SOD-123 | 1 = K, 2 = A | both cathodes to the Q2 gate node — correct OR-ing (button / GPIO4) | ✅ |
| **D4/D5** | 0805 LED | 1 = K | K → STDBY# / CHRG#, A → R9 → VCC | ✅ |
| **D10** | BZX84C3V3 SOT-23 | 1 = A, 2 = NC, 3 = K | A = GND, K = `Button_GPIO`, 2 open — correct clamp polarity | ✅ (symbol name wrong — §3) |
| **JP2** | Solder jumper 3-pad | 2 = common | open = 9 dB; 1–2 = 100k to VDD = 3 dB; 2–3 = VDD = 6 dB (matches MAX98357A GAIN trip points) | ✅ |
| J1/J3/BATT1/TOUCH1/BT1 | connectors | pin 1 = V_REG / OUTP / +BATT / +BATT / — | as silk; BTL on J3 with no ground reference | ✅ |

**Firmware:** `pinout.h` (ADC 0, strip 1, button 3, latch 4, I²S 5/6/10, I²C 7/8, BOOT 9, UART 20/21)
matches the netlist on every wired pin. Nothing to change there.

**Netlist ↔ board:** every one of the 165 net-assigned pads agrees with the schematic net. The only
pad-level differences found were net-name escaping, not connectivity.

---

## 3. Footprint audit — five things to look at

| # | Item | Detail | Action |
|---|---|---|---|
| **F1** | **`D10` symbol is a `BZV55B3V0` with the BZV55 (SOD-80) datasheet link**, on a SOT-23 footprint | The pads are right (1=A, 3=K, 2=NC) and the value/BOM say BZX84C3V3 SOT-23, so it works — but the symbol name and datasheet describe a 2-pin glass package. This is exactly the class of error the ignored `footprint_filters_mismatch` check exists to catch. | Rename the symbol (`BZX84C3V3_SOT23`), fix its Datasheet field, and re-enable `footprint_filters_mismatch` in the DRC setup. |
| **F2** | **`C12`'s footprint has live paste apertures on the unused SMD pads** | The dual-purpose `Cap_polymer` footprint has 4.4 × 2.5 mm SMD pads at ±3.7 mm *and* 0.8 mm holes at ±1.78 mm. The chosen part is the 8 × 10.5 mm radial can, so the two big SMD pads are pasted, reflowed and left with no component. | Remove `F.Paste` from the SMD pads, or use a radial-only footprint. |
| **F3** | **`BATT1` footprint is a Molex KK-254; the BOM part is a generic 2.54 mm header** (`2.54-2P WZDK-R`) | Pad pitch and drill fit; the body, friction lock and courtyard are KK's. A KK plug will latch, a generic one may not. | Decide the connector family and match footprint + part. |
| **F4** | **`Q1` is a `Simulation_SPICE:PMOS` symbol, value `PMOS`, LCSC `C42456992` = XR5P04** | Pads are standard SOT-23 G/S/D. But the part is the main battery switch: its Rds(on) at Vgs = −3 V sets the rail sag at the end of charge, and that number is nowhere in the design. | Put the MPN in Value, check Rds(on) at −3 V (AO3401A-class ≈ 90 mΩ ⇒ ≈ 80 mV at 0.9 A). |
| **F5** | **`U1` can be fitted 180° out** | The 2×8 socket is symmetric; silk has `USB` at the module end but no pin-1 key, and the `5V/GND/3V3` labels sit beside (not under) the module. Silk on the back has `C3 Supermini`, `BAT`, `+/-`-style legends but no orientation arrow. | Add a pin-1 dot / "USB THIS SIDE" arrow, and **continuity-test the module against the board before fitting** (expected: the USB-end pin of the column beside the `5V` legend is 5V; the USB-end pin of the other column is GPIO5). |

All other land patterns check out against the packages: U2 pads 0.6 × 1.2 at 1.27 mm and EP 3.3 × 2.4
(datasheet 3.30 × 2.41); U3 0.28 × 0.675 at 0.5 mm; U7 0.25 × 0.6 at 0.5 mm with EP 1.5; Q1/Q2/D10
standard SOT-23; BT1 matches the 4.5 mm PTS647/`TSC015A03518A` 4-pad switch; J3 is the 53261 PicoBlade
(SMD + 2 mounting pads); JP2 is the 3-pad solder jumper. `F.Cu` is still layer type **`jumper`** (cosmetic,
but wrong in the file).

---

## 4. Fix before the order

### 4.1 The fabrication package is one edit stale

`production/` (gerbers, BOM, CPL, IPC netlist) is stamped **23:15:50–23:15:51**. The board was saved again
at **23:24:58** (and is identical to the 23:30 backup). The delta between the exported board and the current
one:

- **10 resistors** changed from `R_0805_2012Metric` to `..._Pad1.20x1.40mm_HandSolder`
  (R1, R4, R5, R9, R10, R11, R12, R13, R17, R18) — pads grew from 1.025 to 1.2 mm wide;
- **R11 and R12 moved 0.2 mm** in Y — `production/positions.csv` still has the old coordinates
  (R11 36.1875/−24.8 vs 36.3/−25.0 on the board).

Electrically harmless (bigger hand-solder pads), but the gerbers and CPL do not describe the board in the
project. **Re-run the fab export from the saved board.**

The review's layout numbers are also stale: the current board has **295 track segments, 55 vias, 3 zones**
(the review says 254 / 54 / 2). A `V_REG` copper pour on `F.Cu` (x 150.9–165.8, y 101.5–109.2) has appeared
since — a sensible place for it (amp/strip feed), but it is undocumented and the review's zone/track counts
no longer describe the board.

### 4.2 The recommended sample rate is not playable by the amplifier

The MAX98357A datasheet is explicit: **LRCLK = 8 / 16 / 32 / 44.1 / 48 / 88.2 / 96 kHz only;
11.025, 12, 22.05 and 24 kHz are NOT supported** (Electr. Char., LRCLK Range 1–4 and the note under
"LRCLK Polarity").

`tools/convert_samples.ps1` defaults to **`-Rate 22050`** and suggests 11025 in its help text; the player
runs the I²S at whatever rate the WAV header carries (`audio_i2s_ensure(info.sample_rate)`). Samples
converted with the default will clock the amp at an unsupported LRCLK — undefined output, possibly silence
or DC on OUTP/OUTN.

**Fix:** default to **16000** (or 32000), update the tool comment, `CAPABILITIES.md` §3 and the partition
table. If 22.05 kHz is wanted, it must be resampled to 16/32 kHz at conversion time.

### 4.3 `SD_MODE` (1 MΩ) sits inside the shutdown comparator's tolerance

The MAX98357A's `SD_MODE` thresholds are absolute: B0 (shutdown ↔ (L+R)/2) **0.080 / 0.160 / 0.355 V**,
B1 ((L+R)/2 ↔ right) **0.650 / 0.770 / 0.825 V**, with a 92–108 kΩ internal pulldown. The guaranteed
(L+R)/2 window is therefore **0.355 V < V < 0.650 V**.

With R31 = 1 MΩ: V = V_REG × 100/1100 = **0.273 V @ 3.0 V, 0.336 V @ 3.7 V, 0.382 V @ 4.2 V**. Below
≈3.9 V the pin is inside the B0 tolerance range, so a worst-case part can latch **shutdown** (silent) on a
nominal battery. The datasheet's own example for (L+R)/2 at 3.3 V logic is **RLARGE ≈ 634 kΩ**, which gives
0.41–0.57 V over 3.0–4.2 V — comfortably inside the band for every part.

**Fix:** R31 1 MΩ → **~620–680 kΩ** (same 0805 footprint, BOM-only change).

### 4.4 BOM fields will not survive a regeneration

- **U3 and U7** carry their LCSC codes in a field named **`LCSC Part`**, not `LCSC`. The plain KiCad BOM
  export (`Janjanbi.csv`) shows both blank; `production/bom.csv` has C967633 / C910544 only because it was
  produced by a tool/edits that knew the other field name. Rename the fields to `LCSC`.
- **R31** LCSC = `1`; **TOUCH1** = `NA`; **J1** empty (hand-sourced); **U1** empty (module). All still open.
- **Q1** comment is `PMOS` — the fab line will read "PMOS 40V 5A 2W"; put XR5P04 in Value.

### 4.5 CPL axis

The board's aux origin is the **top-left** (114.5, 80.1) and `positions.csv` carries **negative Y**
(BATT1 −14.52). JLC's template expects the origin at the board's **bottom-left** with Y increasing upward.
Set the aux origin to (114.5, 115.1) and re-export (then Y is 0…35 and positive), and check the preview.
Negating Y alone is not enough — the values have to be re-based on the bottom edge.

---

## 5. Hardware limitations — verified, plus corrections to the November docs

The November review's limitation table (§14 of `CAPABILITIES.md`) is largely correct. These are the ones
that matter at bring-up, plus the places where the board has moved past the document:

| # | Limit | Why it matters / correction |
|---|---|---|
| **L1** | **3.3 V rail is D1 + module LDO** | The C3's minimum is 3.0 V. `V_3V3 ≈ V_cell − 0.3 V (D1) − LDO dropout (0.15–0.4 V)`, so the rail reaches 3.0 V at a **≈3.4–3.5 V cell**, not 3.0 V. The review's "the C3 keeps running to ≈3.0 V" is too optimistic; set the low-battery cutoff at **3.5 V** and do not rely on the C3 to survive below it. |
| **L2** | **Status LEDs run at ≈0.6–1.2 mA** | R9 is 2.2 kΩ and feeds both LED anodes from VCC. Blue ≈0.6 mA, red ≈1.1 mA at 5 V in — visible in a dark room, weak in daylight. If that matters, drop R9 to 680 Ω–1 kΩ (still < 3 mA). |
| **L3** | **Wake path can inject ≈0.4 mA into the unpowered 3.3 V rail** | R1 is **2.2 kΩ**, not the 10 kΩ the review assumes: with the button held and the board off, `(4.2 − 3.3)/2.2 k ≈ 0.4 mA` is available at the node; whatever D10 does not sink goes through GPIO3's ESD diode into the 3.3 V rail. The review's "≈90 µA" assumed 10 kΩ. Bring-up check: 3V3 rail < 1 V with the button held; if not, raise R1 or clamp the node. |
| **L4** | **No decoupling at +5V / TP4056 VCC** | The only capacitance on `+5V` is the module's own input cap; the TP4056's VCC (through R8 0.22 Ω) has none. The datasheet recommends 1 µF at VCC. It is a linear charger, so this is not fatal — but a 1 µF 0805 next to U2 would be cheap insurance at the next revision. |
| **L5** | **GPIO8 = SCL is also the module's onboard LED** | On typical SuperMini boards the user LED is on GPIO8, active-low (vendor-dependent). Here GPIO8 is the I²C clock, so that LED will flicker with IMU polling and its series resistor is a second, weak pull-up on SCL (the 2.2 kΩ pull-up keeps the strap high, so boot is safe). Cosmetic, but flag it — it also means "LED off" is not a firmware indicator. |
| **L6** | **TOUCH1 is an unkeyed 1×3 header carrying +BATT on pin 1 and GND on pin 3** | Plugging a touch module in reversed puts its GND on +BATT and its VCC on GND; the module's supply is then reverse-biased and its ESD diode clamps, so the cell drives a damaging current through the module. Add a keyed housing, or label `+ · SIG · −` on the top silk; the back-side `- IO3 +` legend is not enough to stop it. |
| **L7** | **BATT1 polarity legend is on the back, under the connector** | `+ -` is on `B.SilkS` at (151.4, 97.2) — 2.6 mm behind the pin line, i.e. under the fitted connector body, and readable only from the bottom. The footprint itself only marks pin 1 with a small silk L. The pack must be protected anyway, but the marking does not help the assembler. |
| **L8** | **No VBUS sense, no charge-status input, no cell protection/fuse, no ESD, no UART header/test points, no fiducials, amp always enabled (2.4 mA)** | As documented — unchanged. |
| **L9** | **U7's exposed pad has 1 thermal via** (U2 has 4) | Fine at 0.15–0.3 W; 4 vias is a free next-revision improvement. |
| **L10** | **The module's 5V pin carries the charger current** | Charging (≈0.55 A) plus the module's own LDO current all flow through the module's VBUS→5V path (on most SuperMinis a small Schottky). Verify that path's rating before charging at 545 mA for long periods; it is not in the carrier's control. |

---

## 6. Recommended order of work

1. **Re-export** gerbers / BOM / CPL from the saved board, with the aux origin at the bottom-left
   (fixes §4.1, §4.5).
2. **R31 → 634 kΩ**, same footprint (§4.3) — a BOM change, no layout change.
3. **Sample rate 16 kHz (or 32 kHz)** in `convert_samples.ps1`, `CAPABILITIES.md` and `partitions`
   commentary (§4.2).
4. **LCSC fields**: rename `LCSC Part` → `LCSC` on U3/U7; fill R31, TOUCH1, J1, Q1 (§4.4).
5. **Eeschema cleanup** (does not move copper): rename D10's symbol/datasheet, add `PWR_FLAG` ×5,
   NC flags on U3.4/9/10/11 and U1.7/8, delete the `INT` label (§F1, S5, S14).
6. **Assembly notes**: U1 orientation + continuity map, TOUCH1 pin 1 = +BATT, BATT1 polarity,
   JP2 default (open = 9 dB), C12 hand-place.
7. **Bench before fitting U1**: with a bench supply on `BATT1` — off-current, wake rail, `SD_MODE` at
   3.0/3.7/4.2 V (expect 0.41 / 0.50 / 0.57 V after the R31 change), `V_REG` sag into 4 Ω at full scale,
   U2/U7 temperature after 10 min.

---

## 7. What this pass did *not* verify

- **The physical module variant.** SuperMini clones differ (shielded vs bare-chip photos both exist, and
  their pin rows are mirror images in the photos). The footprint matches the common V1601 layout
  (`5V` and `GPIO5` at the USB end, `GPIO5` on the left when the USB is up and the component side faces
  you), but this must be continuity-checked on the actual delivered module.
- **`Q1`'s Rds(on) / pinout** — the XR5P04 datasheet was not reachable; SOT-23 G/S/D is the safe default but
  confirm pin 2 = source.
- **Part-to-footprint fit for BATT1 / BT1 / J3** — LCSC pages were not machine-readable here; the pad
  patterns match the nominal series, but check the delivered parts against the footprints.
- Thermal/EMC bench behaviour, and anything that needs the assembled board.
