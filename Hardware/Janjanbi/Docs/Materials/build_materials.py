#!/usr/bin/env python3
"""
Build the Janjanbi Materials & Assembly BOM PDF.

Source of record:
  Hardware/Janjanbi/production/bom.csv          (25 lines, 45 placements)
  Hardware/Janjanbi/Docs/CAPABILITIES.md
  Hardware/Janjanbi/Docs/Production review.md

Run:
  python Hardware/Janjanbi/Docs/Materials/build_materials.py
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import TableBordersLayout, TableCellFillMode, XPos, YPos
from fpdf.fonts import FontFace

# --------------------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------------------

HERE = Path(__file__).resolve()
HW = HERE.parents[2]                      # Hardware/Janjanbi
ROOT = HERE.parents[4]                    # repository root
ASSETS = HERE.parent / "assets"
OUT = HW / "Docs" / "Janjanbi_Materials.pdf"

FONTS = Path("C:/Windows/Fonts")
BOM_CSV = HW / "production" / "bom.csv"

# --------------------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------------------

GREEN = (14, 59, 46)
GREEN_2 = (24, 83, 64)
AMBER = (201, 138, 46)
AMBER_DARK = (150, 98, 25)
TEXT = (28, 36, 34)
MUTED = (94, 107, 102)
BORDER = (214, 222, 217)
LIGHT = (242, 246, 243)
LIGHT_2 = (248, 250, 249)
WHITE = (255, 255, 255)
RED = (178, 58, 46)
RED_BG = (251, 238, 235)
BLUE = (46, 94, 140)
BLUE_BG = (237, 243, 249)
GREEN_BG = (236, 245, 240)

# --------------------------------------------------------------------------------------
# Data — every line of production/bom.csv, enriched with a human role
# --------------------------------------------------------------------------------------

# key = the refs field exactly as exported by the BOM; type = SMD | PTH
META = {
    "BATT1": dict(type="PTH", pkg="Molex KK / JST-XH 2.54", role="Battery input, keyed 2-pin; no reverse protection"),
    "BT1": dict(type="SMD", pkg="PTS647 Sx38", role="Momentary user button and wake source"),
    "C1, C14, C3, C5": dict(type="SMD", pkg="0805", role="C1 button filter · C3 3V3 decoupling · C5 ADC filter · C14 V_REG decoupling"),
    "C12": dict(type="PTH", pkg="Radial 8 × 10.5 mm", role="V_REG bulk capacitor; 35 V, 850 mA ripple; observe polarity"),
    "C13, C2": dict(type="SMD", pkg="0805", role="Bulk decoupling: C2 on +BATT, C13 on V_REG"),
    "D1": dict(type="SMD", pkg="SMA", role="V_REG → +5V Schottky; blocks USB from the battery rail"),
    "D10": dict(type="SMD", pkg="SOT-23", role="3.3 V clamp on the button / touch node"),
    "D2, D3": dict(type="SMD", pkg="SOD-123", role="Wake / latch OR diodes: button-touch and GPIO4 into Q2 gate"),
    "D4": dict(type="SMD", pkg="0805", role="Blue STDBY# indicator (charge complete), active low"),
    "D5": dict(type="SMD", pkg="0805", role="Red CHRG# indicator (charging), active low"),
    "J1": dict(type="PTH", pkg="Screw terminal 3-pin 2.54", role="LED strip: V_REG / data / GND; hand-place"),
    "J3": dict(type="SMD", pkg="PicoBlade 1.25 mm", role="Speaker output, mono BTL (OUTP / OUTN)"),
    "Q1": dict(type="SMD", pkg="SOT-23", role="Battery soft-latch load switch; 40 V, 5 A, 2 W"),
    "Q2": dict(type="SMD", pkg="SOT-23", role="Latch driver; pulls Q1 gate low"),
    "R1, R10, R4, R5, R9": dict(type="SMD", pkg="0805", role="R1 button series · R4/R5 I²C pull-ups · R9 charger LED · R10 TP4056 PROG (545 mA)"),
    "R11, R12, R13, R18, R2, R25, R3": dict(type="SMD", pkg="0805", role="R2 Q1 gate pull-up · R3 button pulldown · R11–R13/R18 ADC divider · R25 3 dB gain strap"),
    "R14, R15, R16, R6": dict(type="SMD", pkg="0805", role="R6 Q2 gate pulldown · R14–R16 IMU address / mode pulldowns"),
    "R17, R19, R7": dict(type="SMD", pkg="0805", role="R7 latch series · R17 strip data series · R19 touch series"),
    "R31": dict(type="SMD", pkg="0805", role="SD_MODE bias to V_REG → (L+R)/2; LCSC field invalid"),
    "R8": dict(type="SMD", pkg="1206", role="TP4056 input series resistor, 1 W"),
    "TOUCH1": dict(type="PTH", pkg="Pin header 1×3 2.54", role="Touch module header; +BATT always on; hand-place"),
    "U1": dict(type="PTH", pkg="2×8 2.54 mm", role="ESP32-C3 SuperMini, 4 MB, Wi-Fi + BLE; hand-sourced; orientation critical"),
    "U2": dict(type="SMD", pkg="ESOP-8", role="TP4056 1S Li-ion charger, 545 mA, 4.2 V CV"),
    "U3": dict(type="SMD", pkg="LGA-14 3.0 × 2.5", role="LSM6DS3TR-C 6-axis IMU, I²C 0x6A, polled (no INT)"),
    "U7": dict(type="SMD", pkg="TQFN-16 3 × 3", role="MAX98357A I²S mono class-D amp, BTL; ≈1.7 W at 3.7 V / 4 Ω"),
}


def natural_key(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def display_value(refs: str, value: str) -> str:
    table = {
        "C1, C14, C3, C5": "100 nF",
        "C13, C2": "10 µF",
        "C12": "220 µF",
        "R1, R10, R4, R5, R9": "2.2 kΩ",
        "R11, R12, R13, R18, R2, R25, R3": "100 kΩ",
        "R14, R15, R16, R6": "10 kΩ",
        "R17, R19, R7": "330 Ω",
        "R31": "1 MΩ",
        "R8": "0R22",
        "BT1": "Momentary button",
        "D4": "Blue LED",
        "D5": "Red LED",
        "J1": "3-pin screw terminal",
        "J3": "PicoBlade 2-pin",
        "TOUCH1": "1×3 pin header",
        "U1": "ESP32-C3 SuperMini",
        "U7": "MAX98357A",
        "BATT1": "2-pin battery connector",
        "Q1": "PMOS 40 V / 5 A",
    }
    return table.get(refs, value)


def clean_refs(refs: str) -> str:
    parts = [p.strip() for p in refs.split(",") if p.strip()]
    parts.sort(key=natural_key)
    return ", ".join(parts)


def read_bom():
    with BOM_CSV.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        refs = r["Designator"].strip()
        qty = int(str(r["Quantity"]).strip())
        value = r["Value"].strip()
        lcsc = (r.get("LCSC Part #") or "").strip()
        fp = r["Footprint"].strip()
        meta = META.get(refs)
        if meta is None:
            raise SystemExit(f"Missing META entry for BOM refs: {refs!r}")
        out.append(
            dict(
                refs=refs,
                refs_disp=clean_refs(refs),
                qty=qty,
                value=value,
                value_disp=display_value(refs, value),
                lcsc=lcsc,
                fp=fp,
                type=meta["type"],
                pkg=meta["pkg"],
                role=meta["role"],
            )
        )
    return out


BOM = read_bom()

# Consistency checks: the document must cover the export exactly.
if sum(x["qty"] for x in BOM) != 45:
    raise SystemExit(f"Expected 45 placements, got {sum(x['qty'] for x in BOM)}")
if len(BOM) != 25:
    raise SystemExit(f"Expected 25 BOM lines, got {len(BOM)}")
SMD = [x for x in BOM if x["type"] == "SMD"]
PTH = [x for x in BOM if x["type"] == "PTH"]
if sum(x["qty"] for x in SMD) != 40:
    raise SystemExit("Expected 40 SMD placements")
if sum(x["qty"] for x in PTH) != 5:
    raise SystemExit("Expected 5 PTH placements")

# Sort the BOM tables for reading, not by CSV order.
SMD.sort(key=lambda x: natural_key(x["refs"]))
PTH.sort(key=lambda x: natural_key(x["refs"]))

# --------------------------------------------------------------------------------------
# Content
# --------------------------------------------------------------------------------------

AT_A_GLANCE = [
    ("Board", "Janjanbi DevBoard — battery-powered sound-and-light toy module"),
    ("MCU", "ESP32-C3 SuperMini — 32-bit RISC-V @ 160 MHz, 4 MB flash, Wi-Fi 802.11 b/g/n + Bluetooth 5 LE"),
    ("Audio", "MAX98357A mono class-D amplifier (I²S) → J3 PicoBlade; no audio input"),
    ("Light", "One addressable-strip port on J1: V_REG, data (GPIO1 via R17 330 Ω), GND"),
    ("Sensor", "LSM6DS3TR-C 6-axis IMU on I²C (address 0x6A), polled — no interrupt"),
    ("Power", "1S Li-ion/LiPo on BATT1, TP4056 545 mA charger, PMOS soft latch, no fuel gauge"),
    ("UI", "BT1 momentary button, TOUCH1 3-pin header, D4/D5 charger-status LEDs"),
    ("Size", "60 × 35 mm, 2 layers, 1.6 mm, rounded corners, 2 × M3 NPTH"),
    ("Assembly", "48 footprints, 45 placements, all on F.Cu — single-sided; 40 SMD + 5 PTH"),
    ("Storage", "4 MB flash: 2 × 1,472 KB OTA app slots + 1,088 KB LittleFS"),
]

EXCLUDED = [
    ("H1, H2", "2", "MountingHole 3.2 mm M3", "NPTH; mechanical only", "Excluded from BOM and CPL"),
    ("JP2", "1", "SolderJumper_3_Open", "Bare-copper gain strap", "Excluded; bridge at assembly"),
]

EXCEPTIONS = [
    ("R31", "LCSC", "1", "Upload rejects the line; wrong-part risk", "Replace with a real 1 MΩ 0805 code (TBD — verify stock)"),
    ("J1", "LCSC", "blank", "Line skipped or consigned", "Hand-place; mark DNP in the BOM tool or add a code"),
    ("TOUCH1", "LCSC", "NA", "Upload error / ambiguous “not fitted”", "Blank the field; add “hand-place 1×3 header”"),
    ("U1", "LCSC", "blank", "Module hand-sourced", "Add to the hand-place list; source a 4 MB SuperMini"),
    ("U3, U7", "LCSC", "in “LCSC Part” only", "Generated BOM resolves; a manual edit may drop it", "Consolidate the field names before upload"),
    ("Q1", "Value", "PMOS", "No MPN; Rds(on) unverified", "Use an AO3401A-class part or put the MPN in Value"),
]

ADDITIONAL = [
    ("Battery pack", "1S Li-ion/LiPo, 3.7 V nominal (3.0–4.2 V), ≥800 mAh, integrated PCM, 2-pin 2.54 mm JST-XH / KK plug", "1", "BATT1", "Required", "Protected pack only; 545 mA charge = 0.68C at 800 mAh; 1,000 mAh preferred"),
    ("LED strip", "Addressable RGB, WS2812B / SK6812-compatible, 3-wire, 96 px recommended, VDD range covering 3.5–5.5 V", "1", "J1 (V_REG / DIN / GND)", "Required", "Not a 5 V port: it runs from V_REG 3.0–4.2 V; ≤25/255 brightness"),
    ("Speaker", "4 Ω or 8 Ω, 2–3 W, 28–40 mm, PicoBlade 1.25 mm 2-pin pigtail or bare leads", "1", "J3 (BTL)", "Required", "Neither lead may be grounded; 8 Ω for runtime, 4 Ω for loudness"),
    ("Touch module", "TTP223 capacitive, momentary output, 2.0–5.5 V, 3-pin 2.54 mm header, low quiescent current", "1", "TOUCH1", "Required*", "*Optional if BT1 is the only input; a latching output prevents power-off"),
    ("U1 header", "2×8 2.54 mm male header pins or female socket, depending on mounting method", "1 set", "U1", "Required*", "*Only if U1 is socketed; not in the BOM. Direct SMD needs none"),
    ("USB-C cable", "USB 2.0 data + power, USB-C male", "1", "U1 USB-C", "Required", "Flashing, console, charging; charge-only cables will not flash"),
    ("M3 hardware", "2× M3 × 6–8 mm screws plus optional standoffs or nuts", "2 sets", "H1, H2", "Required", "3.2 mm NPTH; board is 1.6 mm thick"),
    ("J3 mating plug", "Molex PicoBlade 51021-0200 + 50079 terminals, or a pre-crimped 2-pin pigtail", "1", "J3", "Required", "1.25 mm pitch; mark pin 1 on the speaker lead"),
    ("BATT1 mating plug", "JST-XH 2.54 2-pin housing + terminals (or Molex KK-254), matching the fitted board connector", "1", "BATT1", "Required", "Board side is C49023803; key the housing"),
    ("J1 wire", "22–26 AWG stranded, 3 conductors, ~0.3 m; ferrules optional", "1", "J1", "Required", "Screw terminal 2.54 mm; observe + / IO1 / −"),
    ("Enclosure", "60 × 35 mm board, 2 × M3, antenna keep-out at the module end", "1", "—", "Recommended", "No enclosure in the repo; allow speaker / strip openings and antenna clearance"),
]

DECISIONS = [
    ("D1", "Speaker impedance", "8 Ω for runtime; 4 Ω if loudness is the priority", "Sets amp current, enclosure and gain strap"),
    ("D2", "JP2 gain strap", "6 dB (bridge B–C) with −1.5 dBTP samples; open = 9 dB", "9 dB clips on battery above ≈−8.8 dBFS"),
    ("D3", "Cell capacity / protection", "Protected 1S ≥1,000 mAh; keep 545 mA or fit R10 3.3 kΩ", "545 mA is 0.68C at 800 mAh"),
    ("D4", "Touch module", "Momentary TTP223, not latching", "A latching output prevents power-off"),
    ("D5", "U1 mounting", "2×8 socket for serviceability; direct SMD for lowest height", "The BOM has no header; decide before assembly"),
    ("D6", "JLC tier", "Accept Standard for the first article; earn Economic with green/HASL, DNP THT, SMD C12", "THT + consigned parts push to Standard"),
    ("D7", "Enclosure / antenna", "Keep the module antenna end clear; 2 × M3", "Wi-Fi / BLE range depends on it"),
]

GPIO = [
    ("0", "9", "ADC1_0", "Rail / cell ADC", "—"),
    ("1", "10", "Strip_out", "LED strip data → R17 → J1", "—"),
    ("2", "11", "GPIO_2", "Open, by design", "Strapping: must be high at reset"),
    ("3", "12", "Button_GPIO", "Button + touch, latch wake", "RTC-capable"),
    ("4", "13", "Latch_enable", "Power-latch hold", "RTC-capable"),
    ("5", "1", "I2S_DOUT", "Amp DIN", "—"),
    ("6", "2", "I2S_BCLK", "Amp BCLK", "—"),
    ("7", "3", "SDA", "IMU SDA (R5 2.2 kΩ)", "—"),
    ("8", "4", "SCL", "IMU SCL (R4 2.2 kΩ)", "Strapping: held high by pull-up, OK"),
    ("9", "5", "OB_Button", "Module BOOT button", "Strapping: download mode"),
    ("10", "6", "I2S_LRC", "Amp LRCLK", "—"),
    ("20", "7", "unconnected", "UART0 RX — free", "ROM console"),
    ("21", "8", "unconnected", "UART0 TX — free", "ROM drives at boot"),
    ("3V3", "14", "+3.3V", "Module LDO out", "—"),
    ("GND", "15", "GND", "Ground", "—"),
    ("5V", "16", "+5V", "Module LDO in / USB VBUS", "—"),
]

# --------------------------------------------------------------------------------------
# PDF class
# --------------------------------------------------------------------------------------


class MaterialsPDF(FPDF):
    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.set_margins(15, 20, 15)
        self.set_auto_page_break(False)
        self._add_fonts()
        self.set_title("Janjanbi DevBoard — Materials & Assembly BOM")
        self.set_author("AleoExpress")
        self.set_subject("PCB assembly BOM (SMD + PTH), required additional parts, connectors and assembly notes")
        self.set_creator("Janjanbi documentation build")
        self.set_keywords("Janjanbi, ESP32-C3, MAX98357A, TP4056, LSM6DS3TR-C, BOM, assembly, materials")

    def _add_fonts(self):
        regular = FONTS / "segoeui.ttf"
        bold = FONTS / "segoeuib.ttf"
        italic = FONTS / "segoeuii.ttf"
        bolditalic = FONTS / "segoeuiz.ttf"
        light = FONTS / "segoeuil.ttf"
        semibold = FONTS / "seguisb.ttf"
        mono = FONTS / "consola.ttf"
        monob = FONTS / "consolab.ttf"

        self.add_font("UI", "", str(regular))
        self.add_font("UI", "B", str(bold))
        if italic.exists():
            self.add_font("UI", "I", str(italic))
        if bolditalic.exists():
            self.add_font("UI", "BI", str(bolditalic))
        if light.exists():
            self.add_font("UIL", "", str(light))
        if semibold.exists():
            self.add_font("UISB", "", str(semibold))
        if mono.exists():
            self.add_font("Mono", "", str(mono))
        if monob.exists():
            self.add_font("Mono", "B", str(monob))

    # ---------------------------------------------------------------- page chrome

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("UI", "", 6.2)
        self.set_text_color(*MUTED)
        self.set_xy(15, 8)
        self.cell(90, 4, "JANJANBI  ·  MATERIALS & ASSEMBLY BOM", align="L")
        self.set_xy(105, 8)
        self.cell(90, 4, "JAN-MAT-001  ·  REV A", align="R")
        self.set_draw_color(*BORDER)
        self.set_line_width(0.25)
        self.line(15, 13.6, 195, 13.6)
        self.set_y(21)

    def footer(self):
        if self.page_no() == 1:
            return
        self.set_draw_color(*BORDER)
        self.set_line_width(0.25)
        self.line(15, 283.5, 195, 283.5)
        self.set_font("UI", "", 6.2)
        self.set_text_color(*MUTED)
        self.set_xy(15, 285)
        self.cell(115, 4, "Janjanbi DevBoard  ·  60 × 35 mm  ·  pre-fabrication release  ·  21 Nov 2026", align="L")
        self.set_xy(130, 285)
        self.cell(65, 4, f"Page {self.page_no()} of {{nb}}", align="R")

    # ---------------------------------------------------------------- primitives

    def rule(self, y=None, x=15, w=180, color=BORDER, lw=0.25):
        if y is None:
            y = self.get_y()
        self.set_draw_color(*color)
        self.set_line_width(lw)
        self.line(x, y, x + w, y)

    def section(self, kicker, title, intro=None, bookmark=True):
        self.set_y(22)
        self.set_font("UI", "B", 6.4)
        self.set_text_color(*AMBER)
        self.cell(180, 4, kicker.upper())
        self.ln(3.2)
        self.set_font("UISB", "", 16.5)
        self.set_text_color(*GREEN)
        self.multi_cell(180, 7.2, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*AMBER)
        self.set_line_width(0.55)
        self.line(15, self.get_y() + 1.6, 37, self.get_y() + 1.6)
        self.ln(4.2)
        if intro:
            self.set_font("UI", "", 8.55)
            self.set_text_color(*TEXT)
            self.multi_cell(180, 4.35, intro, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(2.2)
        if bookmark:
            self.start_section(title, level=0)

    def h2(self, text):
        self.ln(2.6)
        y = self.get_y()
        self.set_fill_color(*AMBER)
        self.rect(15, y + 1.2, 1.8, 1.8, style="F")
        self.set_xy(18.6, y)
        self.set_font("UI", "B", 9.7)
        self.set_text_color(*GREEN)
        self.cell(176.4, 5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1.4)

    def para(self, text, size=8.55, lh=4.35, color=TEXT, gap=2.0):
        self.set_font("UI", "", size)
        self.set_text_color(*color)
        self.multi_cell(180, lh, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(gap)

    def bullets(self, items, size=8.4, lh=4.15, gap=1.1, width=176):
        for item in items:
            self.set_x(15)
            self.set_font("UI", "B", size)
            self.set_text_color(*AMBER)
            self.cell(4, lh, "•")
            self.set_x(19)
            self.set_font("UI", "", size)
            self.set_text_color(*TEXT)
            self.multi_cell(width, lh, item, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            self.ln(gap)

    def note(self, text, size=7.0, color=MUTED, lh=3.7, gap=1.5):
        self.set_font("UI", "", size)
        self.set_text_color(*color)
        self.multi_cell(180, lh, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(gap)

    # ---------------------------------------------------------------- tables

    def std_table(self, headers, rows, widths, aligns=None, font=7.05, header_font=6.6,
                  line_height=3.45, zebra=True, min_row_height=None):
        if aligns is None:
            aligns = ("LEFT",) * len(headers)
        self.set_font("UI", "", font)
        self.set_text_color(*TEXT)
        self.set_draw_color(*BORDER)
        self.set_fill_color(*WHITE)
        self.set_line_width(0.16)
        with self.table(
            col_widths=widths,
            text_align=aligns,
            line_height=line_height,
            headings_style=FontFace(emphasis="B", size_pt=header_font, color=WHITE, fill_color=GREEN),
            borders_layout=TableBordersLayout.HORIZONTAL_LINES,
            cell_fill_color=LIGHT_2,
            cell_fill_mode=TableCellFillMode.EVEN_ROWS if zebra else TableCellFillMode.NONE,
            padding=1.25,
            min_row_height=min_row_height,
        ) as table:
            row = table.row()
            for h in headers:
                row.cell(h)
            for r in rows:
                row = table.row()
                for cell in r:
                    if isinstance(cell, tuple):
                        text = cell[0]
                        color = cell[1] if len(cell) > 1 else TEXT
                        bold = cell[2] if len(cell) > 2 else False
                        row.cell(text, style=FontFace(color=color, emphasis="B" if bold else None))
                    else:
                        row.cell(str(cell))

    def kv_table(self, rows, label_w=35, value_w=145, font=8.0, lh=4.15):
        self.set_font("UI", "", font)
        self.set_text_color(*TEXT)
        self.set_draw_color(*BORDER)
        self.set_fill_color(*WHITE)
        self.set_line_width(0.16)
        with self.table(
            col_widths=(label_w, value_w),
            line_height=lh,
            first_row_as_headings=False,
            num_heading_rows=0,
            headings_style=None,
            borders_layout=TableBordersLayout.HORIZONTAL_LINES,
            cell_fill_color=LIGHT_2,
            cell_fill_mode=TableCellFillMode.EVEN_ROWS,
            padding=1.25,
        ) as table:
            for label, value in rows:
                row = table.row()
                row.cell(label, style=FontFace(emphasis="B", color=GREEN))
                row.cell(value)

    def card(self, x, y, w, h, kicker, title, body):
        self.set_fill_color(*LIGHT)
        self.set_draw_color(*BORDER)
        self.set_line_width(0.2)
        self.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=2)
        self.set_fill_color(*AMBER)
        self.rect(x, y, w, 1.4, style="F")
        self.set_xy(x + 4, y + 3.5)
        self.set_font("UI", "B", 6.1)
        self.set_text_color(*AMBER)
        self.cell(w - 8, 3.4, kicker)
        self.set_xy(x + 4, y + 7.4)
        self.set_font("UISB", "", 9.2)
        self.set_text_color(*GREEN)
        self.cell(w - 8, 4.4, title)
        self.set_xy(x + 4, y + 12.4)
        self.set_font("UI", "", 6.85)
        self.set_text_color(*TEXT)
        self.multi_cell(w - 8, 3.3, body, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def callout(self, title, body, kind="info", x=15, w=180):
        if kind == "warning":
            bg, accent = RED_BG, RED
        elif kind == "success":
            bg, accent = GREEN_BG, GREEN
        else:
            bg, accent = BLUE_BG, BLUE
        self.set_font("UI", "", 7.55)
        y = self.get_y()
        save_x, save_y = self.x, self.y
        body_h = self.multi_cell(w - 10, 3.85, body, dry_run=True, output="HEIGHT")
        self.set_xy(save_x, save_y)
        h = 9.0 + body_h + 3.2
        self.set_fill_color(*bg)
        self.set_draw_color(*BORDER)
        self.set_line_width(0.18)
        self.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=2)
        self.set_fill_color(*accent)
        self.rect(x, y, 1.7, h, style="F")
        self.set_xy(x + 5, y + 2.8)
        self.set_font("UI", "B", 7.9)
        self.set_text_color(*accent)
        self.cell(w - 10, 4, title)
        self.set_xy(x + 5, y + 7.6)
        self.set_font("UI", "", 7.55)
        self.set_text_color(*TEXT)
        self.multi_cell(w - 10, 3.85, body, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_y(y + h + 2.2)

    # ---------------------------------------------------------------- cover

    def cover(self):
        self.add_page()
        # dark header
        self.set_fill_color(*GREEN)
        self.rect(0, 0, 210, 119, style="F")
        # amber hairline at the header edge
        self.set_fill_color(*AMBER)
        self.rect(0, 118.2, 210, 0.8, style="F")

        self.image(str(ASSETS / "ghost_green.jpg"), x=158, y=15, w=34, h=34)

        self.set_xy(18, 24)
        self.set_font("UI", "B", 6.6)
        self.set_text_color(*AMBER)
        self.cell(120, 4, "ALEOEXPRESS  ·  HARDWARE DOCUMENTATION")

        self.set_xy(18, 33)
        self.set_font("UISB", "", 37)
        self.set_text_color(*WHITE)
        self.cell(130, 16, "Janjanbi")

        self.set_xy(18, 55)
        self.set_font("UIL", "", 15)
        self.set_text_color(228, 236, 231)
        self.cell(130, 7, "Materials & Assembly BOM")

        self.set_xy(18, 69)
        self.set_font("UI", "", 8.3)
        self.set_text_color(203, 216, 209)
        self.multi_cell(126, 4.2,
                        "PCB assembly Bill of Materials (SMD + PTH), required off-board parts, mating connectors, "
                        "and pre-fabrication assembly notes for the Janjanbi DevBoard — a battery-powered "
                        "sound-and-light toy module.",
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        self.set_xy(18, 96)
        self.set_font("UI", "B", 7.4)
        self.set_text_color(*AMBER)
        self.cell(70, 4, "JAN-MAT-001  ·  REV A")
        self.set_x(96)
        self.set_font("UI", "", 7.4)
        self.set_text_color(203, 216, 209)
        self.cell(80, 4, "21 NOVEMBER 2026  ·  PRE-FABRICATION")

        # board render card
        self.set_fill_color(*WHITE)
        self.set_draw_color((206, 214, 209))
        self.set_line_width(0.3)
        self.rect(15, 108, 180, 116, style="DF", round_corners=True, corner_radius=2.5)
        self.image(str(ASSETS / "board_top.jpg"), x=18, y=111.4, w=174, h=110.8)

        # two image captions in the lower card margin
        self.set_xy(18, 224)
        self.set_font("UI", "", 6.2)
        self.set_text_color(*MUTED)
        self.cell(120, 3.5, "Top-side render · all 45 placements on F.Cu · 60 × 35 mm")
        self.set_xy(135, 224)
        self.cell(60, 3.5, "Janjanbi DevBoard · AleoExpress 2026", align="R")

        # key facts
        facts = [
            ("60 × 35", "mm board"),
            ("2 / 1.6", "layers / mm"),
            ("45", "placements · 40 SMD + 5 PTH"),
            ("48", "footprints"),
        ]
        x = 15
        for i, (big, small) in enumerate(facts):
            self.set_fill_color(*LIGHT)
            self.set_draw_color(*BORDER)
            self.set_line_width(0.18)
            self.rect(x, 232, 42, 17, style="DF", round_corners=True, corner_radius=1.8)
            self.set_xy(x + 4, 234.4)
            self.set_font("UISB", "", 13)
            self.set_text_color(*GREEN)
            self.cell(34, 6, big)
            self.set_xy(x + 4, 241.2)
            self.set_font("UI", "", 5.9)
            self.set_text_color(*MUTED)
            self.multi_cell(34, 2.8, small, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            x += 46

        self.set_xy(15, 254)
        self.set_font("UI", "", 6.4)
        self.set_text_color(*MUTED)
        self.multi_cell(180, 3.5,
                        "Inside:  1.1 PCB assembly BOM (SMD + PTH)   ·   1.2 Required additional parts   ·   "
                        "1.3 Connectors, wiring & power   ·   1.4 Assembly notes   ·   1.5 Bring-up",
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        self.set_xy(15, 269)
        self.set_font("UI", "", 6.4)
        self.set_text_color(*MUTED)
        self.cell(120, 3.5, "Design revision of record: 20:57, 2026-11-21  ·  single-sided assembly")
        self.set_xy(135, 269)
        self.cell(60, 3.5, "Prepared by AleoExpress", align="R")

    # ---------------------------------------------------------------- page 2

    def page_summary(self):
        self.add_page()
        self.section(
            "Overview",
            "1. Board summary",
            "Janjanbi is a battery-powered sound-and-light toy module built around an ESP32-C3 SuperMini. "
            "This document is the procurement and assembly companion to the design files: it lists every part "
            "the board needs, separates PCB assembly from off-board parts, and records the exceptions that must "
            "be closed before the first order. It describes the board as designed on 21 November 2026, before "
            "the first fabrication run.",
        )
        self.h2("At a glance")
        self.kv_table(AT_A_GLANCE, label_w=33, value_w=147, font=7.95, lh=4.0)

        self.h2("What you need to order")
        cards = [
            ("01  ·  PCB", "Fabrication",
             "2-layer FR4, 1.6 mm, 60 × 35 mm, blue mask / white silk. Order 5 pcs for the first article; "
             "panel if the fab requires it."),
            ("02  ·  ASSEMBLY", "45 placements",
             "40 SMD + 5 PTH, single side, 25 BOM lines. JLC Standard is likely — THT and consigned parts "
             "push it there."),
            ("03  ·  ADDITIONAL", "Off-board parts",
             "Battery, LED strip, speaker, touch module, U1 header, mating plugs, USB-C cable and M3 "
             "hardware. See §3."),
        ]
        cards_y = self.get_y()
        x = 15
        for kicker, title, body in cards:
            self.card(x, cards_y, 58, 31, kicker, title, body)
            x += 61
        self.set_y(cards_y + 33)

        self.h2("Procurement summary")
        rows = [
            ("Resistors (0805 / 1206)", "6", "21", "2.2 kΩ, 100 kΩ, 10 kΩ, 330 Ω, 1 MΩ, 0R22"),
            ("Ceramic capacitors (0805)", "2", "6", "100 nF ×4, 10 µF ×2"),
            ("Polymer capacitor", "1", "1", "220 µF, radial THT"),
            ("Diodes & LEDs", "5", "6", "SS14, 1N4148W ×2, blue / red LED, zener"),
            ("MOSFETs", "2", "2", "PMOS latch switch, 2N7002K driver"),
            ("ICs", "3", "3", "TP4056, LSM6DS3TR-C, MAX98357A"),
            ("Module", "1", "1", "ESP32-C3 SuperMini, 4 MB"),
            ("Connectors", "4", "4", "BATT1, J1, J3, TOUCH1"),
            ("Switch", "1", "1", "BT1, PTS647"),
            (("Total", GREEN, True), ("25", GREEN, True), ("45", GREEN, True), ("40 SMD + 5 PTH", GREEN, True)),
        ]
        self.std_table(("Category", "BOM lines", "Placements", "Notes"), rows,
                       (52, 20, 26, 82), aligns=("LEFT", "CENTER", "CENTER", "LEFT"),
                       font=7.3, line_height=3.5, min_row_height=5.2)

        self.ln(3.0)
        self.callout(
            "Pre-fabrication release",
            "The design is routed, DRC-clean and pin-compatible with the firmware. Before an assembly upload, "
            "close the four BOM fields in §2.4 (R31, J1, TOUCH1, U1) and add the U1 header/socket to the "
            "hand-place list. No copper change is required.",
            kind="success",
        )

    # ---------------------------------------------------------------- page 3

    def page_smd(self):
        self.add_page()
        self.section(
            "1.1  BOM  ·  SMD",
            "2.1  PCB assembly BOM — surface mount",
            "40 surface-mount placements across 20 BOM lines. Every part is on the top side (F.Cu). LCSC codes "
            "are taken from the 20:57 export; a red ! marks a field that must be resolved before an assembly "
            "upload (see §2.4).",
        )
        rows = []
        for x in SMD:
            lcsc = x["lcsc"]
            if lcsc == "1":
                lcsc_cell = ("1  !", RED, True)
            elif lcsc in ("", "NA"):
                lcsc_cell = ((lcsc or "—") + "  !", RED, True)
            else:
                lcsc_cell = lcsc
            rows.append((x["refs_disp"], str(x["qty"]), x["value_disp"], x["pkg"], lcsc_cell, x["role"]))

        self.std_table(("Ref", "Qty", "Value", "Package", "LCSC", "Circuit role"), rows,
                       (31, 8, 21, 27, 21, 72),
                       aligns=("LEFT", "CENTER", "LEFT", "LEFT", "LEFT", "LEFT"),
                       font=6.95, line_height=3.35, min_row_height=5.0)

        self.ln(3.0)
        self.rule()
        self.ln(2.2)
        self.note(
            "Package key: 0805 = 2.0 × 1.25 mm · 1206 = 3.2 × 1.6 mm · SMA / SOD-123 = diode packages · "
            "SOT-23 = 3-pin transistor · ESOP-8 = 8-pin power SO · LGA-14 = 3.0 × 2.5 mm · "
            "TQFN-16 = 3 × 3 mm. Full footprint names are in production/bom.csv."
        )
        self.note(
            "Grouped lines share one LCSC part. The circuit-role column names the function of each reference "
            "in the group; it is a procurement aid, not a netlist. Reference designators are sorted for reading."
        )

        self.h2("SMD package mix")
        mix = [
            ("0805", "28", "1206", "1", "Passives and LEDs; R8"),
            ("SOT-23", "3", "SOD-123", "2", "Q1, Q2, D10; D2, D3"),
            ("SMA", "1", "ESOP-8", "1", "D1; U2"),
            ("LGA-14", "1", "TQFN-16", "1", "U3; U7"),
            ("PicoBlade", "1", "PTS647", "1", "J3; BT1"),
        ]
        self.std_table(("Package", "Qty", "Package", "Qty", "Parts"), mix,
                       (36, 18, 36, 18, 72),
                       aligns=("LEFT", "CENTER", "LEFT", "CENTER", "LEFT"),
                       font=7.0, line_height=3.3, min_row_height=4.4)
        self.ln(1.2)
        self.callout(
            "Placement profile",
            "28 of the 40 SMD placements are 0805 passives or LEDs. The finest pitch is 0.5 mm on U3 (LGA-14) "
            "and U7 (TQFN-16); the only 1206 part is R8. There are no bottom-side parts, so a single paste stencil "
            "and one reflow pass cover the whole SMD build.",
            kind="info",
        )

    # ---------------------------------------------------------------- page 4

    def page_pth(self):
        self.add_page()
        self.section(
            "1.1  BOM  ·  THROUGH-HOLE",
            "2.2  Through-hole placements",
            "5 through-hole placements. U1 and C12 use their through-hole pads although both footprints also "
            "carry SMD pads; the alternative pads are not populated. This is the part of the BOM that pushes a "
            "JLC order toward the Standard tier (see D6 in §4).",
        )
        rows = []
        for x in PTH:
            lcsc = x["lcsc"]
            if lcsc in ("", "NA"):
                lcsc_cell = ("—  !", RED, True)
            else:
                lcsc_cell = lcsc
            rows.append((x["refs_disp"], str(x["qty"]), x["value_disp"], x["pkg"], lcsc_cell, x["role"]))
        self.std_table(("Ref", "Qty", "Value", "Package", "LCSC", "Circuit role"), rows,
                       (28, 8, 26, 38, 22, 58),
                       aligns=("LEFT", "CENTER", "LEFT", "LEFT", "LEFT", "LEFT"),
                       font=6.95, line_height=3.35, min_row_height=5.2)

        self.h2("2.3  Excluded from the BOM and CPL")
        self.std_table(("Ref", "Qty", "Part", "Type", "Reason"), EXCLUDED,
                       (30, 8, 44, 42, 56),
                       aligns=("LEFT", "CENTER", "LEFT", "LEFT", "LEFT"),
                       font=7.1, line_height=3.45, min_row_height=5.4)

        self.h2("2.4  BOM exceptions & actions")
        self.std_table(("Ref", "Field", "Current", "Impact", "Action"), EXCEPTIONS,
                       (17, 18, 30, 50, 65),
                       aligns=("LEFT", "LEFT", "LEFT", "LEFT", "LEFT"),
                       font=6.85, line_height=3.3, min_row_height=5.0)

        self.h2("2.5  Generated-file cross-check")
        checks = [
            ("BOM", "25 lines / 45 placements"),
            ("CPL", "45 placements, all top side"),
            ("BOM = CPL", "45 / 45 — every placement is in both files"),
            ("CPL Y axis", "Negative (KiCad down-positive) — negate Y or use the fab plugin"),
            ("Excluded", "H1, H2 (NPTH) and JP2 (bare copper)"),
            ("Missing from BOM", "U1 header/socket — only if U1 is socketed (see §3)"),
            ("Fiducials / test points", "None — JLC panel tooling is expected to cover placement"),
        ]
        self.kv_table(checks, label_w=38, value_w=142, font=7.2, lh=3.55)
        self.ln(2.4)
        self.callout(
            "Data, not copper",
            "The generated BOM and CPL agree at 45 placements. The exposures are fields: R31 reads “1”, J1 and "
            "U1 have no LCSC code, TOUCH1 reads “NA”, and the U1 header/socket is not a BOM line. Fix the fields "
            "before upload; no copper change is required.",
            kind="warning",
        )

    # ---------------------------------------------------------------- page 5

    def page_additional(self):
        self.add_page()
        self.section(
            "1.2  OFF-BOARD PARTS",
            "3. Required additional parts",
            "These parts are not on the PCB assembly BOM. They are required to make a working unit; quantities "
            "are per board. Required means the board cannot be commissioned without it; Required* is conditional; "
            "Recommended improves robustness.",
        )
        self.std_table(("Item", "Specification", "Qty", "Interface", "Req.", "Notes"), ADDITIONAL,
                       (27, 69, 9, 24, 19, 32),
                       aligns=("LEFT", "LEFT", "CENTER", "LEFT", "LEFT", "LEFT"),
                       font=6.75, line_height=3.25, min_row_height=5.0)

        self.h2("Battery runtime — per 1,000 mAh of cell")
        runtime = [
            ("Idle, lights on, silent", "200–320 mA", "—", "≈3–5 h"),
            ("Playing at full scale", "700–830 mA", "≈1.4 A", "≈1.2–1.4 h"),
        ]
        self.std_table(("Load (V_REG = 3.7 V)", "Typical", "Peak", "Runtime on 1,000 mAh"), runtime,
                       (60, 35, 30, 55),
                       aligns=("LEFT", "CENTER", "CENTER", "LEFT"),
                       font=7.4, line_height=3.7, min_row_height=6.0)
        self.note("Cell capacity is not fixed by the design: quote runtime per mAh, not hours.")

        self.callout(
            "The battery is a product decision",
            "The board charges at 545 mA, which is 0.68C on an 800 mAh cell. Use a protected 1S pack of at least "
            "1,000 mAh, or change R10 to 3.3 kΩ (≈370 mA) for a smaller cell. The pack must have its own PCM: "
            "there is no protection, fuse or reverse-polarity device on the board.",
            kind="warning",
        )
        self.callout(
            "The strip port is not a 5 V port",
            "J1 is powered from V_REG (3.0–4.2 V), not from a 5 V rail. Use a 3-wire addressable strip whose "
            "VDD range covers the battery; a 5 V-only WS2812B is out of spec near end of charge. The firmware "
            "cap is 96 px at ≤25/255; full white would draw ≈5.8 A.",
            kind="info",
        )

    # ---------------------------------------------------------------- page 6

    def page_interfaces(self):
        self.add_page()
        self.section(
            "1.3  INTERFACES",
            "4. Connectors, wiring & power",
            "The board has four user-facing connectors plus the module’s USB-C. The silk marks BATT1 and J1 with "
            "polarity (+/− and IO1) but no pin-1 dot; J3 has no pin-1 mark, so mark the speaker lead before assembly.",
        )
        self.h2("Connector pinout")
        conns = [
            ("BATT1", "JST-XH / Molex KK 2.54, 2-pin", "1 +BATT  ·  2 GND",
             "Protected 1S pack; silk +/−; no reverse protection"),
            ("J1", "Screw terminal 2.54, 3-pin", "1 V_REG (+)  ·  2 strip data (GPIO1)  ·  3 GND (−)",
             "3-wire strip; do not feed 5 V into J1"),
            ("J3", "PicoBlade 1.25, 2-pin", "1 OUTP  ·  2 OUTN",
             "BTL speaker; do not ground either lead; mark pin 1"),
            ("TOUCH1", "2.54 mm header, 3-pin", "1 +BATT  ·  2 touch signal  ·  3 GND",
             "TTP223 momentary; always powered"),
            ("BT1", "PTS647 side button", "1 +BATT  ·  2 Button_GPIO",
             "Wake + user input; onboard"),
            ("USB-C", "on U1 module", "VBUS  ·  GND  ·  D+  ·  D−",
             "Flashing, console, charging; also powers U1 when the rail is off"),
        ]
        self.std_table(("Port", "Type", "Pinout", "Mating / notes"), conns,
                       (20, 43, 68, 49),
                       aligns=("LEFT", "LEFT", "LEFT", "LEFT"),
                       font=6.95, line_height=3.4, min_row_height=5.8)

        self.h2("Power rails")
        rails = [
            ("+BATT", "BATT1 / TP4056 BAT", "3.0–4.2 V", "Q1, charger, button, touch"),
            ("V_REG", "+BATT through Q1 PMOS latch", "+BATT − I·Rds", "Amp (U7), strip (J1), ADC divider, C12–C14"),
            ("+5V", "V_REG through D1; or USB VBUS", "3.7–5.0 V", "U1 5V pin, R8 → TP4056"),
            ("+3.3V", "U1 module LDO", "3.3 V", "U3, I²C pull-ups, C3"),
        ]
        self.std_table(("Rail", "Source", "Range", "Loads"), rails,
                       (25, 55, 32, 68),
                       aligns=("LEFT", "LEFT", "LEFT", "LEFT"),
                       font=7.2, line_height=3.5, min_row_height=5.6)

        self.h2("Decisions required before ordering")
        self.std_table(("#", "Decision", "Recommendation", "Why it matters"), DECISIONS,
                       (8, 36, 74, 62),
                       aligns=("CENTER", "LEFT", "LEFT", "LEFT"),
                       font=6.9, line_height=3.35, min_row_height=5.4)
        self.ln(2.0)
        self.note(
            "These are product choices, not defects. Each one changes the BOM, the assembly note or the "
            "enclosure — record the answer next to the revision before the stencils are cut."
        )
        self.h2("Pre-order checklist")
        pre = [
            ("□", "R31 LCSC code", "Replace the invalid “1”; verify 1 MΩ 0805 stock"),
            ("□", "J1 / TOUCH1", "Hand-place or DNP; blank the “NA”; add the assembly note"),
            ("□", "U1 source / header", "4 MB SuperMini + 2×8 socket or pins if socketed"),
            ("□", "Speaker impedance", "4 Ω or 8 Ω; sets the gain strap and enclosure"),
            ("□", "JP2 gain", "6 dB for −1.5 dBTP samples; record on the drawing"),
            ("□", "Cell capacity", "Protected 1S ≥1,000 mAh; keep 545 mA or change R10"),
            ("□", "Strip length", "96 px, ≤25/255; verify VDD at 3.6 V"),
        ]
        self.std_table(("", "Item", "Action"), pre,
                       (8, 52, 120),
                       aligns=("CENTER", "LEFT", "LEFT"),
                       font=7.1, line_height=3.4, min_row_height=5.2)

    # ---------------------------------------------------------------- page 7

    def page_assembly(self):
        self.add_page()
        self.section(
            "1.4  BUILD",
            "5. Assembly notes",
            "The board is a single-sided, mixed SMT/THT assembly. These notes are the ones that change the build, "
            "not general soldering advice.",
        )
        notes = [
            ("Single-sided / CPL", "All 48 footprints are on F.Cu; 45 placements. Do not mirror the CPL. The bottom "
             "side is a ground plane and silk only. KiCad exports Y negative (down-positive): negate Y or use the "
             "fab’s KiCad plugin and check the preview."),
            ("U1 orientation", "The 2×8 header is symmetric and the fit is irreversible. Pad 1 (GPIO5) is at the USB "
             "end of the left column; pad 16 (5V) is at the USB end of the right column. Continuity-test the module "
             "against the board before fitting."),
            ("U1 mounting", "Solder a 2×8 socket or the castellated pads directly — do not populate both the SMD and "
             "THT pads. The BOM has no header; add it to the hand-place list if U1 is socketed."),
            ("JP2 gain", "Bare copper, excluded from BOM/CPL. Open = 9 dB; bridge B–C = 6 dB; bridge A–B through R25 "
             "= 3 dB. Record the choice on the assembly drawing."),
            ("C12", "220 µF polymer, 8 × 10.5 mm radial, 35 V. Observe polarity; do not populate the SMD pads under "
             "the can. It is the tallest part on the board."),
            ("Battery polarity", "No reverse protection, no fuse. Verify +BATT/GND before plugging the pack; use a "
             "protected pack with its own PCM. A reversed pack is a direct battery fault."),
            ("Speaker", "J3 is BTL. Do not ground either lead; mark pin 1. Use a 4 Ω or 8 Ω speaker, not a piezo."),
            ("J1", "Pin 1 is V_REG (the battery rail). Do not feed 5 V into J1 — it back-feeds the cell through Q1. "
             "Use a 3-wire strip only."),
            ("Handling", "No ESD protection on J1/J3/TOUCH1; only D10 clamps the touch line. Ground the bench; do "
             "not hot-plug the strip. No-clean flux is fine; avoid ultrasonic cleaning of U3/U7."),
        ]
        left_x, left_w = 15, 100
        start_y = self.get_y()
        y = start_y
        for i, (head, body) in enumerate(notes, 1):
            self.set_xy(left_x, y)
            self.set_font("UI", "B", 8.1)
            self.set_text_color(*AMBER)
            self.cell(5.5, 4.0, f"{i:02d}")
            self.set_xy(left_x + 5.5, y)
            self.set_font("UI", "B", 8.05)
            self.set_text_color(*GREEN)
            self.cell(left_w - 5.5, 4.0, head)
            self.set_xy(left_x + 5.5, y + 4.0)
            self.set_font("UI", "", 7.35)
            self.set_text_color(*TEXT)
            self.multi_cell(left_w - 5.5, 3.55, body, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            y = self.get_y() + 1.7

        # U1 orientation diagram, right column
        self.draw_u1_diagram(122, start_y, 73, 95)

        self.set_y(max(y, start_y + 95) + 3.5)
        self.h2("Hand-place / DNP list")
        place = [
            ("J1", "J1", "1", "Hand-place 3-pin 2.54 screw terminal, or DNP for Economic"),
            ("TOUCH1", "TOUCH1", "1", "Hand-place 1×3 2.54 header; blank the “NA” LCSC field"),
            ("U1", "U1", "1", "Hand-source a 4 MB SuperMini; verify orientation"),
            ("U1 header", "—", "1", "2×8 socket or pins, only if socketed; not in the BOM"),
            ("C12", "C12", "1", "THT radial; or SMD polymer for Economic"),
            ("JP2", "JP2", "1", "Bare copper; solder bridge per gain decision"),
            ("H1 / H2", "H1, H2", "2", "NPTH, no part"),
        ]
        self.std_table(("Item", "Ref", "Qty", "Disposition"), place,
                       (29, 24, 12, 115),
                       aligns=("LEFT", "LEFT", "CENTER", "LEFT"),
                       font=7.15, line_height=3.4, min_row_height=5.2)

        self.h2("Suggested build sequence")
        seq = [
            ("1", "SMT", "Stencil, paste, place, reflow — 40 placements, all on F.Cu."),
            ("2", "THT", "BATT1, C12, J1, TOUCH1, U1 — or fit the 2×8 socket and plug U1 in later."),
            ("3", "Hand-place", "JP2 bridge, U1 module, strip and speaker leads; inspect U3/U7 under magnification."),
            ("4", "Test", "Rails, latch, charging, audio, strip — the checklist on page 8."),
        ]
        self.std_table(("Step", "Stage", "What happens"), seq,
                       (10, 28, 142),
                       aligns=("CENTER", "LEFT", "LEFT"),
                       font=7.2, line_height=3.5, min_row_height=5.8)

    def draw_u1_diagram(self, x, y, w, h):
        self.set_fill_color(*LIGHT)
        self.set_draw_color(*BORDER)
        self.set_line_width(0.2)
        self.rect(x, y, w, h, style="DF", round_corners=True, corner_radius=2)
        self.set_xy(x + 4, y + 3)
        self.set_font("UI", "B", 7.0)
        self.set_text_color(*AMBER)
        self.cell(w - 8, 3.5, "U1 ORIENTATION")
        self.set_xy(x + 4, y + 7)
        self.set_font("UISB", "", 8.8)
        self.set_text_color(*GREEN)
        self.cell(w - 8, 4.2, "USB end is pin 1 / 16")

        # module body (not to scale)
        bx, by, bw, bh = x + 19, y + 19, 31, 57
        self.set_fill_color(*WHITE)
        self.set_draw_color(*GREEN)
        self.set_line_width(0.35)
        self.rect(bx, by, bw, bh, style="DF", round_corners=True, corner_radius=1.5)
        # USB connector
        self.set_fill_color((190, 198, 194))
        self.set_draw_color(*GREEN)
        self.rect(bx + 9, by - 6, 13, 6, style="DF", round_corners=True, corner_radius=0.8)
        self.set_xy(bx + 9, by - 5.2)
        self.set_font("UI", "", 4.8)
        self.set_text_color(*TEXT)
        self.cell(13, 3, "USB-C", align="C")

        # two columns of 8 pads
        pad_r = 1.55
        left_x = bx + 9
        right_x = bx + bw - 9
        top_y = by + 6.5
        pitch = 6.0
        for i in range(8):
            py = top_y + i * pitch
            for px in (left_x, right_x):
                self.set_fill_color(*AMBER)
                self.set_draw_color(*WHITE)
                self.set_line_width(0.2)
                self.circle(px - pad_r, py - pad_r, pad_r * 2, style="DF")
        # pin labels
        self.set_font("UI", "B", 5.4)
        self.set_text_color(*GREEN)
        self.set_xy(left_x - 13, top_y - 2.2)
        self.cell(9, 3, "1", align="R")
        self.set_xy(right_x + 4, top_y - 2.2)
        self.cell(9, 3, "16", align="L")
        self.set_xy(left_x - 13, top_y + 7 * pitch - 0.8)
        self.cell(9, 3, "8", align="R")
        self.set_xy(right_x + 4, top_y + 7 * pitch - 0.8)
        self.cell(9, 3, "9", align="L")

        self.set_xy(x + 4, y + 78)
        self.set_font("UI", "", 5.0)
        self.set_text_color(*MUTED)
        self.multi_cell(w - 8, 2.7,
                        "Schematic only — not to scale. A 180° fit puts 5 V on GPIO21 and destroys the module. "
                        "Check continuity before inserting U1.",
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # ---------------------------------------------------------------- page 8

    def page_bringup(self):
        self.add_page()
        self.section(
            "1.5  BRING-UP",
            "6. First power-up & verification",
            "Do these in order with a current-limited supply or a protected cell. The full design review is in "
            "Production review.md §9; this is the short field checklist.",
        )
        self.h2("Bench setup")
        self.bullets([
            "Current-limited 3.0–4.2 V supply (or a protected 1S cell), 1 A limit, and a DMM.",
            "Oscilloscope (optional), 4 Ω / 8 Ω load, USB-C data cable, and a known-good firmware build.",
            "Watchdog enabled; pinout.h already matches the board. Keep the strip disconnected for the first power-up.",
            "Record every measurement — the bring-up sheet is the only trace of the first article.",
        ], size=7.8, lh=3.8)

        self.h2("Checklist")
        checks = [
            ("1", "Visual / rails", "No solder bridges; U1 orientation; battery polarity; no short from +BATT, V_REG, +5V or +3.3V to GND."),
            ("2", "Battery / latch", "BT1 press: V_REG rises to the cell; GPIO4 low + release: V_REG collapses; no path around Q1."),
            ("3", "Off current", "<100 µA with the cell connected and the latch off; 3.3 V rail at 0 V (button released)."),
            ("4", "Rails", "+3.3 V = 3.2–3.4 V at a 3.7 V cell; +5V ≈ V_REG − 0.3 V; V_REG ≤ 4.2 V."),
            ("5", "Amp", "2.4 mA quiescent; no click on power-up; SD_MODE = 0.27–0.38 V at U7 pin 4."),
            ("6", "Charging", "545 mA ±10% into a depleted cell; D5 red while charging, D4 blue at standby; V_REG stays at the cell."),
            ("7", "Strip", "First pixel clean at 4.2 V and 3.6 V (3.0 V if the strip is rated for it); no colour noise; current within the brightness cap."),
            ("8", "ADC", "0.25 × V_REG at GPIO0; sample ≤50 Hz; no crosstalk from the strip."),
            ("9", "IMU", "I²C address 0x6A; WHO_AM_I = 0x6A; accel/gyro data at 104 Hz, BDU set."),
            ("10", "Audio", "1 kHz tone at −6 dBFS into 4 Ω / 8 Ω; no clipping at default volume; measure V_REG at U7 under load."),
            ("11", "Thermal", "U2 and U7 skin temperature after 10 min charging / playing; if hot, stop and review."),
            ("12", "Radio", "Wi-Fi scan and BLE advertise from the module; range check with the enclosure fitted."),
        ]
        self.std_table(("#", "Check", "Pass condition"), checks,
                       (8, 33, 139),
                       aligns=("CENTER", "LEFT", "LEFT"),
                       font=7.1, line_height=3.45, min_row_height=5.6)

        self.h2("Bring-up record")
        record = [
            ("+BATT", "3.0–4.2 V", "", ""),
            ("V_REG", "≤ +BATT", "", ""),
            ("+5V", "V_REG − 0.3 V", "", ""),
            ("+3.3V", "3.2–3.4 V", "", ""),
            ("Off current", "<100 µA", "", ""),
            ("Charge current", "545 mA ±10%", "", ""),
            ("SD_MODE", "0.27–0.38 V", "", ""),
            ("ADC", "0.25 × V_REG", "", ""),
        ]
        self.std_table(("Measurement", "Expected", "Measured", "Pass"), record,
                       (50, 55, 50, 25),
                       aligns=("LEFT", "LEFT", "CENTER", "CENTER"),
                       font=7.0, line_height=3.4, min_row_height=5.2)

        self.h2("Sign-off")
        signoff = [
            ("Prepared", "", "2026-11-21", ""),
            ("Reviewed", "", "", ""),
            ("Approved", "", "", ""),
        ]
        self.std_table(("Role", "Name", "Date", "Signature"), signoff,
                       (30, 60, 35, 55),
                       aligns=("LEFT", "LEFT", "LEFT", "LEFT"),
                       font=7.5, line_height=4.2, min_row_height=8.0, zebra=False)
        self.note(
            "Stop conditions: any rail short, a reversed cell, a hot U2/U7, or a latch that will not drop. "
            "Do not connect the strip or speaker until the rails and the latch pass."
        )

    # ---------------------------------------------------------------- page 9

    def page_appendix(self):
        self.add_page()
        self.section(
            "Appendix A",
            "Pin map, sources & revision",
            "The pin map is the firmware contract. It matches Firmware/Janjanbi_devboard/src/shared/pinout.h "
            "line for line; do not renumber a GPIO without changing both sides.",
        )
        self.h2("A.1  GPIO map")
        self.std_table(("GPIO", "Module pin", "Net", "Function", "Constraint"), GPIO,
                       (16, 22, 34, 58, 50),
                       aligns=("CENTER", "CENTER", "LEFT", "LEFT", "LEFT"),
                       font=6.8, line_height=3.2, min_row_height=4.8)

        self.h2("A.2  Source files")
        self.bullets([
            "Hardware/Janjanbi/Janjanbi.kicad_sch — schematic, 48 components, 47 nets.",
            "Hardware/Janjanbi/Janjanbi.kicad_pcb — layout, 48 footprints, 0 unconnected.",
            "Hardware/Janjanbi/production/ — bom.csv, designators.csv, positions.csv, netlist.ipc (20:57:44 export).",
            "Hardware/Janjanbi/Docs/CAPABILITIES.md and Production review.md — design rationale and open items.",
            "Firmware/Janjanbi_devboard/src/shared/pinout.h — firmware pin map (matches the board).",
        ], size=7.3, lh=3.55)

        self.h2("A.3  Revision history")
        revs = [
            ("A", "2026-11-21", "Initial materials release: BOM snapshot, SMD/PTH split, additional parts, assembly and bring-up notes.", "20:57"),
            ("B", "pending", "Close R31/J1/TOUCH1/U1 fields; add the U1 header to the BOM; record speaker, gain and cell decisions.", "—"),
        ]
        self.std_table(("Rev", "Date", "Description", "Design rev"), revs,
                       (10, 24, 128, 18),
                       aligns=("CENTER", "LEFT", "LEFT", "CENTER"),
                       font=6.9, line_height=3.35, min_row_height=5.0)

        # bottom: document control + back render
        y = self.get_y() + 3.0
        self.set_xy(15, y)
        self.set_font("UI", "B", 7.2)
        self.set_text_color(*GREEN)
        self.cell(88, 4, "A.4  Document control")
        self.set_xy(15, y + 4.2)
        self.set_font("UI", "", 6.5)
        self.set_text_color(*TEXT)
        self.multi_cell(88, 3.3,
                        "LCSC codes and stock were valid at the 2026-11-21 export; verify live availability and "
                        "package before an assembly upload. This is a snapshot of design revision 20:57. If the "
                        "board changes, regenerate production/ and update this file. The generator for this PDF "
                        "is Docs/Materials/build_materials.py.",
                        new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        self.image(str(ASSETS / "board_bottom.jpg"), x=108, y=y, w=87, h=55.5)
        self.set_xy(108, y + 56.5)
        self.set_font("UI", "", 5.8)
        self.set_text_color(*MUTED)
        self.cell(87, 3, "Bottom silk: BATT1 +/−, J1 +/IO1/−, module USB end, U3/U7 identities.", align="L")

    # ---------------------------------------------------------------- build

    def build(self):
        self.cover()
        self.page_summary()
        self.page_smd()
        self.page_pth()
        self.page_additional()
        self.page_interfaces()
        self.page_assembly()
        self.page_bringup()
        self.page_appendix()
        self.alias_nb_pages()
        OUT.parent.mkdir(parents=True, exist_ok=True)
        self.output(str(OUT))
        return OUT


if __name__ == "__main__":
    pdf = MaterialsPDF()
    out = pdf.build()
    print(f"wrote {out}")
    print(f"pages: {pdf.page_no()}")
