"""Peso, centro de massa e esforços da Solar (estimativa de viga, não é FEA).

    python estimativa.py          (mesmas dependências de solar_teste.py)

Usa os cortes reais da malha com a ponte, a canaleta, o reforço e os bolsões.
Hipóteses: colagem das metades perfeita, sem emenda no corte analisado, PETG linear.
"""
import sys
sys.dont_write_bytecode = True
from types import SimpleNamespace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import manifold3d as mf
import numpy as np
from shapely.geometry import LineString, Polygon, box as sbox
from shapely.geometry.polygon import orient

import solar_teste as S

RHO_PETG, E_PETG, FORCA_PETG = 1270.0, 1.9e9, 40e6   # kg/m3, Pa, Pa (impresso no plano das camadas)
E_ACO, ESCOA_ACO, D_ACO, ACO_KG_M = 200e9, 500e6, 0.006, 0.222
MAO = 1450.0                                          # mão da frente, mm da ponta
DY = 10.0
# (nome, espessura de parede mm, fração de preenchimento, trechos y impressos maciços)
MACICOS = [(1185, 1240), (1390, 1700)]                  # ponte e punho
IMPRESSAO = [("leve: 2 paredes, 8%", 0.8, 0.08, []), ("média: 3 paredes, 15%", 1.2, 0.15, []),
             ("média + punho e ponte 100%", 1.2, 0.15, MACICOS),
             ("reforçada: 6 paredes, 30%", 2.4, 0.30, []), ("maciça: 100%", 1.2, 1.00, [])]


def modelo():
    m = S.load()
    th, zm, r = S.thickness_map(m)
    poly = S.blade_region(th, r)
    cx = 270.5
    mask = S.midplane(m, cx, zm)
    side = S.route_rod(mask, cx)
    sword = mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                                tri_verts=np.asarray(m.faces, np.uint32)))
    pcb = S.find_pcb(sword, cx, zm, side)
    band = poly.difference(poly.buffer(-S.CH_R)).intersection(sbox(-10, -10, 900, S.STRIP_END))
    voids = S.prism(band, zm - S.CH_Z / 2, zm + S.CH_Z / 2)
    voids += S.bar_y(cx, zm, 113.0, S.CENTER_ROD_END, S.ROD_D)
    for sg in (1, -1):
        p = [(cx + sg * o, y, zm) for y, o in side]
        voids += mf.Manifold.batch_boolean(
            [mf.Manifold.batch_hull([mf.Manifold.sphere(S.ROD_D / 2, 24).translate(tuple(map(float, q)))
                                     for q in (a, b)]) for a, b in zip(p[:-1], p[1:])], mf.OpType.Add)
    voids += mf.Manifold.cube((36, 46, 16.5)).translate((pcb[0], pcb[1], zm - 4.5))
    cells = S.find_cells(sword, cx, zm, side, pcb, poly)
    for x0, y0 in cells:
        voids += mf.Manifold.cube((S.CELL_W, S.CELL_L, S.CELL_H)).translate((x0, y0, zm - S.CELL_H / 2))
    recess, lid, insert, *_ = S.battery_lid(sword, zm, cells)            # a tampa não conta como estrutura
    voids += recess + insert + S.service_space(cells, pcb, zm)
    full = sword + S.bridge_solid(cx, zm) - voids
    return S.to_trimesh(full), cx, zm, side, cells, (lid.volume(), *S.lid_footprint(cells)[2:])


def corte(mesh, y, cx, zm):
    """Geometria (x, z) do corte, centrada no eixo e no plano de colagem."""
    s = mesh.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0])
    out = Polygon()
    if s is None:
        return out
    loops = [Polygon(np.c_[d[:, 0] - cx, d[:, 2] - zm]).buffer(0) for d in s.discrete if len(d) > 3]
    for p in sorted((g for q in loops for g in getattr(q, "geoms", [q]) if g.area > 0.5), key=lambda g: -g.area):
        out = out.symmetric_difference(p)
    return out


def inercia(geom):
    """Integral de z^2 dA (mm4)."""
    total = 0.0
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty or g.geom_type != "Polygon":
            continue
        g = orient(g, 1.0)
        for ring in [g.exterior, *g.interiors]:
            c = np.asarray(ring.coords)
            x, z = c[:, 0], c[:, 1]
            cross = x[:-1] * z[1:] - x[1:] * z[:-1]
            total += ((z[:-1] ** 2 + z[:-1] * z[1:] + z[1:] ** 2) * cross).sum() / 12
    return abs(total)


def fatias():
    """Cortes, massa do PETG por fatia e massa do que não é PETG (também usado por fea.py)."""
    mesh, cx, zm, side, cells, (v_tampa, ya, yb) = modelo()
    ys = np.arange(DY / 2, S.LENGTH, DY)
    cortes = [corte(mesh, y, cx, zm) for y in ys]
    area = np.array([c.area for c in cortes])
    perimetro = np.array([c.length + 2 * c.intersection(LineString([(-400, 0), (400, 0)])).length for c in cortes])

    def preenchimento(f, zonas):
        out = np.full_like(ys, f)
        for a, b in zonas:
            out[(ys >= a) & (ys <= b)] = 1.0
        return out

    def massa_petg(t, f):
        casca = np.minimum(perimetro * t, area)
        return RHO_PETG * (casca + (area - casca) * f) * DY * 1e-9          # kg por fatia

    # ---------------------------------------------------------------- peças que não são PETG
    reto = (ys >= 113) & (ys <= S.CENTER_ROD_END)
    lateral = (ys >= side[0, 0]) & (ys <= side[-1, 0])
    aco = ACO_KG_M * DY / 1000 * (reto + 2.0 * lateral)
    fita = 0.05 * DY / 1000 * 2 * (ys <= S.STRIP_END)
    celulas = sum(0.047 * DY / S.CELL_L * ((ys >= y0) & (ys < y0 + S.CELL_L)) for _, y0 in cells)
    celulas *= 2 * 0.047 / celulas.sum()                                  # 47 g cada
    miudos = np.zeros_like(ys)
    miudos[int(1045 / DY)] = 0.08                                          # placa e fios
    faces = np.array([c.intersection(LineString([(-400, 0), (400, 0)])).length for c in cortes]) * DY  # mm2
    cola = (faces * 0.2 + 40 * DY / 10 * (reto + 2.0 * lateral)) * 1150e-9    # filme de 0,2 mm + canais
    tampa = (ys >= ya) & (ys <= yb)
    tampa = v_tampa * RHO_PETG * 1e-9 * tampa / tampa.sum()
    extras = aco + fita + celulas + miudos + cola + tampa
    return SimpleNamespace(cx=cx, zm=zm, side=side, cells=cells, ys=ys, cortes=cortes, extras=extras, aco=aco, cola=cola,
                           celulas=celulas, fita=fita, miudos=miudos, reto=reto, lateral=lateral,
                           preenchimento=preenchimento, massa_petg=massa_petg)


def main():
    d = fatias()
    cx, zm, ys, cortes, extras, reto, lateral = d.cx, d.zm, d.ys, d.cortes, d.extras, d.reto, d.lateral
    aco, cola, celulas, fita, miudos = d.aco, d.cola, d.celulas, d.fita, d.miudos
    preenchimento, massa_petg = d.preenchimento, d.massa_petg
    print("fora o PETG (kg): aço %.2f, epóxi %.2f, células %.2f, fita %.2f, placa e fios %.2f" %
          (aco.sum(), cola.sum(), celulas.sum(), fita.sum(), miudos.sum()))

    print(f"\n{'impressão':28s} {'PETG kg':>8s} {'total kg':>9s} {'centro de massa':>16s}")
    for nome, t, f, zonas in IMPRESSAO:
        f = preenchimento(f, zonas)
        total = massa_petg(t, f) + extras
        print(f"{nome:28s} {massa_petg(t, f).sum():8.2f} {total.sum():9.2f} "
              f"{(total * ys).sum() / total.sum() / 10:13.0f} cm")

    # ---------------------------------------------------------------- viga: flexão de chapa
    guarda = sbox(-70, -40, 70, 40)
    fig, ax = plt.subplots(3, 1, figsize=(16, 10), sharex=True)
    ei_aco = E_ACO * np.pi * D_ACO ** 4 / 64
    for nome, t, f, zonas in IMPRESSAO:
        f = preenchimento(f, zonas)
        massa = massa_petg(t, f) + extras
        ei = np.zeros_like(ys)
        c_max = np.zeros_like(ys)
        for i, (y, sec) in enumerate(zip(ys, cortes)):
            if y > MAO:
                continue
            if 1180 <= y <= 1420:                       # anel e pontas da guarda não contam como caminho de carga
                sec = sec.intersection(guarda)
            if sec.is_empty:
                continue
            dentro = sec.buffer(-t)
            i_total = inercia(sec)
            i_ef = i_total - (1 - f[i]) * inercia(dentro)
            ei[i] = E_PETG * i_ef * 1e-12 + ei_aco * (reto[i] + 2.0 * lateral[i])
            c_max[i] = max(abs(sec.bounds[1]), abs(sec.bounds[3])) / 1000
        frente = ys <= MAO
        m_est = np.array([9.81 * (massa[ys < y] * (y - ys[ys < y])).sum() / 1000 for y in ys]) * frente
        ok = frente & (ei > 0)
        sig = np.where(ok, m_est * c_max * E_PETG / np.where(ei > 0, ei, 1), 0)
        flecha = (m_est[ok] / ei[ok] * (ys[ok] / 1000) * DY / 1000).sum() * 1000
        janela = (ys > 150) & ok                        # os primeiros 15 cm quase não têm carga
        pior = np.argmax(np.where(janela, sig, 0))
        aco_tensao = np.where(ok & (lateral | reto), m_est * D_ACO / 2 * E_ACO / np.where(ei > 0, ei, 1), 0)
        total = massa.sum()
        com = (massa * ys).sum() / total
        print(f"\n== {nome}  ({total:.1f} kg)")
        print(f"  na horizontal, segurando a {MAO / 10:.0f} cm: momento na mão {m_est[frente][-1]:.1f} Nm, "
              f"ponta cede {flecha:.0f} mm")
        print(f"  duas mãos a 20 cm: mão da frente {total * (MAO + 200 - com) / 200:.0f} kgf, "
              f"de trás {total * (MAO - com) / 200:.0f} kgf")
        print(f"  pior ponto do PETG: {sig[pior] / 1e6:.1f} MPa a {ys[pior] / 10:.0f} cm, "
              f"folga {FORCA_PETG / sig[pior]:.0f}x parado, {FORCA_PETG / sig[pior] / 3:.1f}x com tranco (3x)")
        for rotulo, a, b in (("guarda (ponte)", 1190, 1225), ("punho", 1390, MAO)):
            zona = (ys >= a) & (ys <= b) & ok
            v = sig[zona].max()
            print(f"  {rotulo:15s} {v / 1e6:5.1f} MPa, folga {FORCA_PETG / v:.0f}x parado")
        batida = m_est + 49.0 * np.minimum(ys, MAO) / 1000 * frente
        sig_b = np.where(ok, batida * c_max * E_PETG / np.where(ei > 0, ei, 1), 0)
        k = np.argmax(np.where(janela, sig_b, 0))
        print(f"  esbarrão de 5 kgf na ponta: {sig_b[k] / 1e6:.0f} MPa a {ys[k] / 10:.0f} cm, "
              f"folga {FORCA_PETG / sig_b[k]:.1f}x; aço {aco_tensao.max() / 1e6:.0f} MPa parado")
        cm = ys / 10
        ax[0].plot(cm, massa / DY * 10, label=f"{nome} ({total:.1f} kg)")
        ax[1].plot(cm[frente], m_est[frente])
        ax[2].plot(cm[janela], sig[janela] / 1e6)
    for a, titulo in zip(ax, ("massa por cm (kg)", "momento parado na horizontal (Nm)", "tensão no PETG (MPa)")):
        a.set_title(titulo)
        a.grid(alpha=0.3)
        a.axvspan(119, 122.4, color="red", alpha=0.15)
        a.axvline(MAO / 10, color="gray", ls="--")
    ax[0].legend()
    ax[2].set_xlabel("cm a partir da ponta (vermelho: ponte; tracejado: mão da frente)")
    plt.tight_layout()
    plt.savefig(S.HERE / "estimativa.png", dpi=90)


if __name__ == "__main__":
    main()
