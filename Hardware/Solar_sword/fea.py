"""FEA linear da Solar low poly (gmsh e CalculiX que vêm com o FreeCAD).

    python fea.py          (depois de lowpoly.py; mesmas dependências de solar_teste.py)

Espada deitada de chapa, segurada com as duas mãos. Passo 1: peso próprio. Passo 2: peso próprio
mais 5 kgf na ponta. As mãos entram como forças calculadas pela estática (a da frente para
cima, a de trás para baixo), sem engastar o punho; três nós presos só impedem o corpo de flutuar. Impressão "média + punho e ponte 100%" de estimativa.py: onde não é
maciço, o PETG entra como material equivalente (E e densidade reduzidos por faixa de 5 cm).
A tampa das baterias entra só como peso (o rebaixo não carrega).
Ficam de fora: rigidez do aço, canaletas, emendas, colagem, impacto e anisotropia.
Unidades: mm, N, MPa, t/mm3. Resultados em fea/ (abra fea/solar_fea.FCStd no FreeCAD).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
sys.dont_write_bytecode = True

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import trimesh
from matplotlib.collections import PolyCollection

import estimativa as E
import solar_teste as S

FREECAD = os.environ.get("FREECAD", r"C:\Program Files\FreeCAD 26.3") + r"\bin"
OUT = S.HERE / "fea"
MAOS = [(1430.0, 1470.0), (1630.0, 1670.0)]      # faixas apoiadas, mm da ponta
TRANCO_N = 49.0
CENARIO = "média + punho e ponte 100%"
RESISTENCIA = 40.0                                # MPa, PETG impresso no plano das camadas


def ambiente():
    """O gmsh do FreeCAD 26.3 pede libomp140.x86_64.dll, que não vem junto: usa a libomp dele."""
    extra = tempfile.mkdtemp(prefix="solar_fea_")
    shutil.copy(FREECAD + r"\libomp.dll", extra + r"\libomp140.x86_64.dll")
    return dict(os.environ, PATH=FREECAD + ";" + extra + ";" + os.environ["PATH"],
                OMP_NUM_THREADS=str(os.cpu_count()))


def malha(d, env):
    pcb_base = E.S.load()
    import manifold3d as mf
    base = mf.Manifold(mf.Mesh(vert_properties=np.asarray(pcb_base.vertices, np.float32),
                               tri_verts=np.asarray(pcb_base.faces, np.uint32)))
    pcb = S.find_pcb(base, d.cx, d.zm, d.side)
    # os bolsões das células se abrem no rebaixo da tampa e o túnel os liga ao da PCB:
    # tudo sai da casca por booleana
    rebaixo = S.battery_lid(base, d.zm, d.cells)[0]
    aberto = mf.Manifold.batch_boolean(S.cell_boxes(d.cells, d.zm), mf.OpType.Add) + rebaixo + S.service_space(d.cells, pcb, d.zm)
    aberto += S.block(pcb[0], pcb[0] + 36, pcb[1], pcb[1] + 46, d.zm - 4.5, d.zm + 12)
    casca = trimesh.load(S.HERE / "solar_lowpoly.stl")
    casca = mf.Manifold(mf.Mesh(vert_properties=np.asarray(casca.vertices, np.float32),
                                tri_verts=np.asarray(casca.faces, np.uint32)))
    casca = S.to_trimesh((casca - aberto.refine_to_length(8.0)).simplify(0.05))
    casca.merge_vertices()
    caixas = []                                  # nenhum vazio fechado dentro da peça
    geo = ['Merge "casca.stl";']
    for i, (size, origin) in enumerate(caixas):
        box = trimesh.creation.box(extents=size)
        box.apply_translation(np.array(origin) + np.array(size) / 2)
        box = box.subdivide_to_size(8.0)
        box.invert()
        box.export(OUT / f"bolso{i}.stl")
        geo.append(f'Merge "bolso{i}.stl";')
    n = len(caixas) + 1
    geo += [f"Surface Loop({i}) = {{{i}}};" for i in range(1, n + 1)]
    geo += [f"Volume(1) = {{{','.join(map(str, range(1, n + 1)))}}};", 'Physical Volume("v") = {1};',
            "Mesh.ElementOrder = 2;", "Mesh.SecondOrderLinear = 1;", "Mesh.OptimizeNetgen = 1;"]
    (OUT / "solar.geo").write_text("\n".join(geo))
    gerar_volume(env, casca)
    linhas = (OUT / "solar.msh").read_text().split("\n")
    a = linhas.index("$Nodes")
    nn = int(linhas[a + 1])
    dados = np.array([ln.split() for ln in linhas[a + 2:a + 2 + nn]], float)
    nos = np.zeros((int(dados[:, 0].max()) + 1, 3))
    nos[dados[:, 0].astype(int)] = dados[:, 1:]
    a = linhas.index("$Elements")
    elems = []
    for ln in linhas[a + 2:a + 2 + int(linhas[a + 1])]:
        v = ln.split()
        if v[1] == "11":                                     # tetraedro de 10 nós
            elems.append(v[3 + int(v[2]):])
    elems = np.array(elems, int)[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]   # ordem do CalculiX
    return nos, elems


def gerar_volume(env, casca):
    """Roda o gmsh. Onde a redução dobrou um triângulo sobre outro, alisa o ponto acusado e repete."""
    consertos = []
    for _ in range(40):
        casca.export(OUT / "casca.stl")
        r = subprocess.run([FREECAD + r"\gmsh.exe", "solar.geo", "-3", "-format", "msh2", "-o", "solar.msh"],
                           cwd=OUT, env=env, capture_output=True, text=True)
        if r.returncode == 0:
            break
        pontos = re.findall(r"\(([-\d.]+),\s*([-\d.]+),\s*([-\d.]+)\)", r.stdout + r.stderr)
        if not pontos:
            raise RuntimeError((r.stdout + r.stderr)[-1500:])
        ponto = np.array(pontos[-1], float)
        raio = 4.0 + 2.0 * sum(np.linalg.norm(ponto - q) < 8 for q in consertos)
        consertos.append(ponto)
        v = casca.vertices.copy()
        for _ in range(3):
            for i in np.nonzero(np.linalg.norm(v - ponto, axis=1) < raio)[0]:
                v[i] = v[casca.vertex_neighbors[i]].mean(0)
        casca.vertices = v
    else:
        raise RuntimeError("o gmsh não aceitou a casca depois de 40 consertos")
    print(f"casca alisada em {len(consertos)} pontos:", [np.round(q).astype(int).tolist() for q in consertos])


def materiais(d, nos, elems):
    """Faixa de cada elemento, com E e densidade equivalentes à impressão escolhida."""
    nome, t, f, zonas = next(c for c in E.IMPRESSAO if c[0] == CENARIO)
    f = d.preenchimento(f, zonas)
    massa = d.massa_petg(t, f) + d.extras                              # kg por fatia de 1 cm
    i_tot = np.array([E.inercia(c) for c in d.cortes])
    i_ef = np.array([E.inercia(c) - (1 - f[k]) * E.inercia(c.buffer(-t)) for k, c in enumerate(d.cortes)])

    p = nos[elems[:, :4]]
    vol = np.abs(np.linalg.det(p[:, 1:] - p[:, :1])) / 6
    y = p[:, :, 1].mean(1)
    cortes = sorted({*range(0, 1900, 50), 1900, *[v for z in zonas for v in z]})
    faixa = np.clip(np.searchsorted(cortes, y, side="right") - 1, 0, len(cortes) - 2)
    fatia = np.clip(np.searchsorted(cortes, d.ys, side="right") - 1, 0, len(cortes) - 2)
    razao, rho = np.ones(len(cortes) - 1), np.zeros(len(cortes) - 1)
    for b in range(len(cortes) - 1):
        s = fatia == b
        if i_tot[s].sum() > 0:
            razao[b] = i_ef[s].sum() / i_tot[s].sum()
        v = vol[faixa == b].sum()
        rho[b] = massa[s].sum() * 1e-3 / v if v else 0                  # t/mm3
    return faixa, razao, rho, np.array(cortes), massa.sum()


def contorno(elems):
    """Faces externas (nós dos cantos e do meio)."""
    modelo = [(0, 2, 1, 6, 5, 4), (0, 1, 3, 4, 8, 7), (1, 2, 3, 5, 9, 8), (2, 0, 3, 6, 7, 9)]
    faces = np.concatenate([elems[:, list(m)] for m in modelo])
    _, inv, cont = np.unique(np.sort(faces[:, :3], 1), axis=0, return_inverse=True, return_counts=True)
    return faces[cont[inv.ravel()] == 1]


def lista(ids):
    return "\n".join(",".join(map(str, ids[i:i + 12])) for i in range(0, len(ids), 12))


def resolver(nos, elems, faixa, razao, rho, env):
    usados = np.unique(elems)
    superficie = np.unique(contorno(elems))
    y = nos[:, 1]
    punho = superficie[np.abs(nos[superficie, 0] - 270.5) < 40]          # as pontas da guarda passam por y=1435
    frente = punho[(y[punho] >= MAOS[0][0]) & (y[punho] <= MAOS[0][1])]
    tras = punho[(y[punho] >= MAOS[1][0]) & (y[punho] <= MAOS[1][1])]
    ponta = superficie[y[superficie] < y[superficie].min() + 40]
    # peso e centro de massa do próprio modelo, para as forças das mãos fecharem o equilíbrio
    p = nos[elems[:, :4]]
    massa = np.abs(np.linalg.det(p[:, 1:] - p[:, :1])) / 6 * rho[faixa]
    peso, ycm = massa.sum() * 9810.0, (massa * p[:, :, 1].mean(1)).sum() / massa.sum()
    yf, yt, yp = y[frente].mean(), y[tras].mean(), y[ponta].mean()
    maos = []
    for carga in (0.0, TRANCO_N):
        total = peso + carga
        centro = (peso * ycm + carga * yp) / total
        f_frente = total * (yt - centro) / (yt - yf)
        maos.append((f_frente, total - f_frente))
    preso1 = frente[np.argmin(nos[frente, 0])]
    preso2 = tras[np.argmin(nos[tras, 0])]
    preso3 = frente[np.argmax(nos[frente, 0])]
    with open(OUT / "solar.inp", "w") as f:
        f.write("*NODE, NSET=NALL\n")
        f.writelines(f"{i},{nos[i, 0]:.4f},{nos[i, 1]:.4f},{nos[i, 2]:.4f}\n" for i in usados)
        for b in np.unique(faixa):
            f.write(f"*ELEMENT, TYPE=C3D10, ELSET=B{b}\n")
            f.writelines(f"{k + 1}," + ",".join(map(str, elems[k])) + "\n" for k in np.nonzero(faixa == b)[0])
        f.write("*ELSET, ELSET=EALL\n" + lista([f"B{b}" for b in np.unique(faixa)]) + "\n")
        for b in np.unique(faixa):
            f.write(f"*MATERIAL, NAME=M{b}\n*ELASTIC\n{E.E_PETG / 1e6 * razao[b]:.1f},0.38\n"
                    f"*DENSITY\n{rho[b]:.5e}\n*SOLID SECTION, ELSET=B{b}, MATERIAL=M{b}\n")
        f.write(f"*NSET, NSET=APOIOS\n{preso1},{preso2},{preso3}\n")
        f.write(f"*BOUNDARY\n{preso1},1,3\n{preso2},1,1\n{preso2},3,3\n{preso3},3,3\n")
        for passo, carga in enumerate((0.0, TRANCO_N)):
            f.write("*STEP\n*STATIC\n*DLOAD\nEALL,GRAV,9810.,0.,0.,-1.\n*CLOAD, OP=NEW\n")
            for nset, forca in ((frente, maos[passo][0]), (tras, maos[passo][1]), (ponta, -carga)):
                f.writelines(f"{i},3,{forca / len(nset):.6f}\n" for i in nset)
            f.write("*NODE FILE\nU\n*EL FILE\nS\n*NODE PRINT, NSET=APOIOS, TOTALS=ONLY\nRF\n*END STEP\n")
    r = subprocess.run([FREECAD + r"\ccx.exe", "-i", "solar"], cwd=OUT, env=env, capture_output=True, text=True)
    (OUT / "ccx.log").write_text(r.stdout + r.stderr)
    if r.returncode or "*ERROR" in r.stdout:
        raise RuntimeError("CalculiX falhou, veja fea/ccx.log")
    return superficie, maos


def ler_frd(n):
    """U e tensões (sxx, syy, szz, sxy, syz, szx) de cada passo."""
    blocos = {"DISP": [], "STRESS": []}
    atual = None
    with open(OUT / "solar.frd") as f:
        for ln in f:
            if ln.startswith(" -4"):
                nome = ln.split()[1]
                atual = None
                if nome in blocos:
                    atual = np.full((n, 3 if nome == "DISP" else 6), np.nan)
                    blocos[nome].append(atual)
            elif ln.startswith(" -1") and atual is not None:
                atual[int(ln[3:13])] = [float(ln[13 + 12 * i:25 + 12 * i]) for i in range(atual.shape[1])]
            elif ln.startswith(" -3"):
                atual = None
    return blocos["DISP"], blocos["STRESS"]


def residuo():
    """Força vertical (N) que sobrou nos nós presos; deve ser ~0."""
    linhas = [ln.strip() for ln in open(OUT / "solar.dat") if ln.strip()]
    return [float(linhas[i + 1].split()[2]) for i, ln in enumerate(linhas) if ln.startswith("total force")]


def mises(s):
    sx, sy, sz, xy, yz, zx = s.T
    return np.sqrt(0.5 * ((sx - sy) ** 2 + (sy - sz) ** 2 + (sz - sx) ** 2) + 3 * (xy ** 2 + yz ** 2 + zx ** 2))


def deformacao_bolsao(nos, u, caixa):
    """Quanto o bolsão de uma célula deforma (mm): arqueamento do fundo, comprimento e altura."""
    (x0, y0, z0), (x1, y1, z1) = caixa
    x, y, z = nos.T
    dentro = (x > x0 - 0.2) & (x < x1 + 0.2) & (y > y0 - 0.2) & (y < y1 + 0.2)
    fundo, teto = dentro & (np.abs(z - z0) < 0.2), dentro & (np.abs(z - z1) < 0.2)
    plano = np.c_[np.ones(fundo.sum()), x[fundo], y[fundo]]
    resto = u[fundo, 2] - plano @ np.linalg.lstsq(plano, u[fundo, 2], rcond=None)[0]
    comprimento = max(abs(u[face & (np.abs(y - y1) < 0.2), 1].mean() - u[face & (np.abs(y - y0) < 0.2), 1].mean())
                      for face in (fundo, teto))
    return np.ptp(resto), comprimento, abs(u[teto, 2].mean() - u[fundo, 2].mean())


def figura(nos, elems, sup, campos, disp):
    faces = contorno(elems)[:, :3]
    p = nos[faces]
    cima = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2] > 0
    faces, p = faces[cima], p[cima]
    ordem = np.argsort(p[:, :, 2].mean(1))
    fig = plt.figure(figsize=(18, 14))
    g = fig.add_gridspec(3, 1, height_ratios=[1, 1.5, 0.8])
    limites = [((0, 1900), (0, 545), "von Mises no PETG com peso próprio (MPa), vista de cima"),
               ((950, 1700), (100, 440), "Guarda e punho com 5 kgf na ponta (MPa)")]
    for linha, (campo, (xl, yl, titulo)) in enumerate(zip(campos, limites)):
        ax = fig.add_subplot(g[linha])
        cor = campo[faces[ordem]].mean(1)
        teto = np.nanpercentile(campo[sup], 99.5)
        pc = PolyCollection(p[ordem][:, :, [1, 0]], array=cor, cmap="turbo", edgecolors="face", linewidths=0.2)
        pc.set_clim(0, teto)
        ax.add_collection(pc)
        ax.set_xlim(*xl)
        ax.set_ylim(*yl)
        ax.set_aspect("equal")
        ax.set_title(titulo, fontsize=14)
        for a, b in MAOS:
            ax.axvspan(a, b, color="black", alpha=0.12)
        plt.colorbar(pc, ax=ax, extend="max", fraction=0.02)
    ax = fig.add_subplot(g[2])
    eixo = sup[np.abs(nos[sup, 0] - 270.5) < 25]
    for u, rotulo in zip(disp, ("peso próprio", "peso próprio + 5 kgf na ponta")):
        ax.plot(nos[eixo, 1], u[eixo, 2], ".", ms=2, label=rotulo)
    ax.set_xlim(0, 1900)
    ax.set_title("Deslocamento vertical ao longo do eixo (mm); faixas cinza: mãos", fontsize=14)
    ax.set_xlabel("mm a partir da ponta")
    ax.grid(alpha=0.3)
    ax.legend()
    for a, b in MAOS:
        ax.axvspan(a, b, color="black", alpha=0.12)
    plt.tight_layout()
    plt.savefig(S.HERE / "fea_resultado.png", dpi=90)


def main():
    OUT.mkdir(exist_ok=True)
    env = ambiente()
    d = E.fatias()
    nos, elems = malha(d, env)
    faixa, razao, rho, bordas, massa = materiais(d, nos, elems)
    print(f"malha: {len(elems)} tetraedros de 10 nós, {len(np.unique(elems))} nós; massa {massa:.2f} kg")
    sup, maos = resolver(nos, elems, faixa, razao, rho, env)
    print("sobra nos apoios (N):", [round(v, 2) for v in residuo()])
    disp, tensao = ler_frd(len(nos))
    y = nos[:, 1]
    # tensão na parede real: a tensão do material equivalente dividida pela razão de rigidez
    escala = razao[np.clip(np.searchsorted(bordas, y, side="right") - 1, 0, len(razao) - 1)]
    campos = [np.nan_to_num(mises(s) / escala) for s in tensao]
    perto_mao = np.zeros(len(nos), bool)
    for a, b in MAOS:
        perto_mao |= (y > a - 10) & (y < b + 10)
    zonas = (("lâmina", 60, 1185), ("ponte", 1185, 1240), ("guarda", 1240, 1390), ("punho", 1390, 1700))
    for passo, (nome, campo, u, rf) in enumerate(zip(("peso próprio", "com 5 kgf na ponta"), campos, disp, maos)):
        ponta = sup[y[sup] < y[sup].min() + 40]
        print(f"\n== {nome}: ponta desce {-u[ponta, 2].mean():.0f} mm; mão da frente {rf[0] / 9.81:+.1f} kgf, "
              f"de trás {rf[1] / 9.81:+.1f} kgf")
        for zona, a, b in zonas:
            s = sup[(y[sup] >= a) & (y[sup] < b) & ~perto_mao[sup]]
            k = s[np.argmax(campo[s])]
            tipico = np.percentile(campo[s], 99)
            print(f"  {zona:7s} p99 {tipico:5.1f} MPa (folga {RESISTENCIA / tipico:4.1f}x)   pico {campo[k]:5.1f} MPa "
                  f"em y={y[k] / 10:.0f} cm, x={nos[k, 0]:.0f}, z={nos[k, 2] - d.zm:+.0f}")
    for i, (x0, y0) in enumerate(d.cells):
        caixa = ((x0, y0, d.zm - S.CELL_H / 2), (x0 + S.CELL_W, y0 + S.CELL_L, d.zm + S.CELL_H / 2))
        flecha, comprimento, altura = deformacao_bolsao(nos, disp[1], caixa)
        print(f"bolsão {i + 1} com 5 kgf na ponta: arqueia {flecha:.2f} mm, comprimento muda {comprimento:.2f} mm")
    figura(nos, elems, sup, campos, disp)
    fc = OUT / "importar.py"
    fc.write_text("import FreeCAD\nimport ObjectsFem\nfrom feminout import importCcxFrdResults\n"
                  "doc = FreeCAD.newDocument('solar_fea')\n"
                  "FreeCAD.setActiveDocument(doc.Name)\n"
                  "analise = ObjectsFem.makeAnalysis(doc, 'Analise')\n"
                  f"importCcxFrdResults.importFrd(r'{OUT / 'solar.frd'}', analise, 'solar_')\n"
                  f"doc.recompute()\ndoc.saveAs(r'{OUT / 'solar_fea.FCStd'}')\n"
                  "print('OBJETOS', [o.Name for o in doc.Objects])\n")
    r = subprocess.run([FREECAD + r"\freecadcmd.exe", str(fc)], env=env, capture_output=True, text=True, timeout=900)
    print("\nFreeCAD:", next((ln for ln in r.stdout.splitlines() if "OBJETOS" in ln), (r.stdout + r.stderr)[-600:]))


if __name__ == "__main__":
    main()
