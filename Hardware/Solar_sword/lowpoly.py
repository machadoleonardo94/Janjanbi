"""Versão low poly da Solar para cálculo (roda no Blender).

    blender -b -P lowpoly.py

Lê solar_com_ponte.stl (gerado por solar_teste.py) e grava solar_lowpoly.stl: remalha em
voxels de 2,5 mm e reduz para 16 mil triângulos
(com 2 mm sobrava um triângulo cruzado na guarda, que o gmsh recusa).
Pontas vivas arredondam alguns milímetros.
"""
from pathlib import Path

import bmesh
import bpy

HERE = Path(__file__).parent
VOXEL, TRIANGULOS = 2.5, 16000

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.wm.stl_import(filepath=str(HERE / "solar_com_ponte.stl"))
obj = bpy.context.selected_objects[0]
bpy.context.view_layer.objects.active = obj


def apply(kind, **settings):
    mod = obj.modifiers.new(kind, kind)
    for key, value in settings.items():
        setattr(mod, key, value)
    bpy.ops.object.modifier_apply(modifier=mod.name)


apply("REMESH", mode="VOXEL", voxel_size=VOXEL)
apply("TRIANGULATE")
apply("DECIMATE", ratio=min(1.0, TRIANGULOS / len(obj.data.polygons)), use_collapse_triangulate=True)

# a redução deixa "aletas" de dois triângulos sem volume: fora com elas
bm = bmesh.new()
bm.from_mesh(obj.data)
vistos, restos = set(), []
for face in bm.faces:
    if face in vistos:
        continue
    parte, fila = [face], [face]
    vistos.add(face)
    while fila:
        for edge in fila.pop().edges:
            for viz in edge.link_faces:
                if viz not in vistos:
                    vistos.add(viz)
                    parte.append(viz)
                    fila.append(viz)
    if len(parte) < 20:
        restos += parte
bmesh.ops.delete(bm, geom=restos, context="FACES")
bm.to_mesh(obj.data)
bm.free()

bpy.ops.wm.stl_export(filepath=str(HERE / "solar_lowpoly.stl"), export_selected_objects=True)
print("triângulos:", len(obj.data.polygons))
