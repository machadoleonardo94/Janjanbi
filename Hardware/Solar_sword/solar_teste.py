"""Espada Solar: trajeto da fita/vergalhões e peça de teste da ponta.

    pip install trimesh manifold3d shapely scipy rtree networkx matplotlib numpy
    python solar_teste.py

Lê "Solar do Milzao.stl", escala para LENGTH e gera na própria pasta:
  teste_ponta_A.stl / teste_ponta_B.stl  as duas metades, face de colagem na mesa
  plano_solar.png                        trajeto proposto sobre o mapa de espessura
  solar_com_ponte.stl                    espada inteira em 1,9 m com a ponte (ainda sem canais)
  tampa_baterias.stl                     tampa das duas 18650 (lingueta + 1 parafuso de madeira 2,9)
  teste_tampa_baixo.stl / _cima.stl      recorte das duas metades em volta das células
O reforço lateral é achado por busca com raio mínimo de curva, e pede uma ponte na fresta
da guarda (no plano do reforço a lâmina não se liga ao miolo). As duas 18650 ficam na lâmina,
ao lado da PCB e por fora do reforço, para nenhum fio de energia passar pela guarda ou pelo punho.
Coordenadas (mm): y = comprimento a partir da ponta, x = largura, z = espessura.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import manifold3d as mf
import numpy as np
import trimesh
from shapely import contains_xy
from shapely.geometry import LineString, Polygon, box as sbox
from shapely.geometry.polygon import orient
from scipy.ndimage import distance_transform_edt
from shapely.ops import unary_union

HERE = Path(__file__).parent
SRC = HERE.parent / "Janjanbi" / "Assets" / "Solar do Milzao.stl"
LENGTH = 1900.0                               # comprimento final da espada
K = LENGTH / 1505.7                           # posições abaixo foram medidas a 1505,7 mm

STRIP_W, STRIP_T = 13.5, 4.0
CH_Z, CH_R = STRIP_W + 0.8, STRIP_T + 0.7     # canaleta 14,3 x 4,7
T_MIN = 17.0                                  # espessura mínima onde a canaleta passa
ROD_D = 6.5                                   # vergalhão 6 mm + epóxi
PIN_D, PIN_H = 1.9, 4.5                       # pinos de filamento 1,75
TEST_LEN = 200.0
DEEP_EXTRA = 5.0                              # lado x<centro: fita 5 mm mais funda
STRIP_END = 785.0 * K
CELL_L, CELL_W, CELL_H = 72.0, 23.0, 19.5     # bolsão de cada 18650 com BMS lateral
# tampa das células, na face +z: apoia num degrau no teto dos bolsões
LID_LIP, LID_FOLGA = 2.0, 0.2                 # aba do apoio e folga por lado
LID_END = 12.0                                # sobra do lado da PCB (lâmina grossa), para o parafuso
BAY_L = 14.0                                  # entre as células: conectores (um MX2.0 por célula)
TONGUE_W, TONGUE_L, TONGUE_H = 14.0, 3.0, 2.2
# parafuso de madeira escareado 2,9 direto no PETG
SCREW_D, HEAD_D = 3.2, 5.8                    # passagem na tampa e boca do escareado (90 graus)
PILOT_D, PILOT_H = 2.3, 9.0                   # furo guia na lâmina, abaixo do apoio


def load():
    m = trimesh.load(SRC, process=True)
    parts = trimesh.graph.connected_components(m.face_adjacency, nodes=np.arange(len(m.faces)), min_len=100)
    m = m.submesh([parts[0]], append=True, repair=False)     # descarta caquinhos soltos
    m.apply_scale(LENGTH / m.extents[1])
    m.merge_vertices(digits_vertex=3)
    m.update_faces(m.nondegenerate_faces())
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    trimesh.repair.fill_holes(m)
    trimesh.repair.fix_normals(m)
    return m


def thickness_map(m, r=0.5):
    nx, ny = int(m.bounds[1][0] / r) + 2, int(m.bounds[1][1] / r) + 2
    hi, lo = np.full((ny, nx), -1e9), np.full((ny, nx), 1e9)
    for (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) in m.triangles:
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-9:
            continue
        i0, i1 = int(np.ceil(min(x0, x1, x2) / r)), int(max(x0, x1, x2) / r)
        j0, j1 = int(np.ceil(min(y0, y1, y2) / r)), int(max(y0, y1, y2) / r)
        if i1 < i0 or j1 < j0:
            continue
        X, Y = np.meshgrid(np.arange(i0, i1 + 1) * r, np.arange(j0, j1 + 1) * r)
        a = ((y1 - y2) * (X - x2) + (x2 - x1) * (Y - y2)) / d
        b = ((y2 - y0) * (X - x2) + (x0 - x2) * (Y - y2)) / d
        c = 1 - a - b
        k = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
        if k.any():
            z = (a * z0 + b * z1 + c * z2)[k]
            j, i = np.nonzero(k)
            np.maximum.at(hi, (j + j0, i + i0), z)
            np.minimum.at(lo, (j + j0, i + i0), z)
    solid = hi > -1e8
    th = np.where(solid, hi - lo, 0.0)
    zmid = float(np.median(((hi + lo) / 2)[th > 16]))
    return th, zmid, r


def blade_region(th, r):
    """Contorno externo da área onde a espessura comporta a fita."""
    xs, ys = np.arange(th.shape[1]) * r, np.arange(th.shape[0]) * r
    blade = np.where(ys[:, None] <= STRIP_END + 45, th, 0.0)        # só a lâmina, sem a guarda
    cs = plt.contour(xs, ys, blade, levels=[T_MIN])
    loops = [p for p in cs.get_paths()[0].to_polygons(closed_only=False) if len(p) > 50]
    plt.close()
    loop = max(loops, key=lambda p: Polygon(p).area if len(p) > 3 else 0)
    poly = Polygon(loop).buffer(0)
    if poly.geom_type != "Polygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    poly = Polygon(poly.exterior)
    poly = poly.buffer(6).buffer(-6).intersection(poly.buffer(0.2))    # tira dentes dos ornamentos
    poly = poly.buffer(-11).buffer(11)                                 # raio mínimo de dobra
    return max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)


# ------------------------------------------------------------------ sólidos
def prism(geom, z0, z1):
    geoms = getattr(geom, "geoms", [geom])
    out = []
    for g in geoms:
        if g.area < 1:
            continue
        g = orient(g, sign=1.0)                                   # furos no sentido horário
        rings = [np.array(g.exterior.coords)[:-1]] + [np.array(i.coords)[:-1] for i in g.interiors]
        cs = mf.CrossSection([ring.tolist() for ring in rings])
        out.append(cs.extrude(z1 - z0).translate((0, 0, z0)))
    return mf.Manifold.batch_boolean(out, mf.OpType.Add)


def bar_y(x, z, y0, y1, d):
    c = mf.Manifold.cylinder(y1 - y0, d / 2, d / 2, 48).rotate((-90, 0, 0))
    return c.translate((x, y0, z))


def to_trimesh(man):
    mesh = man.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=False)


# ------------------------------------------------------------------ reforço, ponte, PCB e plano
# Posições em mm para LENGTH = 1900. O mapa de espessura (hi - lo) esconde os vãos internos,
# então o reforço e os bolsões são conferidos na geometria real.
ROD_R_MIN = 1600.0                            # raio mínimo das curvas do reforço lateral
ROD_Y0, ROD_Y1 = 450, 1680
CENTER_ROD_END = 780.0
# ponte na fresta da guarda, uma de cada lado: (y, afastamento), facetas retas entre as bordas vizinhas
BRIDGE = [(1187, 33), (1205, 61), (1214, 61), (1240, 31)]
BRIDGE_Z, BRIDGE_CHAMFER = 12.0, 3.0          # meia espessura e chanfro


def midplane(m, cx, zm):
    """Onde há material de zm-4 a zm+4 (grade de 1 mm, mask[y, x])."""
    def region(z):
        s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
        loops = [Polygon(d[:, :2]).buffer(0) for d in s.discrete if len(d) > 3]
        out = Polygon()
        for p in sorted((g for p in loops for g in getattr(p, "geoms", [p]) if g.area > 1),
                        key=lambda g: -g.area):
            out = out.symmetric_difference(p)
        return out

    allow = region(zm - 4).intersection(region(zm)).intersection(region(zm + 4))
    x, y = np.meshgrid(np.arange(int(m.bounds[1][0]) + 2.0), np.arange(int(LENGTH) + 1.0))
    return contains_xy(allow, x, y)


def bridged(mask, cx):
    x, y = np.meshgrid(np.arange(mask.shape[1]), np.arange(mask.shape[0]))
    out = mask.copy()
    for side in (1, -1):
        out |= contains_xy(Polygon([(cx + side * o, yy) for yy, o in BRIDGE]), x, y)
    return out


def bridge_solid(cx, zm):
    """As duas pontes, com as bordas chanfradas."""
    ys = [y for y, _ in BRIDGE]
    lo, hi = min(o for _, o in BRIDGE), max(o for _, o in BRIDGE)
    mid_y = sum(ys) / len(ys)
    parts = []
    for side in (1, -1):
        points = []
        for y, o in BRIDGE:
            full = (cx + side * o, y)
            inset = (cx + side * float(np.clip(o, lo + BRIDGE_CHAMFER, hi - BRIDGE_CHAMFER)),
                     y + BRIDGE_CHAMFER * np.sign(mid_y - y))
            for sign in (1, -1):
                points.append((*full, zm + sign * (BRIDGE_Z - BRIDGE_CHAMFER)))
                points.append((*inset, zm + sign * BRIDGE_Z))
        parts.append(mf.Manifold.hull_points(points))
    return parts[0] + parts[1]


def route_rod(mask, cx, clear=5.0, dy=20):
    """Caminho (y, afastamento) sem curva mais fechada que ROD_R_MIN, igual dos dois lados."""
    dist = distance_transform_edt(bridged(mask, cx))
    off = np.arange(0, 110, 0.25)
    n, smax = len(off), 40                                # inclinação = s * 0,0125
    ks = int(dy / ROD_R_MIN / 0.0125 + 1e-9)
    assert ks >= 1
    a = np.clip(np.round(cx + off).astype(int), 0, dist.shape[1] - 1)
    b = np.clip(np.round(cx - off).astype(int), 0, dist.shape[1] - 1)

    def free(y):
        return np.minimum(dist[y, a], dist[y, b])

    ys = list(range(ROD_Y0, ROD_Y1 + 1, dy))
    cost = np.full((n, 2 * smax + 1), np.inf)
    cost[(off >= 8) & (off <= 12) & (free(ys[0]) >= clear), smax] = 0
    back = []
    for i in range(1, len(ys)):
        here, mid_free = free(ys[i]), free((ys[i] + ys[i - 1]) // 2)
        new, prev_s = np.full_like(cost, np.inf), np.zeros(cost.shape, int)
        for s in range(-smax, smax + 1):
            cand = np.full((n, 2 * ks + 1), np.inf)
            for j, ds in enumerate(range(-ks, ks + 1)):
                if -smax <= s - ds <= smax:
                    cand[:, j] = cost[:, s - ds + smax] + ds * ds
            best = cand.argmin(1)
            val = cand[np.arange(n), best]
            moved, src = np.full(n, np.inf), np.zeros(n, int)
            if s >= 0:
                moved[s:], src[s:] = val[:n - s], best[:n - s]
            else:
                moved[:n + s], src[:n + s] = val[-s:], best[-s:]
            moved = moved + 2.0 / np.maximum(here, 1)
            moved[(here < clear) | (mid_free[np.clip(np.arange(n) - s // 2, 0, n - 1)] < clear)] = np.inf
            new[:, s + smax] = moved
            prev_s[:, s + smax] = s - (src - ks)
        cost = new
        back.append(prev_s)
    end = cost.copy()
    end[~((off >= 4) & (off <= 12))] = np.inf
    end[:, :smax - 4] = end[:, smax + 5:] = np.inf
    assert np.isfinite(end.min()), "sem rota com esse raio"
    o, s = np.unravel_index(end.argmin(), end.shape)
    s -= smax
    path = [(ys[-1], off[o])]
    for i in range(len(ys) - 1, 0, -1):
        previous = back[i - 1][o, s + smax]
        o, s = o - s, previous
        path.append((ys[i - 1], off[o]))
    return np.array(path[::-1])


def find_pcb(sword, cx, zm, rod):
    """Placa 34 (x) x 44 (y) do lado +x, com o USB virado para a borda, fora do reforço."""
    def inside(x0, y0, w, h, z0, z1):
        return (mf.Manifold.cube((w, h, z1 - z0)).translate((x0, y0, z0)) - sword).volume() < 1.0

    for y0 in range(1180, 940, -4):
        first = np.interp(np.arange(y0, y0 + 49), rod[:, 0], rod[:, 1]).max() + 6
        for off in np.arange(first, first + 70, 2.0):
            x0 = cx + off
            if inside(x0 - 2, y0 - 2, 40, 50, zm - 6.5, zm + 14) and inside(x0 + 36, y0 + 4, 24, 16, zm - 1, zm + 11):
                return x0, y0
    raise RuntimeError("sem lugar para a PCB")


def find_cells(sword, cx, zm, rod, pcb, poly):
    """Dois bolsões do lado +x (o da PCB), metade em cada peça: entre o reforço e a fita,
    do lado da ponta em relação à PCB. Devolve os cantos (x0, y0)."""
    band = poly.difference(poly.buffer(-CH_R)).intersection(sbox(-10, -10, 900, STRIP_END))
    channel = prism(band, zm - CH_Z / 2, zm + CH_Z / 2)
    taken = [(pcb[0] - 2, pcb[1] - 2, 62, 50)]                     # PCB e USB: x, y, largura, comprimento
    cells = []
    for _ in range(2):
        for y0 in range(int(pcb[1] - CELL_L - LID_END - 3), 600, -2):
            first = np.interp(np.arange(y0 - 2, y0 + CELL_L + 3), rod[:, 0], rod[:, 1]).max() + ROD_D / 2 + 4
            for off in np.arange(np.ceil(first), first + 60, 1.0):
                x0 = cx + off
                if cells and y0 > cells[0][1] - CELL_L - BAY_L:     # vão dos conectores
                    continue
                if any(x0 < x + w + 3 and x + 3 < x0 + CELL_W + 6 and y0 < y + h + 3 and y + 3 < y0 + CELL_L + 6
                       for x, y, w, h in taken):
                    continue
                probe = mf.Manifold.cube((CELL_W + 5, CELL_L + 5, CELL_H + 5)).translate(
                    (x0 - 2.5, y0 - 2.5, zm - CELL_H / 2 - 2.5))
                if (probe - sword).volume() < 1.0 and (probe ^ channel).volume() < 0.01:
                    break
            else:
                continue
            cells.append((float(x0), float(y0)))
            taken.append((x0, y0, CELL_W, CELL_L))
            break
        else:
            raise RuntimeError("sem lugar para as 18650")
    return cells


def block(x0, x1, y0, y1, z0, z1):
    return mf.Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cell_boxes(cells, zm):
    return [block(x, x + CELL_W, y, y + CELL_L, zm - CELL_H / 2, zm + CELL_H / 2) for x, y in cells]


def service_space(cells, pcb, zm):
    """Tudo que a tampa abre além das células: vão dos conectores, passagens nas divisórias e o
    túnel curto até a PCB. Os fios correm dentro dos bolsões, por cima do BMS."""
    (xa, ya), (xb, yb) = cells                       # a = perto da PCB, b = do lado da ponta
    ledge = zm + CELL_H / 2
    space = block(min(xa, xb), max(xa, xb) + CELL_W, yb + CELL_L + 1.5, ya - 1.5, zm - CELL_H / 2, ledge)  # conectores
    for x, y0 in ((xb, yb + CELL_L - 0.5), (xa, ya - 2.5)):                       # passagens para o vão
        space += block(x + CELL_W - 6, x + CELL_W, y0, y0 + 3, zm + 4, ledge)
    space += block(xa + CELL_W - 5, xa + CELL_W - 1, ya + CELL_L - 0.5, pcb[1] + 2, zm + 5, zm + 9)       # até a PCB
    return space


def lid_footprint(cells):
    """x0, x1, y0, y1 do retângulo que envolve o rebaixo da tampa."""
    return (min(x for x, _ in cells) - LID_LIP, max(x for x, _ in cells) + CELL_W + LID_LIP,
            cells[1][1] - LID_LIP, cells[0][1] + CELL_L + LID_END)


def lid_outline(cells, z0, z1, f=0.0):
    """Contorno da tampa: mais estreito sobre a célula da ponta, onde a lâmina afina."""
    x0, x1, y0, y1 = lid_footprint(cells)
    step = cells[1][1] + CELL_L
    narrow = cells[1][0] + CELL_W + LID_LIP
    return block(x0 + f, narrow - f, y0 + f, step + f + 0.1, z0, z1) + block(x0 + f, x1 - f, step + f, y1 - f, z0, z1)


def battery_lid(sword, zm, cells):
    """Rebaixo (tirar da metade de cima), tampa, furo guia, posição do parafuso e espessura ali.
    A tampa herda a face da lâmina. Lingueta do lado da ponta, parafuso do lado da PCB."""
    x0, x1, y0, y1 = lid_footprint(cells)
    ledge, f = zm + CELL_H / 2, LID_FOLGA
    xc = (x0 + cells[1][0] + CELL_W + LID_LIP) / 2                     # centro da parte estreita
    recess = lid_outline(cells, ledge, zm + 60)
    recess += block(xc - TONGUE_W / 2 - f, xc + TONGUE_W / 2 + f, y0 - TONGUE_L - 0.3, y0 + 0.1, ledge, ledge + TONGUE_H + 0.3)
    lid = sword ^ lid_outline(cells, ledge, zm + 60, f)
    lid += block(xc - TONGUE_W / 2, xc + TONGUE_W / 2, y0 - TONGUE_L, y0 + f + 0.5, ledge, ledge + TONGUE_H)
    screw = ((x0 + x1) / 2, y1 - LID_END / 2)

    def hole(d, za, zb):
        return mf.Manifold.cylinder(zb - za, d / 2, d / 2, 48).translate((screw[0], screw[1], za))

    # cabeça rente: a boca do escareado fica no ponto mais baixo da face em volta do furo
    faces = [sword ^ block(screw[0] + dx - 0.2, screw[0] + dx + 0.2, screw[1] + dy - 0.2, screw[1] + dy + 0.2, ledge, zm + 60)
             for dx, dy in ((0, 0), (HEAD_D / 2, 0), (-HEAD_D / 2, 0), (0, HEAD_D / 2), (0, -HEAD_D / 2))]
    top = min(f_.bounding_box()[5] for f_ in faces)
    depth = (HEAD_D - SCREW_D) / 2
    sink = mf.Manifold.cylinder(depth, SCREW_D / 2, HEAD_D / 2, 48).translate((*screw, top - depth))
    lid -= hole(SCREW_D, ledge - 1, zm + 60) + sink + hole(HEAD_D, top, zm + 60)
    return recess, lid, hole(PILOT_D, ledge - PILOT_H, ledge + 0.1), screw, top - ledge


def export_lid(sword, cx, zm, cells, pcb, side, poly):
    recess, lid, insert, screw, at_screw = battery_lid(sword, zm, cells)
    x0, x1, y0, y1 = lid_footprint(cells)
    pockets = mf.Manifold.batch_boolean(cell_boxes(cells, zm), mf.OpType.Add)
    pcb_box = block(pcb[0], pcb[0] + 36, pcb[1], pcb[1] + 46, zm - 4.5, zm + 12)
    assert (recess ^ pcb_box).volume() < 0.01, "tampa invade a PCB"
    space = service_space(cells, pcb, zm) + recess + insert
    band = poly.difference(poly.buffer(-CH_R)).intersection(sbox(-10, -10, 900, STRIP_END))
    assert (space ^ prism(band, zm - CH_Z / 2, zm + CH_Z / 2)).volume() < 0.01, "abertura invade a canaleta"
    assert len(lid.decompose()) == 1, "tampa em pedaços"
    rods = mf.Manifold.batch_boolean(
        [mf.Manifold.batch_hull([mf.Manifold.sphere(ROD_D / 2, 24).translate((cx + float(o), float(y), zm))
                                 for y, o in pair]) for pair in zip(side[:-1], side[1:])
         if y0 - 40 < pair[0][0] < y1 + 40], mf.OpType.Add)
    coupon = sword ^ block(x0 - 4, x1 + 4, y0 - TONGUE_L - 5, y1 + 4, zm - 60, zm + 60)
    coupon -= pockets + service_space(cells, pcb, zm) + rods + recess + insert
    assert ((lid_outline(cells, zm + CELL_H / 2, zm + 60) - sword) ^ pockets).volume() < 1, "célula sem teto"
    top, bottom = coupon.split_by_plane((0, 0, 1), zm)
    ledge = zm + CELL_H / 2
    for name, part, flip in (("teste_tampa_cima", top, False), ("teste_tampa_baixo", bottom, True),
                             ("tampa_baterias", lid, False)):
        t = to_trimesh(part)
        if flip:
            t.apply_transform(trimesh.transformations.rotation_matrix(np.pi, (0, 1, 0)))
        t.apply_translation(-np.array([t.bounds[:, 0].mean(), t.bounds[0, 1], t.bounds[0, 2]]))
        t.export(HERE / f"{name}.stl")
        print(f"{name}: {t.extents.round(1)} mm, {part.volume() / 1000:.0f} cm3, "
              f"corpos={len(part.decompose())}, estanque={t.is_watertight}")
    heights = []
    for y in np.linspace(y0 + 1, y1 - 1, 40):
        right = x1 if y > cells[1][1] + CELL_L else cells[1][0] + CELL_W + LID_LIP
        for x in np.linspace(x0 + 1, right - 1, 7):
            probe = sword ^ block(x - 0.2, x + 0.2, y - 0.2, y + 0.2, ledge, zm + 60)
            heights.append(probe.bounding_box()[5] - ledge if probe.volume() > 0 else 0.0)
    print(f"tampa: x {x0:.0f} - {x1:.0f}, y {y0:.0f} - {y1:.0f}, espessura {min(heights):.1f} a {max(heights):.1f} mm; "
          f"no parafuso {at_screw:.1f} mm: parafuso 2,9 x {min(at_screw + PILOT_H - 1, 16):.0f}")


def plan_figure(th, mask, poly, cx, rod, web, pcb, cells):
    fig, ax = plt.subplots(figsize=(20, 7))
    extent = [0, mask.shape[0], 0, mask.shape[1]]
    ax.imshow(th[::2, ::2].T > 0.1, origin="lower", cmap="Greys", alpha=0.15,
              extent=[0, th.shape[0] / 2, 0, th.shape[1] / 2])
    ax.imshow(np.ma.masked_where(~mask.T, mask.T), origin="lower", cmap="Greys", vmin=0, vmax=2,
              alpha=0.7, extent=extent)
    ax.imshow(np.ma.masked_where(~web.T, web.T), origin="lower", cmap="autumn", extent=extent,
              interpolation="nearest")
    path = np.array(poly.buffer(-CH_R / 2).exterior.coords)
    seg = LineString(path).intersection(sbox(-10, -10, 900, STRIP_END))
    length = seg.length
    for g in getattr(seg, "geoms", [seg]):
        x, y = g.xy
        ax.plot(y, x, color="red", lw=2.5)
    ax.plot([], [], color="red", lw=2.5, label=f"fita LED (~{length / 1000:.2f} m)")
    ax.plot([113, CENTER_ROD_END], [cx, cx], color="black", lw=3, label="reforço central reto")
    for side in (1, -1):
        ax.plot(rod[:, 0], cx + side * rod[:, 1], color="blue", lw=2.5,
                label=f"reforço lateral (x2), raio >= {ROD_R_MIN / 1000:.1f} m" if side == 1 else None)
    ax.plot([], [], color="orangered", lw=8, label="ponte a acrescentar na guarda")
    x0, y0 = pcb
    for (ya, xa, h, w), name, col, dx in [((y0, x0, 46, 36), "PCB", "green", 0),
                                         ((y0 + 6, x0 + 36, 14, 24), "USB", "green", 0)] + [
                                         ((b, a, CELL_L, CELL_W), "18650", "darkorange", 0) for a, b in cells]:
        ax.add_patch(plt.Rectangle((ya, xa), h, w, fill=False, ec=col, lw=2.2))
        ax.text(ya + h / 2, xa + w / 2 + dx, name, ha="center", va="center", color=col, weight="bold", fontsize=9)
    a0, a1, b0, b1 = lid_footprint(cells)
    ax.add_patch(plt.Rectangle((b0, a0), b1 - b0, a1 - a0, fill=False, ec="saddlebrown", lw=1.2, ls="--"))
    ax.plot([], [], color="saddlebrown", ls="--", label="tampa das baterias (uma face)")
    ax.axvline(TEST_LEN, color="gray", ls="--")
    ax.text(TEST_LEN / 2, 20, "teste", ha="center")
    ax.set_xlim(0, LENGTH + 5)
    ax.set_ylim(0, th.shape[1] / 2)
    ax.set_aspect("equal")
    ax.set_xticks(range(0, int(LENGTH) + 1, 100))
    ax.legend(loc="upper left")
    plt.tight_layout()
    plt.savefig(HERE / "plano_solar.png", dpi=100)
    plt.close()
    return length


def main():
    m = load()
    th, zm, r = thickness_map(m)
    poly = blade_region(th, r)
    # eixo da lâmina: meio do trecho maciço
    row = np.nonzero(th[int(400 * K / r)] > 0.1)[0]
    cx = float((row[0] + row[-1]) / 2 * r)
    mask = midplane(m, cx, zm)
    side = route_rod(mask, cx)
    web = bridged(mask, cx) & ~mask

    sword = mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                                tri_verts=np.asarray(m.faces, np.uint32)))
    assert sword.status() == mf.Error.NoError, sword.status()
    pcb = find_pcb(sword, cx, zm, side)
    full = sword + bridge_solid(cx, zm)
    to_trimesh(full).export(HERE / "solar_com_ponte.stl")
    print(f"espada com ponte: {full.volume() / 1000:.0f} cm3, ponte acrescenta "
          f"{(full.volume() - sword.volume()) / 1000:.1f} cm3, corpos={len(full.decompose())}")
    cells = find_cells(sword, cx, zm, side, pcb, poly)
    length = plan_figure(th, mask, poly, cx, side, web, pcb, cells)
    export_lid(sword, cx, zm, cells, pcb, side, poly)
    coupon = sword ^ mf.Manifold.cube((600, TEST_LEN, 100)).translate((0, 0, zm - 50))

    # contorno de teste: metade x>=cx na posição nominal, x<cx mais funda
    right = poly.intersection(sbox(cx, 0, 900, LENGTH))
    left = poly.buffer(-DEEP_EXTRA).intersection(sbox(0, 0, cx, LENGTH))
    test = unary_union([right, left]).buffer(-11).buffer(11)
    test = max(getattr(test, "geoms", [test]), key=lambda g: g.area)
    band = test.difference(test.buffer(-CH_R)).intersection(sbox(0, 0, 600, TEST_LEN + 1))
    channel = prism(band, zm - CH_Z / 2, zm + CH_Z / 2)
    rod_y0 = band.bounds[1] + 17
    rod = bar_y(cx, zm, rod_y0, TEST_LEN + 1, ROD_D)
    breach = (channel ^ mf.Manifold.cube((600, TEST_LEN, 100)).translate((0, 0, zm - 50))) - sword

    pins = []                               # a meio caminho entre o vergalhão e a canaleta
    for y in (rod_y0 + 13, TEST_LEN - 16):
        strip = band.intersection(sbox(0, y - 3, 900, y + 3))
        inner = min(abs(x - cx) for g in getattr(strip, "geoms", [strip]) for x, _ in g.exterior.coords)
        off = (ROD_D / 2 + inner) / 2
        pins += [(cx - off, y), (cx + off, y)]
    cut = coupon - channel - rod
    for x, y in pins:                       # pino não pode invadir canaleta nem vergalhão
        probe = mf.Manifold.cylinder(2 * PIN_H, PIN_D / 2 + 0.8, PIN_D / 2 + 0.8, 32).translate((x, y, zm - PIN_H))
        assert (probe ^ channel).volume() < 0.01 and (probe ^ rod).volume() < 0.01, f"pino em {x:.0f},{y}"
    for x, y in pins:
        cut -= mf.Manifold.cylinder(2 * PIN_H, PIN_D / 2, PIN_D / 2, 32).translate((x, y, zm - PIN_H))

    low, high = cut.split_by_plane((0, 0, 1), zm)[1], cut.split_by_plane((0, 0, 1), zm)[0]
    for name, half, flip in (("A", high, False), ("B", low, True)):
        t = to_trimesh(half)
        if flip:
            t.apply_transform(trimesh.transformations.rotation_matrix(np.pi, (0, 1, 0)))
        t.apply_translation(-np.array([t.bounds[:, 0].mean(), t.bounds[0, 1], t.bounds[0, 2]]))
        t.export(HERE / f"teste_ponta_{name}.stl")
        bodies = len(half.decompose())
        print(f"teste_ponta_{name}: {t.extents.round(1)} mm, {half.volume() / 1000:.0f} cm3, "
              f"corpos={bodies}, estanque={t.is_watertight}")

    print(f"eixo x={cx:.1f}  plano de corte z={zm:.2f}")
    print(f"fita: {length:.0f} mm de trajeto")
    print(f"canaleta fora da malha (deve ser ~0): {breach.volume():.1f} mm3")
    print(f"canaleta na peça: y de {band.bounds[1]:.0f} até {TEST_LEN:.0f}; vergalhão a partir de {rod_y0:.0f}")
    widths = np.array([(np.ptp(np.nonzero(row)[0]) * r) if row.any() else 0.0 for row in th > 0.1])
    wide = np.nonzero(widths[int(200 / r):] > 195)[0]
    print(f"espessura em y={400 * K:.0f}: {th[int(400 * K / r), int(cx / r)]:.1f} mm; largura máxima {widths.max():.0f} mm")
    print(f"meia lâmina cabe na CR30 (<=195 mm) até y={(int(200 / r) + wide[0]) * r:.0f}")
    slope = np.diff(side[:, 1]) / np.diff(side[:, 0])
    bend = np.abs(np.diff(slope)).max() / (side[1, 0] - side[0, 0])
    print(f"reforço lateral: 2 x {LineString(side).length:.0f} mm, raio mínimo {1 / bend:.0f} mm, "
          f"afastamento máx. {side[:, 1].max():.1f}; central {CENTER_ROD_END - 113:.0f} mm")
    ys, xs = np.nonzero(web)
    print(f"ponte: y {ys.min()} - {ys.max()}, {web.sum() / 2:.0f} mm2 por lado")
    print(f"PCB: x {pcb[0]:.0f} - {pcb[0] + 36:.0f}, y {pcb[1]} - {pcb[1] + 46}; USB para a borda")
    for x0, y0 in cells:
        print(f"18650: x {x0:.0f} - {x0 + CELL_W:.0f}, y {y0:.0f} - {y0 + CELL_L:.0f}")

if __name__ == "__main__":
    main()
