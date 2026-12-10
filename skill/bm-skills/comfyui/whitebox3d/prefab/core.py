# -*- coding: utf-8 -*-
"""prefab.core — 纯 Python 几何内核（不依赖 Blender / trimesh，可离线测试）

约定
- 单位：米；坐标：Blender 习惯 **Z-up**，Y 为朝向（-Y 为"面向观众"），右手系
- 每个 prefab = 由若干 part 组成；part 带材质槽名（白模只用灰/角色四色）
- 输出：Wavefront OBJ（+ .mtl），可直接被 Blender 导入
- 所有构建函数返回 Mesh，参数缺省值一律标 basis="placeholder"（见 registry.json）

为什么不用 Blender API 直接建：这样几何可在无 Blender 的环境里单元测试、
可在 CI 里比对 bbox/面数/剪影，也便于 agent 批量生成。
"""
from __future__ import annotations
import math, json
from dataclasses import dataclass, field
from typing import Sequence

Vec3 = tuple[float, float, float]


# ---------------------------------------------------------------- Mesh
@dataclass
class Part:
    name: str
    verts: list[Vec3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)
    material: str = "whitebox_gray"


@dataclass
class Mesh:
    parts: list[Part] = field(default_factory=list)

    # ---- 组装
    def add(self, part: Part) -> "Mesh":
        self.parts.append(part)
        return self

    def merged(self) -> Part:
        verts: list[Vec3] = []
        faces: list[tuple[int, ...]] = []
        for p in self.parts:
            off = len(verts)
            verts.extend(p.verts)
            faces.extend(tuple(i + off for i in f) for f in p.faces)
        return Part("merged", verts, faces)

    # ---- 变换（就地）
    def translate(self, t: Vec3) -> "Mesh":
        tx, ty, tz = t
        for p in self.parts:
            p.verts = [(x + tx, y + ty, z + tz) for x, y, z in p.verts]
        return self

    def rotate_z(self, deg: float, pivot: Vec3 = (0, 0, 0)) -> "Mesh":
        a = math.radians(deg); ca, sa = math.cos(a), math.sin(a)
        px, py, _ = pivot
        for p in self.parts:
            out = []
            for x, y, z in p.verts:
                dx, dy = x - px, y - py
                out.append((px + dx * ca - dy * sa, py + dx * sa + dy * ca, z))
            p.verts = out
        return self

    def scale(self, s: Vec3) -> "Mesh":
        sx, sy, sz = s
        for p in self.parts:
            p.verts = [(x * sx, y * sy, z * sz) for x, y, z in p.verts]
        return self

    # ---- 度量
    def bbox(self) -> dict:
        m = self.merged()
        xs = [v[0] for v in m.verts]; ys = [v[1] for v in m.verts]; zs = [v[2] for v in m.verts]
        return {"min": [min(xs), min(ys), min(zs)], "max": [max(xs), max(ys), max(zs)],
                "size": [max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)]}

    def stats(self) -> dict:
        m = self.merged()
        nv, nf = len(m.verts), len(m.faces)
        # 边流形检查：每条无向边被 2 个面共享 → 水密（凸体组合通常满足）
        from collections import Counter
        ec = Counter()
        for f in m.faces:
            for i in range(len(f)):
                a, b = f[i], f[(i + 1) % len(f)]
                ec[(min(a, b), max(a, b))] += 1
        bad = sum(1 for v in ec.values() if v != 2)
        return {"parts": len(self.parts), "verts": nv, "faces": nf,
                "edges": len(ec), "non_manifold_edges": bad,
                "watertight": bad == 0}


# ---------------------------------------------------------------- 基元
def box(sx: float, sy: float, sz: float, name: str = "box", material: str = "whitebox_gray",
        anchor: str = "bottom_center") -> Part:
    """轴对齐长方体。anchor=bottom_center 时底面中心在原点。"""
    cx, cy, cz = sx / 2, sy / 2, sz / 2
    z0 = 0.0 if anchor == "bottom_center" else -cz
    v = [(-cx, -cy, z0), (cx, -cy, z0), (cx, cy, z0), (-cx, cy, z0),
         (-cx, -cy, z0 + sz), (cx, -cy, z0 + sz), (cx, cy, z0 + sz), (-cx, cy, z0 + sz)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return Part(name, v, f, material)


def cylinder(radius: float, height: float, segments: int = 24, name: str = "cyl",
             material: str = "whitebox_gray") -> Part:
    """Z 轴圆柱，底面在 z=0。"""
    v = []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        v.append((radius * math.cos(a), radius * math.sin(a), 0.0))
    for i in range(segments):
        a = 2 * math.pi * i / segments
        v.append((radius * math.cos(a), radius * math.sin(a), height))
    f: list[tuple[int, ...]] = [tuple(range(segments - 1, -1, -1))]
    f.append(tuple(range(segments, 2 * segments)))
    for i in range(segments):
        j = (i + 1) % segments
        f.append((i, j, j + segments, i + segments))
    return Part(name, v, f, material)


def prism(profile: Sequence[tuple[float, float]], depth: float, name: str = "prism",
          material: str = "whitebox_gray") -> Part:
    """XY 平面多边形沿 Z 挤出 depth，底面在 z=0。profile 需为凸/简单多边形（逆时针）。"""
    n = len(profile)
    v = [(x, y, 0.0) for x, y in profile] + [(x, y, depth) for x, y in profile]
    f: list[tuple[int, ...]] = [tuple(range(n - 1, -1, -1)), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, j + n, i + n))
    return Part(name, v, f, material)


# ---------------------------------------------------------------- 输出
MTL_GRAY = """newmtl whitebox_gray
Kd 0.75 0.75 0.75
Ka 0.0 0.0 0.0
Ks 0.0 0.0 0.0
d 1.0
illum 1
"""

def write_obj(mesh: Mesh, obj_path: str, mtl_name: str = None) -> str:
    mtl_name = mtl_name or (obj_path.rsplit(".", 1)[0] + ".mtl")
    v_off = 1
    lines = [f"# prefab build — Z-up, unit=meter", f"mtllib {mtl_name.split(chr(92))[-1].split('/')[-1]}"]
    for part in mesh.parts:
        lines.append(f"o {part.name}")
        lines.append(f"usemtl {part.material}")
        for x, y, z in part.verts:
            lines.append(f"v {x:.6f} {y:.6f} {z:.6f}")
        for f in part.faces:
            idx = " ".join(str(v_off + i) for i in f)
            lines.append(f"f {idx}")
        v_off += len(part.verts)
    with open(obj_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(mtl_name, "w", encoding="utf-8") as fh:
        fh.write(MTL_GRAY)
    return obj_path


# ---------------------------------------------------------------- 剪影（自检用）
def silhouette_hull(mesh: Mesh, plane: str = "front") -> list[tuple[float, float]]:
    """把 mesh 顶点投影到 2D 并求凸包（白模自检用的近似剪影）。plane=front(XZ)|side(YZ)|top(XY)."""
    m = mesh.merged()
    if plane == "front":
        pts = [(x, z) for x, y, z in m.verts]
    elif plane == "side":
        pts = [(y, z) for x, y, z in m.verts]
    else:
        pts = [(x, y) for x, y, z in m.verts]
    return _convex_hull(pts)


def _convex_hull(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]
