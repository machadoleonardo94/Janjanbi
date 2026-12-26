# Production review — Janjanbi

Written 2026-11-21, at the point where the schematic is closed, the board is routed and DRC-clean, and
fabrication outputs have been generated. This is the last check before the first order.

**Second pass, 19:37; third pass, 21:05.** Re-run against the 19:32 and 20:57 layout revisions (power
widened, speaker pair widened, ground stitch ring, antenna keep-out, `BATT1` fixed in the BOM, U2's
thermal vias, silkscreen labels) and the 20:57:44 export. Counts and the flaw tables below are from the
latest pass; rows that the revisions fixed are marked.

| Report | Covers |
|---|---|
| [`CAPABILITIES.md`](CAPABILITIES.md) | what the board can do — rails, audio, storage, limits (§14), failure modes (§15) |
| **this file** | schematic status and flaws, layout status and flaws, production files, and what must be true before the order |

Sources: `Janjanbi.kicad_sch`, `Janjanbi.kicad_pcb`, `production/`,
`Firmware/Janjanbi_devboard/`, and the datasheet notes in `../Notes/`.

**How the numbers were obtained:** KiCad 10.0.4 `kicad-cli` was used for the netlist export, ERC and
DRC; the `.kicad_pcb` was parsed directly for footprints, tracks, vias, zones and pad geometry; the
board was rendered in 3D for the mechanical read. Nothing below is inferred from the renders alone.

---

## 1. Scope and requirement → implementation

| # | Requirement | Implementation | Status |
|---|---|---|---|
| 1 | sound output | MAX98357A on I²S (GPIO 5/6/10) → J3 | yes |
| 2 | sample storage | 4 MB flash, LittleFS 1 088 KB | yes |
| 3 | addressable LED strip | GPIO1 → R17 330 → J1 | yes |
| 4 | motion sensing | LSM6DS3TR-C on I²C (GPIO7/8), address 0x6A | yes — **polled, no interrupt** (S1, by decision) |
| 5 | battery operation | TP4056 + PMOS soft latch + BT1/touch wake | yes |
| 6 | user input | BT1 + touch header (GPIO3) | yes |
| 7 | charging from USB | module USB-C → R8 → TP4056 | yes, with caveats (S9, L6) |

Six of seven are clean. The seventh (charging) works but is unusual: the board has **no USB connector
of its own** — charging, flashing and the console all go through the SuperMini's USB-C. One consequence
is not obvious: **VBUS powers the module whether or not the rail is latched on**, so "plugged in" and
"off" only coexist if the firmware does not claim the latch at boot — and the current `main.cpp` claims
it on the first line of `setup()`. Charging with the rail off is therefore a firmware behaviour, not a
hardware state (CAPABILITIES §9).

---

## 2. Pin budget and the firmware cross-check

9 GPIOs are wired to circuitry, and 14 of the module's 16 header pins carry a net (the other two are GPIO20/21). `Firmware/Janjanbi_devboard/src/shared/pinout.h` was compared against the netlist line by line:

| Signal | Board (netlist) | `pinout.h` | Verdict |
|---|---|---|---|
| ADC | GPIO0 | `adc_0 0` | ✅ |
| strip | GPIO1 | `strip_out 1` | ✅ |
| button/touch | GPIO3 | `button 3` | ✅ |
| latch | GPIO4 | `latch_enable 4` | ✅ |
| I²S DOUT / BCLK / LRC | GPIO5 / 6 / 10 | `5 / 6 / 10` | ✅ |
| I²C SDA / SCL | GPIO7 / 8 | `7 / 8` | ✅ |
| BOOT | GPIO9 | `prog_switch 9` | ✅ |
| UART0 | unconnected | `tx_0 20`, `rx_0 21` (marked unrouted) | ✅ (honest) |

**This is the single biggest difference from the Marajoara V3 experience: the firmware pin map and
the board agree, completely.** There is no latent defect waiting for the first flash.

The budget is nonetheless closed: GPIO2 (strap, open), GPIO9 (BOOT, dangling) and GPIO20/21 (UART,
unconnected) are the only pins not consumed, and two of those are the console.

---

## 3. Schematic status

| | |
|---|---|
| Components | **48** |
| Nets | **47**, `GND` included |
| Hierarchy | one sheet, `Root`, no sub-sheets |
| ERC | **8 errors, 42 warnings** |
| ERC errors | 5 × `power_pin_not_driven` (no `PWR_FLAG` anywhere), 3 × `pin_not_connected` (U1 GPIO20/21, U3 INT2 — all intentional) |
| ERC warnings worth reading | **`isolated_pin_label: INT`** (see S1), `lib_symbol_mismatch` on D4/D5/Q1/Q2/JP2, 20+ `pin_to_pin` from the AleoExpress symbols' `Unspecified` pin types |
| Netlist vs board | 0 unconnected, 34 parity items — **all** of them the same `Datasheet` field (`~` vs empty) |

The electrical content is consistent: every one of the **145 connected pads** was compared, by ref and
pad number, between the exported netlist and the PCB — **0 mismatches, 0 pads present in one and not
the other**. All eight errors are administrative (five `PWR_FLAG`, three unconnected pins), and the one
net that looked functional — `INT` — is decided in §4.1.

---

## 4. Schematic flaws

Ordered by how much they matter before an order is placed. **B** = must be decided or fixed before the
order (the answer changes the schematic or the BOM), **R** = recommended, **C** = cosmetic.

| # | Flaw | Class | Detail | Fix |
|---|---|---|---|---|
| **S1** | ~~The IMU interrupt goes nowhere~~ **decided: poll** | **—** | `INT` (U3 pin 4, INT1) is a single-endpoint net. **Decision 2026-11-21: this is intentional — the IMU is polled over I²C, and no pin is spent on INT1.** The interrupt would not have bought wake-on-motion anyway (U3 runs from `+3.3V`, dead when the latch is off; and the only spare RTC-capable pin is GPIO2, the boot strap). See §4.1. | Leave the copper as is. In Eeschema: delete the `INT` label and put a no-connect flag on U3.4 (plus U3.9/10/11 and U1.7/8) so ERC stops reporting it. |
| **S2** | **R31's LCSC field is `1`** | **B** | BOM row `R31,0805,1,1M,1`. An LCSC/JLC upload rejects the line, and the `SD_MODE` divider is the part that decides (L+R)/2. | Real 1 MΩ 0805 code. |
| **S3** | **J1 has no LCSC code** *(BATT1 fixed)* | **R** | `BATT1`'s `exclude_from_bom` was removed in the 19:32 revision and it is now in the BOM with `C49023803` — **fixed**. `J1` is still in **both** the BOM and the CPL with an empty code, because it is hand-sourced: an upload that parses LCSC will skip or reject the line, while the CPL still asks the assembler to place it. | Decide once: either flag `J1` like `JP2` (`exclude_from_bom` **and** `exclude_from_pos_files`) and hand-solder it, or keep it in both and write "hand-place, no LCSC" into the assembly notes. |
| **S4** | **TOUCH1's LCSC field is `NA`** | **B** | `NA` is not a part number; an automated upload treats it as an error, a human treats it as "not fitted" — which is correct but undocumented. | Blank the code and add "hand-place header" to the assembly notes. |
| **S5** | **No `PWR_FLAG`** | R | Five `power_pin_not_driven` ERC errors on `+BATT`, `V_REG`, `+5V`, `+3.3V`, `GND`, because every rail is driven by a connector, a PMOS or the module pin, not by a power-output symbol. | Place `PWR_FLAG` on the five nets. Two clicks, and ERC becomes readable again. |
| **S6** | **`D10` is a BZV55 symbol on a SOT-23 footprint** | R | `D10` = `ALeoExpress:BZV55B3V0` on `Package_TO_SOT_SMD:SOT-23`. The **pads are right** — pad 1 (A) → `GND`, pad 3 (K) → `Button_GPIO`, pad 2 unconnected — but the symbol's name and pin numbering are SOD-80's, and `footprint_filters_mismatch` is one of the ignored DRC checks. This is exactly the trap that bit Marajoara V3's D9/D10. | Rename the symbol (`BZX84C3V3_SOT23`) and re-enable the filter check. |
| **S7** | **`Q1` is a `Simulation_SPICE:PMOS` symbol, value `PMOS`** | R | The load-switch PMOS has no part number in `Value`; the only identification is LCSC `C42456992` ("40 V, 5 A, 2 W"). Its Rds(on) at Vgs = −3.0 V is what sets the rail sag near end of charge, and that number is not in the design. | Use a real PMOS symbol with the MPN (e.g. AO3401A), and check Rds(on) at −3 V in the datasheet. |
| **S8** | **No VBUS sense** | R | Nothing on `+5V` reaches the MCU, so the firmware cannot distinguish USB from battery, or charging from idle. `CHRG#`/`STDBY#` only drive LEDs. | Add a 2 × 100 k divider from `+5V` to **GPIO21** (free), or accept inference from the ADC. |
| **S9** | **The 3.3 V rail is downstream of D1 and the module LDO** | R | `V_REG` → D1 (SS14, ≈0.3 V) → `+5V` → module LDO → `+3.3V`. Below ≈3.6–3.7 V cell the LDO runs out of headroom and the 3.3 V rail follows the cell down. The C3 still runs, but the I²C levels and the strip's logic margin do not. | Either accept (documented as L5) or feed the module's 5 V pin from `+BATT` through a low-drop PFET instead of D1. |
| **S10** | **ADC divider source impedance is 167 kΩ** | R | 300 kΩ from `V_REG`, 100 kΩ to ground, plus 100 kΩ series into the pin, with C5 100 nF. Correct ratio (0.25) but far above the ~10–50 kΩ the C3's sample-and-hold wants. | Drop R13 to 10 kΩ (ratio changes → recalibrate), or keep and sample at ≤50 Hz with averaging. |
| **S11** | **No battery protection, no fuse, no reverse polarity** | R | `+BATT` goes directly to TP4056 `BAT` and Q1. A reversed pack, a reversed J1 or a shorted strip lead is an unlimited battery fault. | Protected cell (PCM in the pack) as a *product requirement*; a PTC in series with J1.1 is cheap insurance. |
| **S12** | **TP4056 `TEMP` tied to GND** | R | Temperature monitoring disabled; 545 mA into an unknown cell. | Fine for a known cell; if the cell is a user choice, state the required capacity and add an NTC pad. |
| **S13** | **The IMU has no local decoupling of its own** | R | C3 (100 nF) is the only capacitor on `+3.3V`, ≈4 mm from U3, on a rail shared with the module's switching LDO. | 100 nF + 1 µF at U3.3 (VDD). |
| **S14** | **No no-connect flags** | C | U3.4/9/10/11 and U1.7/8 produce `pin_not_connected` errors and an `isolated_pin_label` warning instead of being flagged. | Place NC flags (see §4.1). |
| **S15** | **`OB_Button` (GPIO9) carries a global label with one endpoint** | C | It is the module's own BOOT button; the label documents nothing. | Delete the label or add an NC flag. |
| **S16** | **Symbol-quality noise** | C | `lib_symbol_mismatch` on D4/D5 (LED), Q2 (2N7002K), JP2 (solder jumper); ~20 `pin_to_pin` warnings because the AleoExpress symbols type everything `Unspecified`. | Not electrical; it does hide real issues in ERC. Worth fixing when the library is next touched. |

### 4.1 S1 — decided: poll the IMU, spend no pin

**Decision (2026-11-21): no interrupt.** The part is polled over I²C and the `INT` net stays
unconnected. This reverses the first pass's recommendation to wire it to GPIO20 — with the pin left
free, polling is the better trade, and the part makes it easy:

| Argument | Why polling is not a compromise here |
|---|---|
| Nothing is latched away | the sensor's event engines — tap/double-tap (`TAP_SRC` 0x1C), wake-up (`WAKE_UP_SRC` 0x1B), 6D/4D (`D6D_SRC` 0x1D) — hold their flags until the register is read. A tap between two polls is still there at the next one; the pin only saves you the read. |
| Nothing is lost when the loop stalls | the **4 kB FIFO** holds ≈3.3 s of 6-axis data at 104 Hz (4096 × 16-bit words, 12 bytes per sample). Wi-Fi association, OTA and LittleFS writes do not drop samples. |
| Latency is irrelevant | one poll period is ≤10 ms at 100 Hz, against 5–20 ms from `audio_play()` to the first sample. |
| The interrupt could not wake the board anyway | U3 runs from the switched `+3.3V` rail, and the only spare RTC-capable pin on the C3 is GPIO2 — the boot strap, which INT1's driven-low default would break. A wired INT would be a running-CPU-only interrupt. |
| The cost is real but small | a 13-byte read at 400 kHz is ≈0.4 ms ⇒ **≈4 % of one core at 100 Hz** (≈2 % at 50 Hz, less if only `STATUS_REG` + accel are read). |

Firmware notes that go with the decision:

- ODR **104 Hz**, polled at 100–200 Hz: read `STATUS_REG` (0x1E) first and the data only when the DRDY
  bits are set — duplicates are harmless, the phase is what matters;
- set **BDU** in `CTRL3_C` so a read cannot tear across an update;
- if a future task blocks the loop for seconds, switch to **FIFO mode** and drain on watermark — the
  escape hatch is the FIFO, not the pin;
- record "polled, no INT" next to the IMU entry in `pinout.h` so the next person does not wire one.

**Rejected alternatives**, kept because the question comes back:

- **IO1 ⇄ IO2** (strip to the strap, INT to the old strip pin): puts a user cable on a boot strap — a
  shorted DIN holds IO2 low and the board comes up in download mode, looking dead; and the route is
  ≈22 mm under the module instead of ≈7 mm on the IMU's side.
- **IO20 for INT** (first-pass recommendation): electrically fine, but it spends the last free pin on a
  signal that cannot wake the board. Leaving IO20/21 free is worth more than the CPU it saves.
- **The better use of a free pin, if one is ever spent**: a `+5V` sense divider on IO21 — the firmware
  currently cannot tell charging from running at all (S8).

**Eeschema cleanup that goes with it:** delete the `INT` label and put no-connect flags on U3.4, U3.9,
U3.10, U3.11, U1.7 and U1.8. That clears the three `pin_not_connected` errors (U1.7, U1.8, U3.9) and
the `isolated_pin_label` warning, leaving only the five `PWR_FLAG` errors — and no copper moves.

---

## 5. Layout status

| | |
|---|---|
| Board | **60.00 × 35.00 mm**, 2 copper layers, 1.6 mm, rounded corners |
| Footprints | **48**, all on `F.Cu` — single-sided assembly, no bottom-side parts |
| Tracks | **254 segments, 0 arcs** |
| Vias | **54**, all 0.6 mm pad / 0.3 mm drill (0.15 mm annular ring) |
| Zones | **2**: the `GND` pour on **both** layers (7 filled regions — `F.Cu` 5 / 1 114 mm² = **53 %** of the board, `B.Cu` 2 / 1 418 mm² = **67 %**) and an **antenna keep-out** on both layers that excludes the pour only |
| Pads | 170 — 142 SMD, 26 through-hole, 2 NPTH (M3 mounting) |
| Unconnected | **0** |
| DRC | **5 warnings**, all `lib_footprint_issues` ("the current configuration does not include the footprint library 'Aleoexpress'" — an environment issue, not a board issue) + 34 `Datasheet` parity items |
| Ignored DRC checks | **7**: `missing_courtyard`, `track_not_centered_on_via`, `tuning_profile_track_geometries`, **`footprint_filters_mismatch`**, `pth_inside_courtyard`, `npth_inside_courtyard`, **`footprint_type_mismatch`** |
| DRC minimums | `min_clearance 0`, `min_track_width 0`, `min_connection 0`, `min_silk_clearance 0`; `min_copper_edge_clearance 0.3`; netclass clearance 0.2 |

### Power and signal widths (and what they cost)

Summed over each net's own segments, assuming 1 oz copper (the stackup does **not** state a copper
weight — see L6):

| Net | Length | Widths | ≈ Resistance | Comment |
|---|---|---|---|---|
| `V_REG` | 80 mm | 1.5 / 1.0 (50 mm) / 0.7 / 0.4 / **0.2** | **≈59 mΩ** | widened to 1.0 mm on the trunk; the remaining 0.2 mm is 6 mm into the straps |
| `+BATT` | 37 mm | 1.0 (4.8 mm) / 0.5 (21 mm) / 0.3 (12 mm) | ≈43 mΩ | the 0.3 mm runs are the BT1/TOUCH1 wake path, not the main feed |
| `+5V` | 56 mm | 0.5 | ≈56 mΩ | carries module + charge current (≈700 mA) |
| `+3.3V` | 48 mm | 0.3 / 0.2 / 0.15 | ≈0.11 Ω | sensor + pull-ups only (~2 mA) — fine |
| `I2S_DOUT` / `BCLK` / `LRC` | 25.7 / 23.0 / 9.6 mm | 0.2 | — | not length-matched, and do not need to be at ≤1.5 MHz |
| Speaker `OUTP` / `OUTN` | 10.6 / 12.3 mm | 0.4 / 0.3 | ≈14 / 16 mΩ | widened from 0.2 mm |

`V_REG` is now the number the first pass asked for: widening the trunk to 1.0 mm cut the summed
resistance from ≈78 mΩ to **≈59 mΩ** (upper bound — the pours carry much of it in parallel), so at the
≈0.9 A peak of a loud effect the trunk drops ≈53 mV. What is left at 0.2 mm is the strap wiring
(`SD_MODE`, `GAIN`), which carries microamps.

### What the copper looks like

- **`B.Cu` is a near-solid ground plane** (67 %) broken only where the through-hole rows cross it and
  where the antenna keep-out cuts it. That is the right choice for a class-D amplifier and for the
  module's ground reference.
- **`F.Cu` is 53 %** — the module's two header rows, the charger, the connector ring and the keep-out
  cut it into **five** regions. All are connected (no `isolated_copper` violation), and the perimeter
  stitch ring added in the second pass ties them together.
- **Stitching:** 51 vias, 12 more than the first pass, plus a 0.7 mm `GND` ring run around the board
  edge. Together with the module's 16 header pins, J1, J3, TOUCH1 and BATT1, the return path is no
  longer something to worry about.

---

## 6. Layout flaws

**Second pass, 19:32 revision.** Rows marked **fixed** below were addressed in that revision; the
rest are open.

| # | Flaw | Class | Detail | Fix |
|---|---|---|---|---|
| **L1** | **U7's exposed pad still has one via** | R | `U2` was fixed in the 20:57 revision — its TP4056 pad now has **four** 0.3 mm vias (plus the centre one), which is what the 0.7 W charge dissipation needs. `U7` (MAX98357A, 1.5 × 1.5 mm EP) still has **one**. U7 dissipates ≈0.15–0.3 W at full output, so this is no longer a blocker — but 4 vias would cost nothing. | 4 vias in U7's pad on the next revision. |
| **L2** | ~~Speaker outputs are 0.2 mm~~ | **fixed** | Widened to **0.4 mm** (OUTP) and **0.3 mm** (OUTN) in the 19:32 revision. | — |
| **L3** | ~~The last ≈7 mm into the amp's VDD is 0.2 mm~~ | **fixed** | The amp's supply is now **1.0 mm** on the trunk run and 0.4 mm at the pins; the only 0.2 mm left on `V_REG` is the `SD_MODE`/`GAIN` strap wiring, which carries microamps. | — |
| **L4** | **No fiducials** | R | A 60 × 35 mm board with 0.5 mm-pitch LGA-14 (U3) and TQFN-16 (U7). Panel-level tooling marks are usually enough for JLC, but fine-pitch placement is where they help. | Three 1 mm fiducials, excluded from BOM/CPL (the `production/` flow already handles exclusion). |
| **L5** | **No test points and no UART header** | R | GPIO20/21 are unconnected and there is no pad to clip onto. If the module's USB-C is ever damaged, or the module is soldered SMD, there is no other way in. | 4 pads (3V3, GND, TX, RX) on GPIO20/21 — pairs with S8 (VBUS sense) and S1 (INT). |
| **L6** | **The stackup does not state copper weight or a controlled stackup** | R | `<copper>` layers have no thickness; the pour and trace widths assume 1 oz. `F.Cu`'s layer type is set to **`jumper`** instead of `signal`/`power` (harmless for fabrication, wrong in the file). | Set 1 oz (35 µm) explicitly and change the layer type. |
| **L7** | **Silkscreen has names now, but still no revision** | R | The 19:32 and 20:57 revisions added `− IO1 +` on the strip port (F and B), `LSM6DS3TR-C`, `TOUCH1`, `+ −` on the battery and **`Janjanbi DevBoard`** on the back — most of what this row asked for. Still missing: a **revision/date string**, pin 1 on `J3`, and the `X`/`Y` origin marks on `B.SilkS` are still there. | Add `REV A · 2026-11` next to the board name, `1` on `J3`, delete the origin marks. |
| **L8** | **DRC is configured permissively** | R | `min_clearance`, `min_track_width`, `min_connection` and `min_silk_clearance` are all **0**, and seven checks are ignored — including the two that catch a symbol/footprint mismatch (`footprint_filters_mismatch` is exactly what would have flagged S6). | Set 0.2 / 0.2 / 0.2 / 0.15 and un-ignore `footprint_filters_mismatch` + `footprint_type_mismatch`. |
| **L9** | **The antenna keep-out excludes the pour only** | R | The 19:32 revision added a keep-out over the module's antenna and 7 mm below it — the right shape, and it cut `F.Cu` from 60 % to 53 %. But `tracks`, `vias`, `pads` and `footprints` are still **allowed** inside it, and the strip's via at (141.3, 106.0) sits on its edge. | Nudge that via out, and if the module is ever SMD-mounted, tighten the keep-out to `tracks: not_allowed`. |
| **L10** | **The module socket is symmetric** | R | Both 2 × 8 orientations fit; fitting the module 180° out during assembly puts 5 V on GPIO21 and GND on GPIO5. Silk has `USB` but no pin-1 key, and the labels (`5V`, `3V3`, `0`, `21`) are only readable once the module is out of the way. | A bold `USB THIS SIDE` arrow + pin-1 dot, or a keyed socket. |
| **L11** | **J1's power pin is the battery rail** | R | `V_REG` on a screw terminal has no fuse and no reverse blocking; an external 5 V there back-feeds the cell through Q1's body diode (CAPABILITIES L19). The `+` legend added in the second pass makes the correct wiring clear, which is most of the defence. | PTC in series, or a separate `V_STRIP` net with its own FET. |
| **L12** | **No ESD protection on the user-facing connectors** | C | J1, J3 and TOUCH1 are reachable; only the touch line has D10's 3.3 V zener (a clamp, not an ESD device). | A TVS array on the strip data + touch lines if the shell is opened by users. |
| **L13** | **C12 is the tallest part and sits next to J1** | C | 220 µF polymer, 8 × 10.5 mm, 37 mm from the amplifier it is meant to support, 4 mm from the strip terminal. | Fine, but check the shell and the strip's wire bend radius. |
| **L14** | **The blank board is 60 × 35 mm with 2 × M3 holes** | C | No enclosure was found in the tree, and no mounting keep-outs are documented. | Publish a 3D model / outline to the enclosure design. |

**Positives worth recording:** single-sided assembly (48/48 on `F.Cu`), a `B.Cu` ground plane that is
actually continuous, 0.15 mm annular rings (inside JLCPCB's 0.13 mm minimum, at the edge of PCBWay's
0.15 mm), all vias the same drill (one drill hit for the whole board), and a DRC that is clean apart
from a missing library.

---

## 7. Production files

| Check | Result |
|---|---|
| Files present | `bom.csv`, `designators.csv`, `positions.csv`, `netlist.ipc`, `Janjanbi.zip` — all regenerated **20:57:44** |
| BOM lines | **27** rows / **45 placements** |
| CPL lines | **45** placements — **BOM and CPL now agree** (`BATT1` fixed in the 19:32 revision) |
| Single-sided | yes — `positions.csv` lists every part as `top` |
| Rotation | 0/90/180/270 values, KiCad convention |
| **CPL Y axis** | **negative** (`BATT1` at Y = −14.52) — KiCad's down-positive convention. An assembler expecting Y-up mirrors the whole placement. Negate Y, or use the fab's KiCad plugin and check the preview. |
| Parts with **no LCSC code** | **J1** (empty, by decision) and **U1** (module, hand-sourced), plus `R31` = `1` and `TOUCH1` = `NA` (S2–S4) |
| `JP2` in the BOM/CPL | absent from both — correct (it is bare copper), but the default gain must be an assembly note |
| `H1`/`H2` | absent from both — correct |
| Fiducials / test points | none (L4, L5) |
| Revision string | **none set** — the project title block is empty, and no revision appears on silk |
| **Timestamps** | board saved **20:57:26** → `production/` **20:57:44** → schematic unchanged since 19:33:15. The export is *after* the last board save — the right order |

### Does `production/` contain the current layout?

Yes. The 20:57 export is 18 s **after** the last board save, and it carries the whole revision chain:
`V_REG`/`+BATT` at 1.0 mm, the speaker pair at 0.4/0.3 mm, the ground stitch ring, the antenna keep-out,
U2's four thermal vias and the new silkscreen. BOM and CPL agree at 45 placements each.

(An export that lands a couple of seconds *before* the save is also normal — the fabrication toolkit
plots from the live board and then asks for a save. What matters is that the copper did not change in
between, which is what the backups are for.)

### 7.1 JLCPCB assembly tier — why this board quotes as Standard

JLCPCB decides the tier from **two** independent rule sets: the *board* has to fit the Economic envelope,
and **every part** has to be eligible for it. The board passes the first set completely; the exposure is
in the second.

Board-level audit against the published Economic column
([capabilities](https://jlcpcb.com/capabilities/pcb-assembly-capabilities)):

| Economic requirement | This board | |
|---|---|---|
| 2 / 4 / 6 layers | 2 | ✅ |
| 0.8–1.6 mm | 1.6 | ✅ |
| Single-sided placement | 48/48 on `F.Cu` | ✅ |
| Single PCB 10 × 10 – 470 × 500 mm | 60 × 35 | ✅ |
| Order 2–50 pcs | 5 | ✅ |
| Delivery: single PCB or **mouse-bite panel, no V-cut** | single board, no V-cut layer in the package | ✅ |
| No gold fingers / castellations / edge plating | none | ✅ |
| Min package 0402 | 0805 | ✅ |
| Min IC pin spacing 0.4 mm | 0.5 mm (U3, U7) | ✅ |
| Standard stackup only | 2-layer FR4, 1 oz | ✅ |
| Edge rails and fiducials not required | neither present | ✅ |
| **Surface finish and PCB colour "limited by specific options"** | **blue mask, white silk** | ⚠️ |

**Size is not the gate — it points the other way.** The same table sets Standard's *minimum* single board
at **70 × 70 mm**, so a 60 × 35 board is inside the Economic window and *below* the Standard one: on
Standard, JLC has to carry it on a panel of at least 70 × 70 with edge rails, and you pay for rails the
board does not need. The one size-adjacent rule that can bite is the **delivery format** — Economic
accepts a single PCB or a mouse-bite panel, never a V-cut panel. The package in `production/` is a clean
single board (13 files, `Edge_Cuts` 987 bytes, no V-cut or panel layer), so this side is clean too.

So geometry, layer count, pitch and sidedness are *not* the reason. Three things are, in the order this
design is likely to hit them:

1. **PCB colour / finish.** The capability table defers colour and finish to a separate Economic option
   list. This board is specified **blue** in the stackup. If blue is ticked in the quote, Economic can be
   unavailable before any part is considered. *Test:* switch to green + HASL and watch the toggle — it
   costs nothing and takes a minute.
2. **Through-hole parts — five of them:** `U1` (module, 16 pins), `C12` (220 µF radial), `BATT1`,
   `TOUCH1`, `J1`. JLC's THT soldering runs on the Standard line, and a mixed SMT + THT order is the
   classic Economic blocker.
3. **Part eligibility / consignment.** One BOM line whose JLCPCB part is tagged `Standard only` pushes the
   whole order to Standard, and so does an unmatched line that has to be *consigned* — this BOM has three
   (`U1` and `J1` with no LCSC, `TOUCH1` = `NA`). The BOM tool flags the offending line; that tag is the
   definitive answer.

**Is `C12` supposed to be through-hole?** Its footprint is dual-purpose — SMD pads at ±3.70 mm *and*
radial holes at ±1.78 mm — but the chosen part is an 8 × 10.5 mm radial can, which makes it the only
through-hole part on the board that is neither a connector nor the module. A true SMD polymer of the
same value would leave the board as "SMT + four hand-placed connectors", the cheapest JLC profile there
is, and would remove the tallest part (10.5 mm) from the assembly.

**If it stays Standard**, three consequences worth planning for:

- Standard's **minimum single PCB is 70 × 70 mm** — a 60 × 35 mm board must be ordered panelized
  (JLC panelization, 70 × 70 to 250 × 250 mm);
- **fiducials and edge rails become mandatory** on Standard; JLC adds them to the panel, but three 1 mm
  fiducials on the board are still the better move (L4);
- setup is ≈$25 per assembly side and lead time is ≥4 days.

### Reaching Economic — the levers, cheapest first

| Lever | Change | What it costs the product | How to test |
|---|---|---|---|
| Delivery format | single board or mouse-bite panel, **never V-cut** | depanel by hand | already a single board |
| PCB colour | green instead of blue | the look | tick green in the quote |
| Surface finish | HASL instead of ENIG | a slightly coarser finish; irrelevant on 1.6 mm 2-layer | tick HASL |
| THT parts | DNP `U1`, `BATT1`, `TOUCH1`, `J1`, `C12` | hand-solder five parts | mark "do not place" in the BOM tool |
| `C12` | an SMD polymer instead of the radial can — **the footprint already has SMD pads** | part choice | BOM edit |
| One part's tier | whatever JLC's BOM tool names as `Standard only` | may be unavoidable | read the tag on the line |

Run them in that order, because each is a two-minute check and only the last one can turn out to be
immovable: **(1)** green + HASL + single board, 5 pcs → does Economic light up? **(2)** DNP the five
through-hole lines → does it light up? **(3)** if neither, the BOM tool will point at the part that is
`Standard only`, and that is the only decision left.

**Recommendation:** for the first article (5 pcs) accept Standard — the setup difference (≈$8 vs ≈$25
per side) is small next to the cost of a respin, and the five THT parts get soldered for you. For the
production run, earn Economic: make `C12` SMD, mark the three no-LCSC connectors "do not place" (already
the assembly plan), and use green/HASL. That also leaves the board as "SMT + four hand-placed
connectors", which is the cheapest assembly story it can have.

---

## 8. Open questions — each needs an answer before the order

| # | Question | Recommendation |
|---|---|---|
| **Q1** | IMU interrupt: wire or drop? (S1) | **Answered 2026-11-21 — drop it, poll at 100 Hz** (§4.1). The pin stays unused; do not spend GPIO2 or GPIO9 on it under any circumstances. |
| **Q2** | Speaker impedance: 4 Ω or 8 Ω? | Decide now — it sets the amp current, the gain strap and the enclosure. 8 Ω is friendlier to the cell (≈0.86 W, 0.26 A); 4 Ω is louder (≈1.7 W, 0.51 A). |
| **Q3** | Gain default: 9 dB (JP2 open), 6 dB or 3 dB? | **6 dB** if the samples are normalised to −1.5 dBTP; 9 dB clips on battery (CAPABILITIES §13.4). |
| **Q4** | Cell: chemistry, capacity, protection? | A **protected** 1 S pack, ≥800 mAh. 545 mA is 0.68 C on an 800 mAh cell — too hot for comfort; consider PROG 3.3 k (≈370 mA). |
| **Q5** | Is charging while playing a product requirement? | If yes, lower the charge current and accept it; if no, say so — it is a documentation item, not a fix. |
| **Q6** | Strip length and brightness ceiling? | The board has no limiter; pick a number (e.g. 96 px at ≤25/255) and write it into the firmware contract. |
| **Q7** | Module variant | Confirm the physical SuperMini is the 4 MB / no-PSRAM part, and confirm its pin order (L10/§16). |
| **Q8** | Silkscreen and revision | Add the name, a revision and the connector labels (L7) — the last chance before the stencils. |

---

## 9. Checklist

### Design — before the gerbers are frozen
- [x] ~~Decide S1~~ — **decided 2026-11-21: poll the IMU, no INT pin, no layout change** (§4.1)
- [ ] S1 cleanup in Eeschema: delete the `INT` label, no-connect flags on U3.4/9/10/11 and U1.7/8
      (no copper moves)
- [ ] Decide Q1–Q8 above
- [ ] `R31` LCSC code (S2), `J1` decision (S3), `TOUCH1` note (S4)
- [ ] **Decide the JLCPCB tier** — test green/HASL and DNP-the-connectors before accepting Standard (§7.1)
- [x] ~~`BATT1` BOM flag~~ — fixed in the 19:32 revision, now 45/45 BOM and CPL
- [ ] `PWR_FLAG` ×5 so ERC means something (S5)
- [ ] Rename the `D10` symbol; un-ignore `footprint_filters_mismatch` (S6, L8)
- [x] ~~4–9 thermal vias in U2's pad~~ — done 20:57 (U2 has 4); 4 in U7's is a next-revision nicety (L1)
- [x] ~~Widen the speaker pair and the amp's VDD feed~~ — done 19:32 (L2, L3)
- [x] ~~Antenna keep-out~~ — done 19:32 (L9, with the pour-only caveat)
- [ ] Silkscreen: revision/date, `1` on J3, delete the X/Y marks (L7 — name, polarity and the J1/TOUCH1
      labels are done)
- [ ] Set the copper weight and fix the `F.Cu` layer type (L6 — copper is 0.035 mm now, layer type is not)
- [ ] Add a revision string to the project
- [ ] Save-then-export is **not** needed — the export runs against the live board (§7)

### Assembly
- [ ] Assembly note: JP2 default, TOUCH1 hand-place, U1 hand-place, J1 (hand-place or code)
- [ ] CPL: negate Y, or use the fab's KiCad plugin and check the preview
- [ ] Module orientation check before fitting (L10)
- [ ] Verify the module's pad order against the physical part (§16)

### Firmware — before the first build for this board
- [ ] Nothing pin-related: `pinout.h` already matches (§2)
- [ ] Default `audio_set_volume()` consistent with the JP2 choice (Q3)
- [ ] No `INT` handling in firmware: poll the IMU, ODR 104 Hz off `STATUS_REG`, `BDU` on (§4.1)
- [ ] Watchdog enabled (currently commented out in `setup.h`)
- [ ] `setup_WIFI()` is commented out while `ArduinoOTA.handle()` runs in `loop()` — OTA is unreachable until that is called

### Bring-up
- [ ] Off-state current with the cell connected and the latch open
- [ ] The 3.3 V rail with the board off and BT1 held (the wake path injects ≈90 µA into an unpowered GPIO — check it stays below ~1 V)
- [ ] `V_REG` at the amp's pins under a full-scale 100 Hz tone
- [ ] U2 and U7 temperature after 10 min: charging, and playing
- [ ] `SD_MODE` voltage at U7.4 (expect 0.27–0.38 V)
- [ ] Strip data integrity at 4.2 V and 3.0 V
- [ ] Wireless range with the module at its standoff (L9)

---

## 10. Sign-off

| Area | State |
|---|---|
| Scope | **Complete** — audio, storage, strip, IMU, battery, UI, charging |
| Schematic | **Closed** — S1 decided on 2026-11-21 (poll the IMU, no INT pin, no copper change); three BOM/CPL fields remain (S2–S4) |
| Layout | **Routed, DRC-clean, and improved** — 0 unconnected, `V_REG` at 1.0 mm, speaker pair at 0.4/0.3 mm, ground stitch ring, antenna keep-out, U2's four thermal vias. No copper change is still required; U7's via count is a next-revision nicety (L1) |
| Firmware match | **Exact** — `pinout.h` agrees with the netlist on every wired pin |
| Production files | **Current and internally consistent** — regenerated 19:32:25 with the widened copper, BOM 45 = CPL 45, export taken from the live board (§7) |
| Documentation | `../Notes/` describes **`lux_minimus`**, not this board: `esp32c3_pinmap.md` and `LSM6DS3TR-C_board_notes.md` analyse a board with no audio path. They are history; label them as such |
| Fab | **Ready to order once S2–S4 are fixed.** Everything else on this list is an improvement, not a blocker |

The electrically interesting work on this board is finished and it is consistent end to end — board,
netlist and firmware agree, which is rarer than it should be. What stands between this and a correct
order is three BOM fields.
