# -*- coding: utf-8 -*-
"""build_scene.py — 由 scene JSON 生成 OBJ + manifest（无 Blender 依赖）

scene JSON 格式
{
  "project": "ocean-piano-11",
  "project_type": "剧场",
  "units": "m",
  "assets": [
    {"id":"FL01","prefab":"floor","params":{"length_m":12,"width_m":8},
     "params_source":"measured","evidence":"关键帧 K000000 地面参照 3000x1200mm"},
    {"id":"DR01","prefab":"door","params":{"clear_width_m":0.92,"clear_height_m":2.03},
     "params_source":"measured"},
    {"id":"CH01","prefab":"chair","params":{},"params_source":"assumed",
     "transform":{"location":[1.2,0.5,0],"rotation_z_deg":90}}
  ]
}

规则
- `params_source` 必须显式：measured / assumed / relative_only
- assumed 或 relative_only → manifest 标 `scale_unverified=true`（不得用于米制结论）
- 缺 params 的键 → 用 SCHEMAS 默认值（basis=placeholder），并在 warnings 里列出
"""
from __future__ import annotations
import argparse, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1].parent))
from prefab.builders import SCHEMAS, build                     # noqa: E402
from prefab.core import write_obj, silhouette_hull             # noqa: E402

VALID_SOURCE = {"measured", "assumed", "relative_only"}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)

    scene = json.load(open(args.scene, encoding="utf-8"))
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)
    manifest = {"scene": scene.get("scene", os.path.basename(args.scene)),
                "project_type": scene.get("project_type", "unknown"),
                "units": scene.get("units", "m"),
                "prefab_version": "0.1.0",
                "assets": [], "warnings": [], "errors": []}

    for a in scene.get("assets", []):
        aid, pf = a.get("id"), a.get("prefab")
        if not isinstance(aid, str) or not aid or aid in (".", "..") or any(c in aid for c in "/\\\\:"):
            manifest["errors"].append("asset id must be a single filename component")
            continue
        if pf not in SCHEMAS:
            manifest["errors"].append(f"{aid}: 未知 prefab '{pf}'")
            continue
        src = a.get("params_source", "assumed")
        if src not in VALID_SOURCE:
            manifest["errors"].append(f"{aid}: params_source='{src}' 非法（须 measured/assumed/relative_only）")
            continue
        params = a.get("params") or {}
        missing = [k for k in params if k not in SCHEMAS[pf]]
        try:
            res = build(pf, params)
        except Exception as e:
            manifest["errors"].append(f"{aid}: build 失败 {type(e).__name__}: {e}")
            continue
        mesh = res.mesh
        tf = a.get("transform", {})
        if tf.get("rotation_z_deg"):
            mesh.rotate_z(float(tf["rotation_z_deg"]))
        if tf.get("location"):
            mesh.translate(tuple(tf["location"]))
        bbox = mesh.bbox(); stats = mesh.stats()
        obj_path = outdir / f"{aid}.obj"
        write_obj(mesh, str(obj_path))
        entry = {
            "id": aid, "prefab": pf, "params": res.params, "params_source": src,
            "evidence": a.get("evidence", ""),
            "scale_unverified": src != "measured",
            "defaults_used": sorted(set(res.params) - set(params)),
            "bbox_m": bbox, "stats": stats,
            "obj": str(obj_path.relative_to(outdir)),
            "silhouette_front": silhouette_hull(mesh, "front"),
            "transform": tf,
        }
        if missing:
            entry["ignored_params"] = missing; manifest["warnings"].append(f"{aid}: 忽略未知参数 {missing}")
        if entry["scale_unverified"]:
            manifest["warnings"].append(f"{aid}: scale_unverified（params_source={src}），不得用于米制结论")
        if not stats["watertight"]:
            manifest["warnings"].append(f"{aid}: 非水密（non_manifold_edges={stats['non_manifold_edges']}）")
        manifest["assets"].append(entry)

    manifest["summary"] = {
        "assets": len(manifest["assets"]),
        "unverified": sum(1 for x in manifest["assets"] if x["scale_unverified"]),
        "non_watertight": sum(1 for x in manifest["assets"] if not x["stats"]["watertight"]),
        "faces_total": sum(x["stats"]["faces"] for x in manifest["assets"]),
    }
    (outdir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(manifest["summary"], ensure_ascii=False))
    for w in manifest["warnings"]:
        print("WARN", w)
    for e in manifest["errors"]:
        print("ERR ", e)
    return 0 if not manifest["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
