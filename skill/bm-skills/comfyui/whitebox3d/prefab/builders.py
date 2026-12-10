# -*- coding: utf-8 -*-
"""prefab.builders — 8 个参数化构件（首批）

设计纪律（来自 bm-skills `asset-dimension-catalog.md`）：
- 该目录**故意不提供"通用尺寸"**，所以每个参数都带 `basis`：
  - `placeholder` = 仅占位，**必须由项目实测覆盖**
  - `measured` = 由 scene JSON 传入且标记 measured（build_scene 会写进 manifest）
- 任何 `basis=placeholder` 的资产，manifest 标 `scale_unverified=true`，**不得用于米制结论**
- 白模：环境/道具纯灰；角色四色（本库不产出角色）

实现注意（踩过的坑）
- `Mesh.add()` 返回的是 **Mesh 本身**，所以 `m.add(box(...)).translate(loc)` 会把"已加入的所有件"一起平移。
- 一律用 `put(m, part, loc)`：先建独立 Mesh、平移、再仅把新 parts 拼进去。
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from .core import Mesh, Part, box, cylinder, prism

PLACEHOLDER = "placeholder（占位，须由实测覆盖）"

SCHEMAS: dict[str, dict] = {
    "wall": {"length_m": (3.0, "m", PLACEHOLDER), "height_m": (2.8, "m", PLACEHOLDER),
             "thickness_m": (0.12, "m", PLACEHOLDER)},
    "floor": {"length_m": (4.0, "m", PLACEHOLDER), "width_m": (3.0, "m", PLACEHOLDER),
              "thickness_m": (0.10, "m", PLACEHOLDER)},
    "door": {"clear_width_m": (0.90, "m", PLACEHOLDER),
             "clear_height_m": (2.00, "m", "门洞净高 2.00/2.032 仅作 assumed"),
             "wall_thickness_m": (0.12, "m", PLACEHOLDER), "frame_width_m": (0.06, "m", PLACEHOLDER),
             "leaf_thickness_m": (0.04, "m", PLACEHOLDER), "hinge": ("left", "L|R", "铰链侧，须逐镜观测"),
             "open_deg": (0.0, "deg", "开启角，须逐帧观测"), "double_leaf": (False, "bool", PLACEHOLDER)},
    "window": {"width_m": (1.20, "m", PLACEHOLDER), "height_m": (1.20, "m", PLACEHOLDER),
               "sill_m": (0.90, "m", PLACEHOLDER), "wall_thickness_m": (0.12, "m", PLACEHOLDER),
               "frame_width_m": (0.05, "m", PLACEHOLDER), "mullions_x": (1, "count", PLACEHOLDER),
               "mullions_y": (1, "count", PLACEHOLDER)},
    "column": {"diameter_m": (0.40, "m", PLACEHOLDER), "height_m": (2.80, "m", PLACEHOLDER),
               "style": ("cyl", "cyl|square", PLACEHOLDER), "base_h_m": (0.15, "m", PLACEHOLDER),
               "capital_h_m": (0.15, "m", PLACEHOLDER), "segments": (24, "count", "仅渲染平滑度")},
    "table": {"length_m": (1.60, "m", PLACEHOLDER), "width_m": (0.90, "m", PLACEHOLDER),
              "height_m": (0.75, "m", PLACEHOLDER), "top_thickness_m": (0.04, "m", PLACEHOLDER),
              "leg_size_m": (0.07, "m", PLACEHOLDER), "leg_inset_m": (0.08, "m", PLACEHOLDER)},
    "chair": {"seat_w_m": (0.45, "m", PLACEHOLDER), "seat_d_m": (0.45, "m", PLACEHOLDER),
              "seat_h_m": (0.45, "m", PLACEHOLDER), "leg_size_m": (0.04, "m", PLACEHOLDER),
              "back_h_m": (0.50, "m", PLACEHOLDER), "back_tilt_deg": (8.0, "deg", PLACEHOLDER),
              "armrest": (False, "bool", PLACEHOLDER)},
    "piano": {"length_m": (1.90, "m", PLACEHOLDER), "width_m": (1.50, "m", PLACEHOLDER),
              "height_m": (0.95, "m", PLACEHOLDER), "lid_open_deg": (0.0, "deg", "开盖角，须逐帧观测"),
              "keyboard_d_m": (0.30, "m", PLACEHOLDER), "keyboard_h_m": (0.72, "m", PLACEHOLDER),
              "leg_diameter_m": (0.08, "m", PLACEHOLDER), "bench": (True, "bool", PLACEHOLDER)},
}


@dataclass
class BuildResult:
    mesh: Mesh
    params: dict
    warnings: list[str]


def put(m: Mesh, part: Part, loc=(0.0, 0.0, 0.0), rotz: float = 0.0) -> Mesh:
    """把单个 part 平移/绕 Z 旋转后**只把新 part** 并入 m（避免误平移已加入的件）。"""
    sub = Mesh().add(part)
    if rotz:
        sub.rotate_z(rotz)
    if any(loc):
        sub.translate(tuple(loc))
    m.parts.extend(sub.parts)
    return m


def _rotate_y(mesh: Mesh, deg: float, pivot) -> Mesh:
    a = math.radians(deg); ca, sa = math.cos(a), math.sin(a)
    px, _, pz = pivot
    for p in mesh.parts:
        out = []
        for x, y, z in p.verts:
            dx, dz = x - px, z - pz
            out.append((px + dx * ca + dz * sa, y, pz - dx * sa + dz * ca))
        p.verts = out
    return mesh


# ------------------------------------------------------------------ builders
def build_wall(p: dict) -> BuildResult:
    return BuildResult(Mesh().add(box(p["length_m"], p["thickness_m"], p["height_m"], "wall")), p, [])


def build_floor(p: dict) -> BuildResult:
    return BuildResult(Mesh().add(box(p["length_m"], p["width_m"], p["thickness_m"], "floor")), p, [])


def build_door(p: dict) -> BuildResult:
    w, h, wt = p["clear_width_m"], p["clear_height_m"], p["wall_thickness_m"]
    fw, lt = p["frame_width_m"], p["leaf_thickness_m"]
    m = Mesh()
    put(m, box(fw, wt, h, "frame_left"), (-(w / 2 + fw / 2), 0, 0))
    put(m, box(fw, wt, h, "frame_right"), (+(w / 2 + fw / 2), 0, 0))
    put(m, box(w + 2 * fw, wt, fw, "frame_head"), (0, 0, h))
    if p["double_leaf"]:
        leaf_w = w / 2
        for i, sgn in enumerate((-1, 1)):
            sub = Mesh().add(box(leaf_w, lt, h - 0.01, f"leaf_{i}"))
            sub.translate((sgn * (w / 4), 0, 0.005))
            sub.rotate_z(sgn * -p["open_deg"], (sgn * (w / 2), 0, 0))
            m.parts.extend(sub.parts)
    else:
        hinge_x = -w / 2 if p["hinge"] == "left" else w / 2
        sub = Mesh().add(box(w, lt, h - 0.01, "leaf"))
        sub.translate(((hinge_x + w / 2) if p["hinge"] == "left" else (hinge_x - w / 2), 0, 0.005))
        sub.rotate_z(-p["open_deg"] if p["hinge"] == "left" else p["open_deg"], (hinge_x, 0, 0))
        m.parts.extend(sub.parts)
        hx = (w / 2 - 0.06) if p["hinge"] == "left" else (-w / 2 + 0.06)
        knob = Mesh().add(cylinder(0.012, 0.12, 12, "handle"))
        knob.translate((hx, lt / 2 + 0.02, 1.0))
        m.parts.extend(knob.parts)
    return BuildResult(m, p, [])


def build_window(p: dict) -> BuildResult:
    w, h, sill, wt = p["width_m"], p["height_m"], p["sill_m"], p["wall_thickness_m"]
    fw = p["frame_width_m"]
    m = Mesh()
    put(m, box(w + 2 * fw, wt, fw, "frame_bottom"), (0, 0, sill))
    put(m, box(w + 2 * fw, wt, fw, "frame_top"), (0, 0, sill + h))
    put(m, box(fw, wt, h, "frame_left"), (-(w / 2 + fw / 2), 0, sill))
    put(m, box(fw, wt, h, "frame_right"), (+(w / 2 + fw / 2), 0, sill))
    mx, my = max(0, int(p["mullions_x"])), max(0, int(p["mullions_y"]))
    for i in range(mx):
        put(m, box(0.04, wt * 0.7, h, f"mullion_x{i}"), (-w / 2 + w * (i + 1) / (mx + 1), 0, sill))
    for j in range(my):
        put(m, box(w, wt * 0.7, 0.04, f"mullion_y{j}"), (0, 0, sill + h * (j + 1) / (my + 1)))
    return BuildResult(m, p, [])


def build_column(p: dict) -> BuildResult:
    d, h = p["diameter_m"], p["height_m"]
    bh, ch, seg = p["base_h_m"], p["capital_h_m"], int(p["segments"])
    m = Mesh()
    if p["style"] == "square":
        put(m, box(d * 1.2, d * 1.2, bh, "base"))
        put(m, box(d, d, h - bh - ch, "shaft"), (0, 0, bh))
        put(m, box(d * 1.2, d * 1.2, ch, "capital"), (0, 0, h - ch))
    else:
        put(m, cylinder(d * 0.62, bh, seg, "base"))
        put(m, cylinder(d / 2, h - bh - ch, seg, "shaft"), (0, 0, bh))
        put(m, cylinder(d * 0.62, ch, seg, "capital"), (0, 0, h - ch))
    return BuildResult(m, p, [])


def build_table(p: dict) -> BuildResult:
    L, W, H = p["length_m"], p["width_m"], p["height_m"]
    tt, leg, inset = p["top_thickness_m"], p["leg_size_m"], p["leg_inset_m"]
    m = Mesh()
    put(m, box(L, W, tt, "top"), (0, 0, H - tt))
    for i, sx in enumerate((-1, 1)):
        for j, sy in enumerate((-1, 1)):
            put(m, box(leg, leg, H - tt, f"leg_{i}{j}"),
                (sx * (L / 2 - inset - leg / 2), sy * (W / 2 - inset - leg / 2), 0))
    return BuildResult(m, p, [])


def build_chair(p: dict) -> BuildResult:
    w, d, sh = p["seat_w_m"], p["seat_d_m"], p["seat_h_m"]
    leg, bh, tilt = p["leg_size_m"], p["back_h_m"], p["back_tilt_deg"]
    m = Mesh()
    put(m, box(w, d, 0.04, "seat"), (0, 0, sh))
    for i, sx in enumerate((-1, 1)):
        for j, sy in enumerate((-1, 1)):
            put(m, box(leg, leg, sh, f"leg_{i}{j}"),
                (sx * (w / 2 - leg / 2 - 0.02), sy * (d / 2 - leg / 2 - 0.02), 0))
    back = Mesh().add(box(w, 0.03, bh, "back"))
    back.translate((0, d / 2 - 0.015, sh))
    _rotate_y(back, +tilt, (0, d / 2 - 0.015, sh))
    m.parts.extend(back.parts)
    if p["armrest"]:
        for i, sx in enumerate((-1, 1)):
            put(m, box(0.04, d * 0.8, 0.04, f"arm_{i}"), (sx * (w / 2 - 0.02), 0, sh + 0.20))
            put(m, box(0.03, 0.03, 0.20, f"arm_post_{i}"), (sx * (w / 2 - 0.02), d * 0.3, sh))
    return BuildResult(m, p, [])


def build_piano(p: dict) -> BuildResult:
    """三角钢琴近似：键盘块 + 琴体（多边形挤出）+ 三腿 + 可开盖 + 可选琴凳。"""
    L, W, H = p["length_m"], p["width_m"], p["height_m"]
    kd, kh = p["keyboard_d_m"], p["keyboard_h_m"]
    ld = p["leg_diameter_m"]
    m = Mesh()
    put(m, box(W * 0.92, kd, 0.10, "keyboard_block"), (0, -L / 2 + kd / 2, kh - 0.10))
    body_front_y = -L / 2 + kd
    body_back_y = +L / 2
    prof = [(-W / 2, body_front_y), (W / 2, body_front_y),
            (W / 2 * 0.92, body_back_y - L * 0.18), (0.0, body_back_y),
            (-W / 2 * 0.92, body_back_y - L * 0.18)]
    put(m, prism(prof, H - kh + 0.02, "body"), (0, 0, kh - 0.02))
    for i, (x, y) in enumerate(((-W * 0.32, body_front_y + 0.12), (W * 0.32, body_front_y + 0.12),
                                (0, body_back_y - 0.22))):
        put(m, cylinder(ld / 2, kh - 0.08, 16, f"leg_{i}"), (x, y, 0))
    lid = Mesh().add(box(W * 0.98, L * 0.95, 0.03, "lid"))
    lid.translate((0, L * 0.02, H))
    _rotate_y(lid, p["lid_open_deg"], (-W * 0.49, 0, H))
    m.parts.extend(lid.parts)
    if p["bench"]:
        put(m, box(0.75, 0.35, 0.05, "bench_seat"), (0, -L / 2 - 0.28, 0.46))
        for i, sx in enumerate((-1, 1)):
            for j, sy in enumerate((-1, 1)):
                put(m, box(0.04, 0.04, 0.46, f"bench_leg_{i}{j}"),
                    (sx * 0.30, -L / 2 - 0.28 + sy * 0.12, 0))
    return BuildResult(m, p, [])


BUILDERS = {"wall": build_wall, "floor": build_floor, "door": build_door, "window": build_window,
            "column": build_column, "table": build_table, "chair": build_chair, "piano": build_piano}


def defaults(prefab: str) -> dict:
    return {k: v[0] for k, v in SCHEMAS[prefab].items()}


def build(prefab: str, params: dict | None = None) -> BuildResult:
    params = params or {}
    unknown = set(params) - set(SCHEMAS[prefab])
    merged = {**defaults(prefab), **params}
    warns = [f"未知参数被忽略: {sorted(unknown)}"] if unknown else []
    return BUILDERS[prefab](merged)
