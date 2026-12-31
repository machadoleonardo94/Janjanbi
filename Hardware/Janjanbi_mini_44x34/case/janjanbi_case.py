"""Caixa minimalista da Janjanbi Mini (44 x 34 mm).

    pip install build123d
    python janjanbi_case.py

Gera janjanbi_base.stl, janjanbi_tampa.stl (já na orientação de impressão) e
janjanbi_case.step (montada, para abrir no Fusion). Medidas em mm.

Coordenadas: X/Y = placa vista de cima, origem no canto inferior esquerdo
(USB na borda de cima, Y = 34). Z = 0 no piso interno.
"""
from pathlib import Path

from build123d import *

OUT = Path(__file__).parent

# ---------------------------------------------------------------- parâmetros
STANDOFF = 4.0                      # vão sob a placa (fios / header 90 graus)
H = 17.0                            # altura interna
WALL, FLOOR, LID = 2.2, 1.6, 2.0
X0, X1 = -0.6, 65.0                 # cavidade interna
Y0, Y1 = -27.4, 35.4
R_OUT = 5.0

DIV_X0, DIV_X1 = 44.5, 45.7         # divisória placa | bateria
BAY_CX = (DIV_X1 + X1) / 2          # baia de 19.3 x 62.8

LIP_T, LIP_CLR, LIP_H = 0.9, 0.15, 3.0

HOLES = [(40.95, 30.95), (3.05, 3.05)]      # H1, H2 (M3)
PILOT_D = 2.6                               # M3 x 6 direto no plástico
RESTS = [(5.5, 32.2), (38.2, 1.8)]          # apoios nos cantos sem furo

SPK_L, SPK_W = 35.0, 25.0
SPK_X0, SPK_Y0 = 3.5, -26.0

BTN_MAIN = (11.8, 5.4)                              # BT1
BTN_MOD = [(6.52, 25.21), (12.02, 25.21)]           # BOOT / RST do SuperMini
TIP_MAIN = STANDOFF + 5.39 + 0.25                   # ponta da haste, BT1
TIP_MOD = STANDOFF + 7.80                           # ponta das hastes do módulo

USB_X, USB_Z = 9.31, STANDOFF + 6.9
HARNESS_X = 32.64                                   # alinhado com o J1
LED_X, LED_Y = 39.15, 19.6                          # D4 / D5


# ---------------------------------------------------------------- utilidades
def rrect(x0, x1, y0, y1, z0, z1, r):
    face = Pos((x0 + x1) / 2, (y0 + y1) / 2, z0) * RectangleRounded(x1 - x0, y1 - y0, r)
    return extrude(face, amount=z1 - z0)


def cavity(off, z0, z1):
    """Contorno interno deslocado para fora em `off`."""
    return rrect(X0 - off, X1 + off, Y0 - off, Y1 + off, z0, z1, 2.8 + off)


def box(x0, x1, y0, y1, z0, z1):
    return Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)


def cyl(x, y, z0, z1, d):
    return Pos(x, y, (z0 + z1) / 2) * Cylinder(d / 2, z1 - z0)


def snap_beads(offset, radius, length, z):
    """Quatro barras redondas, uma por parede, com o eixo a `offset` da cavidade."""
    mx, my = (X0 + X1) / 2, (Y0 + Y1) / 2
    side = Cylinder(radius, length, rotation=(90, 0, 0))
    end = Cylinder(radius, length, rotation=(0, 90, 0))
    return [
        Pos(X0 - offset, my, z) * side, Pos(X1 + offset, my, z) * side,
        Pos(mx + 8, Y0 - offset, z) * end, Pos(mx + 8, Y1 + offset, z) * end,
    ]


def usb_cut():
    """Passagem do conector + rebaixo externo para a capa do plugue."""
    def stadium(w, h, y_from, y_to):
        face = Plane.XZ.offset(-y_from) * Pos(USB_X, USB_Z) * RectangleRounded(w, h, min(h / 2 - 0.05, 2.0))
        return extrude(face, amount=-(y_to - y_from))

    return (stadium(9.8, 4.8, Y1 - 1.0, Y1 + WALL + 1)
            + stadium(13.0, 6.2, Y1 + 0.8, Y1 + WALL + 1))


# ---------------------------------------------------------------- base
def make_base():
    outer = rrect(X0 - WALL, X1 + WALL, Y0 - WALL, Y1 + WALL, -FLOOR, H, R_OUT)
    outer = chamfer(outer.edges().group_by(Axis.Z)[0], 0.8)
    base = outer - cavity(0, 0, H + 1)

    # encaixe da tampa + canais do clique
    base -= cavity(LIP_T + LIP_CLR, H - LIP_H, H + 1)
    for b in snap_beads(0.70, 0.70, 11, H - 1.8):
        base -= b

    # torres dos parafusos e apoios
    for x, y in HOLES:
        base += cyl(x, y, 0, STANDOFF, 6.0)
    for x, y in RESTS:
        base += cyl(x, y, 0, STANDOFF, 3.0)
    for x, y in HOLES:
        base -= cyl(x, y, -0.6, STANDOFF + 0.1, PILOT_D)

    # divisória com passagem para os fios da bateria
    base += box(DIV_X0, DIV_X1, Y0, Y1, 0, 10)
    base -= box(DIV_X0 - 0.1, DIV_X1 + 0.1, 17, 29, 0, 11)

    # berços em V: célula redonda (14500 / vape) assenta no rebaixo, pouch por cima
    for y in (-16.0, 16.0):
        rib = box(DIV_X1, X1, y - 1, y + 1, 0, 3.0)
        rib -= Pos(BAY_CX, y, 8.3) * Cylinder(7.4, 2.4, rotation=(90, 0, 0))
        base += rib

    base -= usb_cut()
    # rasgo do chicote da fita, aberto em cima para passar com o conector já soldado
    base -= box(HARNESS_X - 2.5, HARNESS_X + 2.5, Y0 - WALL - 1, Y0 + 0.1, 6.0, H + 1)
    # entalhe para abrir com a unha
    base -= box(X0 - WALL - 1, X0 - WALL + 0.9, -4, 10, H - 1.2, H + 1)
    return base


# ---------------------------------------------------------------- tampa
def make_lid():
    top = H + LID
    lid = rrect(X0 - WALL, X1 + WALL, Y0 - WALL, Y1 + WALL, H, top, R_OUT)
    lid = chamfer(lid.edges().group_by(Axis.Z)[-1], 0.8)

    lip = cavity(LIP_T, H - LIP_H + 0.15, H) - cavity(0, H - LIP_H, H + 1)
    for b in snap_beads(0.62, 0.62, 10, H - 1.8):
        lip += b - cavity(0.3, H - LIP_H, H + 1)
    lip -= usb_cut()
    lid += lip

    # lingueta que fecha o rasgo do chicote, sobra uma janela de 5 x 5
    lid += box(HARNESS_X - 2.35, HARNESS_X + 2.35, Y0 - WALL, Y0, 11.0, H)

    # moldura do speaker (fixar com fita dupla face)
    c = 0.15
    frame = box(SPK_X0 - c - 1, SPK_X0 + SPK_L + c + 1, SPK_Y0 - c - 1, SPK_Y0 + SPK_W + c + 1, H - 3.5, H)
    frame -= box(SPK_X0 - c, SPK_X0 + SPK_L + c, SPK_Y0 - c, SPK_Y0 + SPK_W + c, H - 4, H + 0.1)
    cy = SPK_Y0 + SPK_W / 2
    frame -= box(SPK_X0 - 3, SPK_X0 + SPK_L + 3, cy - 5, cy + 5, H - 4, H)   # aba e fios
    lid += frame

    # grade do som: rasgos recortados num formato oval
    cx = SPK_X0 + SPK_L / 2
    oval = extrude(Pos(cx, cy, H - 1) * SlotOverall(29, 19), amount=LID + 2)
    for i in range(-3, 4):
        lid -= oval & box(cx - 20, cx + 20, cy + i * 2.9 - 0.7, cy + i * 2.9 + 0.7, H - 1, top + 1)

    # janela dos LEDs de carga, com tubo para a luz não vazar
    shroud = extrude(Pos(LED_X, LED_Y, 8.0) * SlotOverall(6.4, 3.8), amount=H - 8.0)
    slot = extrude(Pos(LED_X, LED_Y, 7.0) * SlotOverall(4.4, 1.8), amount=top - 7.0 + 1)
    lid += shroud
    lid -= slot

    # botões: lingueta flexível de 1 mm (face externa lisa) com haste integrada
    def tongue(cx_, cy_, length, width, direction):
        """Retorna (área da lingueta, área com o rasgo em U)."""
        ang = {"+x": 0, "-y": -90}[direction]

        def shape(w, extra):
            face = Pos(length / 2, 0) * Rectangle(length, w) + Circle(w / 2)
            face = face + Pos(length + extra / 2, 0) * Rectangle(extra, w)
            return Pos(cx_, cy_, 0) * Rot(0, 0, ang) * face

        return shape(width, 0.6), shape(width + 1.3, 0.0)

    buttons = [(BTN_MAIN, TIP_MAIN, 14.0, 7.0, "+x", 3.2)]
    buttons += [(p, TIP_MOD, 13.0, 4.2, "-y", 2.4) for p in BTN_MOD]
    shapes = [tongue(p[0], p[1], ln, w, d) for p, _, ln, w, d, _ in buttons]

    for inner, gap in shapes:                      # alivia até 1 mm de espessura
        lid -= extrude(Pos(0, 0, H - 0.01) * gap, amount=LID - 1.0 + 0.01)
    slits = None
    for inner, gap in shapes:
        cut = extrude(Pos(0, 0, H - 0.5) * gap, amount=LID + 1)
        slits = cut if slits is None else slits + cut
    for inner, gap in shapes:                      # o que sobra é o rasgo em U
        slits -= extrude(Pos(0, 0, H - 1) * inner, amount=LID + 2)
    lid -= slits

    for (bx, by), tip, _, _, _, d in buttons:
        under = H + LID - 1.0                      # face interna da lingueta
        lid += cyl(bx, by, tip, under + 0.01, d)
        lid += Pos(bx, by, under - 0.6) * Cone(d / 2, d / 2 + 0.6, 1.2)
    return lid


if __name__ == "__main__":
    base, lid = make_base(), make_lid()
    export_stl(base, str(OUT / "janjanbi_base.stl"), tolerance=0.02, angular_tolerance=0.2)
    printable = Rot(180, 0, 0) * lid
    printable = Pos(0, 0, -printable.bounding_box().min.Z) * printable
    export_stl(printable, str(OUT / "janjanbi_tampa.stl"), tolerance=0.02, angular_tolerance=0.2)
    base.label, lid.label = "base", "tampa"
    export_step(Compound(label="janjanbi_case", children=[base, lid]), str(OUT / "janjanbi_case.step"))
    for name, part in (("base", base), ("tampa", lid)):
        bb = part.bounding_box()
        print(f"{name}: {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm, "
              f"{part.volume / 1000:.1f} cm3, sólidos={len(part.solids())}, válido={part.is_valid}")
