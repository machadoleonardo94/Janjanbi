# Q1 and power path losses, 2026-12-26

For the main board as replaced on 2026-12-26. Everything here is calculated. Nothing was measured.

## Q1: correct
C42456992 is the XR5P04 (XNRUSEMI). Its datasheet drawing shows G and S on the two-pin side and D alone: SOT-23 pins 1 = G, 2 = S, 3 = D.
The board has 1 = `Net-(Q1-G)`, 2 = `+BATT`, 3 = `V_REG`. This matches.
On-resistance: 62 mOhm typical, 88 mOhm maximum at 4.5 V. It is not specified lower; a fit to the datasheet points gives
about 73 mOhm typical and 110 mOhm worst case at 3.7 V.

## Losses from battery, each stretch
| Stretch | Resistance or drop | Assumed current | Loss |
|---|---|---|---|
| BATT1 to Q1, copper | 2.3 mOhm | 1.85 A | 4 mV |
| Q1 | 73 mOhm (110 worst) | 1.85 A | 135 mV (204 worst) |
| Q1 to F3 to J1, copper | 2.8 mOhm | 1 A | 3 mV |
| F3 | 30 mOhm minimum, 120 maximum after a trip | 1 A | 30 to 120 mV |
| Q1 to amplifier, copper | 25 mOhm | 0.5 A | 12 mV |
| D6 SS34 | 0.42 V (typical curve, SS34-E datasheet) | 0.35 A | 420 mV |
| U4 LM66100, if fitted | 91 mOhm typical | 0.35 A | 32 mV |
| D6 to module 5V pin, copper | 49 mOhm | 0.35 A | 17 mV |
| Ground returns, copper | 1 to 3 mOhm | up to 1 A | 1 to 2 mV |

1.85 A = 0.35 A Wi-Fi peak, 0.5 A sound, 1 A strip.

## Voltage at the module's 5V pin, Wi-Fi peak
| Battery | SS34 | LM66100 | SS34, plus sound and strip | LM66100, plus sound and strip |
|---|---|---|---|---|
| 4.2 V | 3.74 V | 4.13 V | 3.64 V | 4.03 V |
| 3.7 V | 3.24 V | 3.62 V | 3.12 V | 3.51 V |
| 3.4 V | 2.93 V | 3.32 V | 2.81 V | 3.20 V |

The module needs about 3.4 V there (estimate: a second diode plus its regulator, 3.0 V minimum for the C3). The battery must then be at
about 3.9 V with SS34 or 3.5 V with LM66100; about 4.0 V and 3.6 V with sound and strip on. The earlier SS34 estimate, 3.8 V, assumed a 0.3 V drop.

## Charging at 1 A, USB at 5.0 V
Copper: 4 mV in total. R8: 220 mV, 0.22 W of its 1 W. U2: 1.1 W at 3.7 V battery, up to about 1.8 W near 3.0 V.

## Heat
Q1 at 1.85 A: 0.25 to 0.38 W, about 16 to 25 C of warm-up at 65 C/W. F3 at 1 A: up to 0.12 W. Its 1.5 A rating falls as it warms, so keep the
strip limit at 1000 mA.

## Not included
Battery internal resistance, its wires and connector, the USB cable. These can add 0.1 V or more at 1.85 A.

Sources: XR5P04 datasheet (link in `Audit 2026-12-25.md`), [SS34-E](https://atta.szlcsc.com/upload/public/pdf/source/20250224/99EF9DAAA7402A5321FC5F45D2604E1B.pdf),
[SMD1210B150TF/16 on LCSC](https://www.lcsc.com/product-detail/C269167.html). Copper resistance: Kelvin, 1 A through each stretch.

## Decision, 2026-12-26
The SS34 (D6) stays fitted. U4 stays unfitted. Firmware consequences:
- Expect Wi-Fi resets below about 3.9 V at the battery (calculated). Prefer Bluetooth on battery, or lower Wi-Fi transmit power, and measure it.
- GPIO20 always reads high without U4, so the firmware cannot detect USB.
