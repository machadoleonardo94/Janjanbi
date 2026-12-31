# Janjanbi layout reasoning

> **Status:** current · verified 2026-12-26 · owner hardware

Why the Janjanbi boards are laid out the way they are, and what they teach for the next board.
It is written in the same shape as `echoes_layout_reasoning.md` (Echoes of Termina repository), so the notes from
all boards can be merged into shared guidelines for AleoExpress and Olibra. **Section 10 is the part to merge.**

- Checks and pass limits are in the Echoes `PCB audit procedure.md`. They are not repeated here.
- Losses and parts of the main board: [`Power path 2026-12-26.md`](Janjanbi/Docs/Power%20path%202026-12-26.md) and
  [`Layout 2026-12-25.md`](Janjanbi/Docs/Layout%202026-12-25.md).

**How sure we are:** none of the boards has been built. Resistances are calculated from the tracks, and distances come from the
board files. Nothing here has been measured on a bench.

## 1. The short version

1. The boards have the same schematic and parts list. Only the layout differs.
   "Mini" means the 44 x 34 mm board. An earlier 38 x 33 mm trial was dropped on 2026-12-26; it is kept here only for its lessons.
2. The Mini is small because parts sit **under the ESP32 module**. The module must stand on pin headers.
3. Connectors, the large capacitor, the button and the screw holes set the size. Smaller resistors hardly help.
   The smallest board is not the best one: 6 mm more width gave a short power path and a reachable amplifier.
4. Placement decides whether a dense board routes. Moving one capacitor 0.5 mm did more than 12 router attempts.
5. Kelvin routes the signals. A person, or Claude, still draws the battery, strip and amplifier supply.
6. The last 20% is hand cleanup: stubs, tiny segments, single vias on power tracks, labels.

## 2. Two boards, one schematic

| | Janjanbi | Janjanbi Mini |
|---|---|---|
| Folder | `Janjanbi/` | `Janjanbi_mini_44x34/` |
| Size | 60 x 35 mm | 44 x 34 mm, 29% less area |
| Copper layers | 2 | 2 |
| Parts | front only, mostly 0805 | the same parts, front only |
| ESP32-C3 SuperMini | on headers or soldered flat | **on headers only** |
| Mounting holes | 2 x M3 | 2 x M3 |
| Signal track / clearance | 0.2 / 0.2 mm | 0.30 mm standard, 0.25 mm in tight spots / 0.15 mm |
| Via (pad / hole) | mostly 0.6 / 0.3 mm | 0.5 / 0.3 mm, 0.6 / 0.3 mm on supplies |
| Total track | 923 mm | 591 mm |
| Better for | first prototypes, probing, rework | small housings, once the circuit is proven |

**Build the main board first.** On the Mini, the motion sensor and the small parts around it cannot be reached once the
module is soldered. The amplifier can.

## 3. What sets the size

| Tried | Smallest result | How far it was tested |
|---|---|---|
| Same parts, module on the front | 38 x 33 mm | routed, 0 errors, then dropped |
| Same parts, power path first | **44 x 34 mm** | routed, 0 errors, **the Mini** |
| Same parts, module on the back | about 36 x 33 mm | not fully legal, not routed |
| 0402 resistors, mostly 0402/0603 capacitors | about 35 x 33 mm | placement only |

**Why we did not keep the smallest one.** At 38 x 33 mm the amplifier had to sit under the module, so its speaker tracks wound around the
module's pins, and F3 and J1 were at opposite ends of the board. The owner asked for the power path to come before the smallest size, and
for tracks that are easy to repair.

38 x 33 mm is a practical limit, not a proven minimum. The smaller sizes were searched for about 50 seconds each.

**Why we stayed with 0805.** 0402 would save only about 3 mm in width. The owner has some 0402 parts, but few values, and
decided on 2026-12-26 that the gain is not worth it. 0805 is also easier to solder and repair by hand.

**What would make it smaller:** a lower or smaller C12, a smaller strip connector, one mounting hole, or fewer connectors.

## 4. Placement of the Mini

| Block | Choice | Why |
|---|---|---|
| Module | upper left corner, USB at the edge | the cable reaches it, and the antenna end stays inside our keep-out |
| Under the module | U3, its parts, the battery divider, part of the button and latch circuit, U4 (not fitted) | low parts with little current. This is where area is saved |
| Amplifier U7 | beside the module, turned so its outputs face J3 | speaker tracks are 1.8 and 1.7 mm, straight. It can be reached with the module soldered |
| C14 and C13 | C14 0.2 mm from U7's supply pins, C13 next to it | the amplifier draws current in fast pulses |
| C4, 10 uF | 0.5 mm from the module's 5V pin | in the first trial it was 10.4 mm away |
| Battery, Q1, F3, J1 | one run on the front, in the order the current flows | wide and without vias. D6, C12 and U7 branch off it |
| Charger U2 | right side, 9 vias under it | about 1.1 W while charging at 1 A |
| J1 | lower edge under F3, wires leaving outwards | short strip supply, and well away from the antenna |
| C12 | between the button and J1 | next to the strip supply, and not in front of the antenna |
| I2S signals | cross under the module on the back, 22 to 25 mm | low-current digital signals tolerate length better than the speaker or its supply |

### Rules this creates
- **Leave at least 2.5 mm under the module.** The figure is the usual height of header plastic, not a measured one. The tallest parts below
  it are 0805 capacitors, about 1.3 mm.
- **Test before fitting the module.** Check the sensor and rails first, or use sockets.
- **The motion sensor is turned.** U3 is rotated 90 degrees counterclockwise from the main board. Seen from the front with USB up, X points
  up and Y points left. On the main board, X points right and Y points up. The arrows are printed on the back. **Firmware needs a
  different axis setting for each board.**
- **C12 stands upright.** On the main board it can fold flat under the board.

### Check with the real part
- **J1 on the main board.** By KiCad's usual convention, its wire openings face the module, not the edge. Hold a real terminal
  block against the board before ordering. The Mini has it facing outwards.

## 5. Power and ground

Track resistance, calculated for 35 um copper without counting the ground or supply fills:

| Stretch | Main board | Dropped 38 x 33 mm trial | Mini |
|---|---|---|---|
| Battery to Q1 | 3.0 mOhm | 2.9 mOhm | **2.3 mOhm** |
| Q1 to amplifier | 26.4 mOhm | 6.8 mOhm | **4.6 mOhm** |
| Q1 to strip fuse F3 | 3.3 mOhm | 2.4 mOhm | 2.3 mOhm |
| F3 to strip connector J1 | 2.1 mOhm | 9.9 mOhm | **2.1 mOhm** |
| D6 to the module's 5V pin | 49.1 mOhm | 13.1 mOhm | **6.1 mOhm** |
| R8 to the charger's supply pin | not calculated | 14.0 mOhm | 16.9 mOhm |
| Charger to battery | 2.4 mOhm | 6.0 mOhm | 3.7 mOhm |

- **Left to itself, the router took the battery the long way round,** through the charger, in 0.5 mm track (17.6 mOhm in the trial). On the
  Mini the supply was drawn before the router ran.
- **Single vias were the hidden weak spot** in the trial. On the Mini the battery and strip path has no vias. The 5 V to the module has three
  vias where it changes layer; the charger supply has three at one end and two at the other.
- **The parts still lose far more than the copper.** Q1 loses about 135 mV at 1.85 A and D6 about 420 mV at 0.35 A. The Mini does not
  change the battery limits in the power path document.
- **Ground:** both sides are filled and joined by many vias. Removing one track can cut off a piece of fill, so check for islands after every edit.
- **Not checked:** heat. The Mini has less copper around U2 to carry it away.

### Track widths
0.30 mm is the standard, and it is the default in the project file. Of the signal track length, 96% is 0.30 mm or wider and 4% (13 mm)
is 0.25 mm, at U3, U4 and Q1. Nothing is narrower.

- **Set the wide width first, then route.** Kelvin routed all but two links at 0.30 mm. Those two were drawn by hand at 0.25 mm.
- **0.30 mm leaves 0.5 mm pitch pins straight out** with 0.2 mm between tracks. It does not fit between two such pins.
- **The gap between copper is still 0.15 mm at the tightest points.** Wider tracks are easier to solder to; they do not make those gaps larger.

## 6. Order of work that gave the Mini

| Step | What we did | Done when |
|---|---|---|
| 1 | Listed what cannot change: parts, one side, holes, connectors at an edge | limits written down |
| 2 | Placed the parts along the current path, chips turned towards their connectors | no overlaps, capacitors beside their pins |
| 3 | Placed ground vias and tied exposed pads to ground | every ground pad has a way down |
| 4 | Drew battery, strip, 5 V, charger and speaker by hand, then the audio signals and 3.3 V | 0 errors against pads and tracks |
| 5 | Routed the other signals with Kelvin at 0.30 mm, several orders at the same time | at most a few links open |
| 6 | Closed the last links, straightened small steps, stitched ground | 0 open, 0 errors, 0 sharp corners |
| 7 | Labels, logo and polarity marks | readable on pictures of both sides |
| 8 | Full checks on the saved file | see section 8 |
| 9 | Production files, compared with KiCad's own export | identical |

**Room matters more than router settings.** The 38 x 33 mm trial needed about 20 routing attempts. In the first trial at 44 x 34 mm, three of eight
orders finished on the first pass.

## 7. Using Kelvin on a dense 2-layer board

These lessons come mostly from the dropped 38 x 33 mm trial, which was the harder board.

**The order that worked there** (version 0.2.3):

1. speaker pair
2. `GAIN`, `MODE`, `I2S_DOUT`, the tightest amplifier pins
3. power nets
4. the other amplifier and sensor signals
5. everything else
6. ground fill, then ground

Rule behind it: **start where there is only one way out.** Starting with power, or with all the I2S signals, blocked `GAIN` or `I2S_DOUT`.

| Lesson | Detail |
|---|---|
| Remove the ground fill first | with it in place, Kelvin refuses many routes. Fill again at the end |
| Run orders side by side | 8 to 10 runs together took under a minute |
| Move the part, not the setting | with C4 in its first new position, 12 attempts left 2 to 5 links open. After moving C4 by 0.53 mm, the order above routed every signal |
| Read the "blocker" line | it names the pad or track in the way and often how far to move it |
| A partly routed board is not saved | use `--force`, only on a scratch copy |
| The optimizer helps but does not finish | 375 tracks became 252, yet 11 segments under 0.2 mm and 5 sharp corners were left |
| Redraw, do not repair | deleting a messy net and drawing it again was faster and safer than nudging its scraps. An automatic "nudge" script broke a battery joint |

## 8. Final checks on the Mini

| Check | Result |
|---|---|
| Design rules | 0 errors, 0 unconnected, 5 warnings |
| Match with the schematic | 0 differences |
| Electrical rules | 6 errors, 35 warnings, exactly the same as the main board |
| Corners of 90 degrees or sharper, bends off 45 degrees | 0 and 0 |
| Free segments under 0.5 mm | 17, the shortest 0.28 mm. The main board has 14 |
| Ground islands | one 0.3 mm2 sliver at U7 pin 3 has no via of its own. It is joined through the pin |
| Vias under U2 and U7 | 9 and 4 |
| Known exception | C3 is 6.9 mm from the module's 3V3 pin (21.8 mm on the main board). The module has its own capacitor |

**The 5 accepted warnings** are footprints changed on purpose. **Do not run "Update footprints from library" on them:**

| Part | Change |
|---|---|
| U1 | outer solder pads removed, holes only |
| C12 | unused surface-mount pads removed, round outline |
| H1, H2 | clearance reduced to a 6.1 mm circle, enough for a 6 mm screw head |
| J1 | pin 1 triangle removed, because it crossed the board edge. `+ IO1 -` is printed instead |

## 9. Fabrication

| Item | Janjanbi Mini |
|---|---|
| Files | `Janjanbi_mini_44x34/production/`, exported 2026-12-26 |
| Tool | Fabrication Toolkit plugin, with automatic rotation, zone fill and **Exclude DNP** on |
| Board | 2 layers, 1.6 mm, 35 um copper |
| Smallest signal track / clearance / hole | 0.25 / 0.15 / 0.3 mm |
| Parts in both lists | 46, the same list as the main board |
| Left out on purpose | U4 (alternative to D6), JP2 (solder jumper), H1, H2 |
| Fitted by hand | U1, J1 and TOUCH1 have no supplier number |

**How the files were checked,** worth repeating for every board:
- [x] Each layer compared line by line with KiCad's own export: 9 of 9 identical
- [x] Every hole compared with the board: 155 of 155
- [x] The parts list and the placement list name the same parts
- [x] Rotation corrections match the main board, part by part
- [ ] Placement preview on the manufacturer's site, above all U2, U3, U7, Q1, Q2 and the diodes

**Assembly order:** small parts, then test, then C12 and connectors, and the module last.

## 10. For the shared guidelines

"Seen on" says where the rule comes from. A rule seen on one board is a proposal; one seen on several is a good candidate for a standard.

| Rule | Seen on | Applies to |
|---|---|---|
| Work on a copy and replace the main board last | Janjanbi, Echoes, Marajoara | all |
| Agree on placement and capacitor distances before routing | Janjanbi, Echoes, Marajoara | all |
| Draw the main power path by hand, then autoroute signals | Janjanbi, Echoes, Marajoara | all |
| Ground vias first, ground fill last | Janjanbi Mini, Echoes Lite | dense 2-layer boards |
| Route the pins with only one way out first | Janjanbi Mini | dense boards |
| At least two vias where a supply changes layer, three above 1 A | Janjanbi Mini, audit procedure | all |
| Look at parts before copper when voltage is lost | Janjanbi, Marajoara | battery boards |
| Signal tracks 0.30 mm as standard. Use 0.25, 0.20, then 0.15 mm only where a pin or gap requires it | Janjanbi Mini (owner decision, 2026-12-26) | all |
| Turn a chip so its output pins face their connector, before routing | Janjanbi Mini | all, above all amplifiers and regulators |
| Draw the supply as one straight run with branches, parts in the order the current flows | Janjanbi Mini | battery boards |
| Large parts and connectors set the size, not resistors | Janjanbi Mini | small boards |
| Use the space under a module on headers, for low parts only | Janjanbi Mini | boards with plug-in modules |
| Keep metal cans and connectors away from the antenna end | Janjanbi, Marajoara | Wi-Fi boards |
| A turned sensor needs its axes printed and a firmware setting | Janjanbi Mini | boards with motion sensors |
| Name, pins and polarity at every connector | Janjanbi, Echoes, Marajoara | all |
| Compare production files with the board before ordering | Janjanbi | all |
| Export with "Exclude DNP" on | Janjanbi | all with optional parts |

**Common values so far.** These are not limits; ask the manufacturer's current ones before changing them.

| | Roomy board | Dense board |
|---|---|---|
| Signal track / clearance | **0.30** / 0.2 mm | 0.30 mm where it fits, down to 0.15 / 0.15 mm |
| Via (pad / hole) | 0.6 / 0.3 mm | 0.5 / 0.3 mm |
| Battery and supply tracks | 1.0 to 1.5 mm | 0.7 to 1.5 mm, 0.5 mm on short or light branches |
| Label height | 1.0 mm | 0.8 mm |
| Small parts | 0805 | 0805 by hand, 0603 in a factory |

**Still to decide for both brands:** who assembles by default, which parts are kept in stock, board colour, and a revision mark on every
board. Neither Janjanbi has a revision printed yet.

## 11. Still to prove on real boards

- [ ] Height of the header plastic against the parts under the module
- [ ] Direction of J1's wire openings, on both boards
- [ ] Temperature of U2 after 15 minutes of charging, compared with the main board
- [ ] Wi-Fi range with J1's wires and C12 fitted
- [ ] Voltage at the module's 5V pin with sound, strip and Wi-Fi together
- [ ] Motion sensor axes against the printed arrows
- [ ] Noise from the amplifier on the motion sensor, now about 16 mm apart, centre to centre (11 mm on the main board)

Update this document when one of these proves a reason wrong.
