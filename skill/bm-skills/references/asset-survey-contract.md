# AS v1 — Asset Survey + Per-Frame Projection Dataset

> **1.3.0 status: optional legacy JSON contract.** The default workflow is Markdown-first; this contract may still be used when a project explicitly requests its structured AS JSON format.

**For:** reusable whitebox video measurement datasets. Let `W`, `H`, `N`, and `K` be width, height, decoded frame count, and detected shot count from the supplied video; never copy these from an example. Any example dimensions or frame counts are illustrative only and are not schema defaults.
**Owner:** maintained as an optional, versioned schema reference.

> **权威层级（强制）**：本文件 AS-01…AS-30 是研究形成的数据建模建议/QA候选，不自动构成项目验收硬指标。验收硬依据只能来自项目随附并核验 SHA-256 的《白膜验收标准.pdf》《参数验收标准.xlsx》《视频交付自检规范.docx》《渲染与打包规范1020.docx》《镜头与空间匹配手册.docx》及适用的角色要求/色板/绑定文件；具体条款以 `references/spec-map.md` 对照原文页码/单元格记录为准。凡原件未明确要求的尺寸、误差、三角面数、采样间隔、覆盖率、置信度、网格/overlay数值，一律标为研究建议；只有项目批准人把它们写入签名项目 profile 后，才能作为该项目门槛。研究资料不得放宽、替代或覆盖原件。

**本文件数字分类**：下列 AS 表与后文中出现的阈值仅为研究方法/推荐值，除非对应到上述原件条款或批准 profile；`as_validate.py` 的结构校验不等于原件验收。建议在后续条款表为每项补 `basis=source_hard|approved_profile|research_only` 和原件定位/批准记录。
**Status:** contract. Rules AS-01 … AS-30. The shipped machine-checkable subset is enforced by `tools/as_validate.py`; remaining checks are manual or require separate tools. `meta.video.width/height/n_frames/shot_count` are measured from the exact source video; `shots[]` must contain exactly `shot_count` entries by semantic validation.

| File | Role in this package |
|---|---|
| `asset-survey-contract.md` | AS-01…AS-30 rules; distinguishes automatic checks from manual/research-only acceptance items |
| `../schemas/as-assets.schema.json` | JSON Schema for project metadata, shots, assets, anchors and omissions |
| `../schemas/as-frames.schema.json` | JSON Schema for per-frame projection records |
| `../schemas/as-profile.schema.json` | Optional, project-selected count/resource thresholds |
| `../tools/as_validate.py` | Shipped structural + semantic validator (`python tools/as_validate.py assets.json frames.json --video <source-video> [--profile project-profile.json]`) |
| `../../../tests/fixtures/as/` | Small illustrative fixture; not a measured production dataset |
| `asset-survey.md` | Measurement method and evidence limitations |

The 17-column CSV, checksum manifest, image segmentation/tracking pipeline and AC-01…AC-10 QA runner are **not shipped by this package**. Their rules below are proposed/manual acceptance requirements unless explicitly identified as implemented in `tools/as_validate.py`. The former 25–120 asset/5–60 omission/3–12 contact/40,000 record limits are one optional research profile, not universal rules; only apply limits explicitly present in a project profile JSON. A profile is bound to the exact source-video SHA-256; source-hard gates must cite `registry:<rule_id>` for an entry marked verified in `rule-source-registry.json`; project-specific gates require an approval record. A research-only threshold cannot be promoted to a block.

**Non-negotiable premise.** Simplification is allowed for *topology and detail*; it is never allowed for *position, size, or volume*. An omitted element must still appear in `omitted[]` with a reason. Section 1 fixes what may be merged; AS-05/AS-06 fix the metrology.

**Reading order for the downstream agent:** §1 (what exists) → §2/§3 (fields) → §7 (files, schema, CSV, acceptance) → §8 (QA). §4–§6 are the method rules for whoever runs the pass.

---


> **1.3.0 兼容说明：** 本 AS-01…AS-30 JSON 契约保留为历史/可选结构化导出。它包含 `dims_m` 等字段和旧 profile 门槛，不是当前默认测绘要求；新项目默认使用 `references/measurement-work-package.md` 与 Markdown-first 帧包，不要求绝对米制，不以本文件的所有旧数值作为 Q0 硬门。`tools/as_validate.py` 只验证此可选 JSON 形态，不验证场景视觉 5% 目标。

## Rule index

| # | § | One-line requirement |
|---|---|---|
| AS-01 | 1 | Four asset families ARCH/FIX/PROP/CHAR; class from closed enum; id `FAMILY-CODE-NNN` |
| AS-02 | 1 | Include only if ≥ 0.10 m in one axis **and** ≥ 5 frames with ≥ 40 px height, or ≥ 2 % occlusion, or a character contact |
| AS-03 | 1 | Everything visible but not modelled goes to `omitted[]`: one of 7 reasons, frame range, bbox |
| AS-04 | 1 | Define project-specific asset/omission/contact budgets in `--profile`; no universal count |
| AS-05 | 2 | `dims_m {w,h,d}` = local X, Z, Y; metres, 3 decimals; positive dimensions; precision comes from anchors/σ, not a global upper size bound |
| AS-06 | 2 | Volume/area always present for modelled assets, with method and σ%; box arithmetic within 1 %/2 % |
| AS-07 | 2 | `position_m` = centre of bottom face; Z-up; yaw ∈ [-180,180), 0 = local +X along world +X |
| AS-08 | 2 | Every metric asset names one `method` and one measured `reference_anchor_id`; tolerance follows anchor evidence and is not capped by a universal value |
| AS-09 | 2 | Per-axis σ ≤ max(25 % of dim, 10 mm); confidence 2 dp, bands at 0.80/0.60/0.50/0.35 |
| AS-10 | 2 | ≥ min(3,N) evidence frames, one `best_view` ≥ resolution-aware size floor, ascending, inside declared shot |
| AS-11 | 2 | `must_appear` ⇒ ≥ min(4,N) evidence frames + volume/pose; `must_not_appear` ⇒ `lod=OMIT_PROXY` |
| AS-12 | 2 | `material` + hex colour + `lod` from enums; tri budget 24 / 400 / 20 000 |
| AS-13 | 3 | One record per `(asset_id, frame1)`; `frame1 = source_index0 + 1`, 1…N |
| AS-14 | 3 | Sampling density is project policy; configure any record cap in `--profile` |
| AS-15 | 3 | `corners_px` 4 or 8 points inside W×H; bbox/hull area ratio 0.5–1.6 |
| AS-16 | 3 | `vis` 0–1 (2 dp), occlusion/contact enums, `residual_px` ≤ 8 unless flagged |
| AS-17 | 4 | SAM 2.1 box-prompt + propagate, object ids per asset, re-prompt ≤ 30 frames |
| AS-18 | 4 | CoTracker3 for identity/continuity only; never metric; re-anchor ≤ 24 frames |
| AS-19 | 4 | ID swap = 2 of 4 numeric signals; `swap_suspect` must be resolved or logged |
| AS-20 | 5 | Wall/floor area via ≥ 4-GCP homography, RMS ≤ 2 px, RANSAC 3 px, openings subtracted |
| AS-21 | 5 | Box volume V = w·h·d with RSS σ; σ_V/V ≤ 15 % boxes, ≤ 25 % irregular |
| AS-22 | 5 | Irregular props: mask ∩ depth, 2 %–98 % trim, 2 cm voxels, reject mask < 5 000 px² |
| AS-23 | 6 | 0.25 m ground grid, 1 m major, 2/4 px lines, 0.20 m labels, ≤ 5 % albedo change |
| AS-24 | 6 | 25 px review overlay, 1 px lines @ 30 %, 200 px labels, VP axes within 0.5° |
| AS-25 | 7 | Both docs validate against the 2020-12 schemas, `additionalProperties:false`, no NaN |
| AS-26 | 7 | CSV = exactly 17 columns in order, RFC 4180, `.` decimals, empty cell = unknown |
| AS-27 | 7 | `<scene>-as-v<M>.<kind>.json`; CSV twin derived; sha256 manifest per version |
| AS-28 | 7 | 10 acceptance checks AC-01…AC-10, all must pass before handoff |
| AS-29 | 8 | Up to 6 adaptive samples per shot + all flagged frames; rate follows actual K and shot ranges |
| AS-30 | 8 | Unknown = `null` + confidence/flags/notes; any unknown-rate or jitter limit is project-profile policy |

---

## 1. Asset taxonomy, include/omit

### AS-01 — Four families, closed class enum, prefixed ids
**Requirement.** Every element is exactly one of four families; `class` must come from the schema enum and `id` must start with the matching family token.

| Family | Token | Classes (closed list) |
|---|---|---|
| Architecture | `ARCH` | floor, wall, ceiling, column, beam, door_opening, door_frame, door_leaf, window, glass_partition, threshold, baseboard, ceiling_cove, corridor_junction |
| Fixtures | `FIX` | luminaire, wall_sign, handrail, extinguisher_cabinet, dispenser, socket_switch, hvac_diffuser, sprinkler, curtain_track, notice_board |
| Props | `PROP` | gurney, wheelchair, iv_pole, bin, chair, bed, cart, monitor, plant, mop_bucket, bench, linen_trolley |
| Character contact | `CHAR` | char_proxy, char_contact, char_occluder |

**Numbers/format.** `id` matches `^(ARCH|FIX|PROP|CHAR)-[A-Z][A-Z0-9]{1,14}-[0-9]{3}$`, e.g. `ARCH-WALL-002`, `PROP-GURNEY-001`, `CHAR-CHARPROXY-001`. Exactly 39 classes; adding a class is a schema version bump. `state` ∈ {static, static_movable, movable, door_leaf, character}: `static_movable` is the default for hospital furniture that is not expected to move inside the clip.
**Check.** `tools/as_validate.py` fails `AS-01` when the id prefix disagrees with the class family.

### AS-02 — Include rule (what earns a record)
**Requirement.** A visible element is modelled only when at least one of:
1. **Size + persistence:** ≥ 0.10 m along at least one axis **and** visible in ≥ 5 consecutive frames with projected height ≥ 40 px (2.8 % of H);
2. **Occlusion weight:** it hides ≥ 2.0 % of a `must_appear` surface for ≥ 8 frames;
3. **Contact:** the character stands on, leans on, holds, or passes through it.

Everything below threshold is either merged into its host asset (allowed simplification) or listed in `omitted[]` (AS-03). Merging is legal only when the merged result keeps the host's outer dimensions; a merged item may not change the host's `dims_m` by more than 2 %.
**Numbers.** Dimension floor 0.10 m; pixel floor 40 px; occlusion floor 2.0 % over 8 frames.
**Check.** Manual at `best_view`; the 40 px figure is measured on the actual source-frame height H, not the bbox diagonal.

### AS-03 — Omit rule, and every omission is written down
**Requirement.** Visible-but-unmodelled content gets an `omitted[]` entry with the closed `reason` enum, the frame range in which it is visible, and a bbox. Nothing may be silently dropped: a downstream artist must be able to explain every unexplained pixel region.

| reason | use when | example |
|---|---|---|
| `too_small` | < 0.10 m in all axes, or visible < 5 frames and < 40 px | handrail brackets, screws |
| `texture_only` | no silhouette, only albedo/pattern | scuffs, drain grate, posters |
| `reflection` | mirror image or specular ghost of real geometry | corridor reflected in glass |
| `transient` | present < 12 frames, not a contact target | nurse crossing behind subject |
| `offscreen_never_clear` | never fully inside frame | sign above door |
| `uncertain_identity` | track swaps or the class is ambiguous | unlabelled wall device |
| `outside_lod_budget` | real, but costs > 1 % of scene tris for < 1 % of pixels | ceiling sprinkler grid |

**Numbers/format.** `frame_range` = `[first,last]` inclusive, `1 ≤ first ≤ last ≤ N`; bbox in source pixels; `estimated_size_m` optional but required for `too_small` and `offscreen_never_clear` when the object has a measurable extent. `too_small` may not be used for anything ≥ 0.10 m.
**Check.** Optional `--profile` counts are machine-checked; structural omission and whether the inventory is complete remain human/AI review tasks.

### AS-04 — Budgets and mandatory coverage
**Requirement.** Structural surfaces are never omitted: floor, both walls, ceiling, every door opening and leaf, and the character proxy must be `must_appear`. Each shot's five largest occluders must be either assets or `omitted[]` entries with `reason ∈ {transient, offscreen_never_clear, uncertain_identity}`.
**Numbers.** No global count threshold. The historical corridor research profile used 25–120 assets, ≥12 `must_appear`, 5–60 omissions, 3–12 contact episodes, and ≤40,000 frame records; carry these only in an explicitly selected project profile and adjust for the actual scene/video.
**Check.** `--profile` enforces only the policy thresholds explicitly present in that project profile. No profile means no count thresholds are assumed.

---

## 2. Per-asset fields

Field names below are the schema property names, in schema order. `required` = all except `volume`, `surface_area` (required for every `lod != OMIT_PROXY`), `color_srgb_hex`, `tri_budget`, `parent_id`, `flags`, `notes`, `quat`.

### AS-05 — Dimensions are local-axis extents in metres
**Requirement.** `dims_m {w,h,d}`: `w` along local **+X**, `h` along local **+Z** (height), `d` along local **+Y**. For walls `w` = run along the wall, `h` = floor-to-top, `d` = thickness. For a plane-like surface (floor/ceiling/glass) thickness is a real number, not zero.
**Numbers.** Metres; serialize sufficient precision for the stated uncertainty. Dimensions must be finite and positive. The listed class-specific ranges in historical project profiles are modeling priors, not universal physical truth; document measured basis and uncertainty. Long merged runs may be split for better reprojection stability, but no universal length limit is imposed.
**Check.** `tools/as_validate.py` range checks + the thickness floors above; a dimension change is a schema-version event (AS-27).

### AS-06 — Volume and surface area are mandatory and arithmetically consistent
**Requirement.** Every modelled asset carries `volume {value_m3, method, sigma_pct}` and `surface_area {value_m2, method, sigma_pct}`. `method=box|prism` must equal `w·h·d` within 1 %; `surface_area.method=box_sum` must equal 2(wh+wd+hd) within 2 %; `homography_polygon` reports the *visible* face area (openings subtracted), not the box sum.
**Numbers.** Values must be finite and non-negative where applicable; precision must not imply more certainty than `sigma_pct`. Project-specific magnitude/uncertainty limits belong in the selected profile. Sanity: corridor volume per metre of run = 1.9 × 2.6 ≈ 4.9 m³/m; a 24 m corridor slab is 0.9–1.0 m³.
**Check.** `tools/as_validate.py` recomputes box arithmetic (codes `AS-06`).

### AS-07 — Pose convention: bottom-face centre, Z-up, yaw about +Z
**Requirement.** `pose.position_m = [x,y,z]` is the **centre of the bottom face** (z = min), not the centroid and not the origin of the authoring tool. World axes: +Z up, +X along the walking direction, +Y to the walker's left (right-handed: X×Y = Z). `yaw_deg ∈ [-180,180)`, 0 = local +X parallel to world +X, positive = counter-clockwise seen from above. Optional `quat [w,x,y,z]` overrides yaw and must be unit to 1e-3.
**Numbers.** Position precision follows uncertainty; validate against the project scene bounds rather than a fixed building-height limit; roll/pitch folded into quat only; per-shot camera state lives in `shots[]` (`focal_px`, `camera_height_m`, `vp_uv`, `horizon_y_px`, `roll_deg`).
**Check.** `tools/as_validate.py` z-range; the bottom-face rule is checked at AC-04 by comparing the projected box to the frame record.

### AS-08 — Method and reference anchor
**Requirement.** One `method` from the closed enum, plus a `reference_anchor_id` pointing into `anchors[]`. Anchors are *measured* references, never "assumed intrinsics": each has `type`, `value_m`, `tol_m`, and the frames where it was measured. Acceptable anchor types and nominal values (hospital typology, ± tolerance): historical corridor priors include `door_width` 0.90, `door_height` 2.05, `handrail_height` 0.90, `ceiling_height` 2.60, floor tile 0.30/0.60, and `character_height` 1.70–1.85 m. These are candidate priors only, not measurements or global defaults; store the actual source and uncertainty for each selected anchor. Only `OMIT_PROXY` assets may have `reference_anchor_id: null`.
**Numbers.** Anchor frame count and sharing are data-dependent; one measured anchor should be cross-checked where feasible. A shot without a scale anchor cannot claim metric scale.
**Check.** `tools/as_validate.py` (unknown anchor ids, missing anchor on modelled assets); anchor value plausibility is AC-03.

**Method enum, use it as a decision list:** `homography_plane` (floor, walls, ceiling, door plane) → `vp_box_2pt` (axis-aligned furniture, handrail) → `depth_backproject` (irregular props) → `mesh_fit` (only if a reference mesh exists) → `prior_categorical` (human height, standard door) → `manual_measure` (last resort, must be flagged).

### AS-09 — Uncertainty, confidence, and how they interact
**Requirement.** `uncertainty_m {w,h,d}` is a 1-σ estimate per axis, not a range. `confidence` is the probability that class + dims + pose are all correct.
**Numbers.** an uncertainty ceiling may be set by an explicit profile — the absolute floor lets thin slabs (20 mm ceiling) carry a 10 mm σ. `confidence` is recorded to 2 decimals; the band boundaries that drive downstream behaviour are **0.80 / 0.60 / 0.50 / 0.35**: ≥ 0.80 anchored and multi-shot; 0.60–0.79 single anchor or ≤ 2 shots; 0.50–0.59 single shot or thin/transparent; ≤ 0.35 = effectively unknown (AS-30). `confidence < 0.5` requires ≥ 2 evidence frames and a `flags` entry explaining why.
**Check.** `tools/as_validate.py` σ bound; banding is reviewed at AC-05.

### AS-10 — Evidence frames
**Requirement.** Up to three evidence frames per asset bounded by decoded clip length N (up to four for `must_appear`), including exactly one `best_view` — the frame where the asset subtends the most pixels — with a resolution-aware bbox floor. Roles: `first_seen`, `best_view`, `scale_ref`, `last_seen`, `contact`. Frames ascending, each inside its declared shot's `source_index0` range.
**Numbers.** Evidence rows are not capped by a global constant; `best_view` projected area uses the actual source dimensions and selected project profile; the validator requires up to `min(3,N)` evidence frames, or `min(4,N)` for `must_appear`, with one `best_view`. Frames are in **1-based** `frame1` with `source_index0 = frame1 − 1`.
**Check.** `tools/as_validate.py` (N-aware minimum count, roles, ordering, shot containment, bbox floor).

### AS-11 — must_appear / must_not_appear
**Requirement.** `must_appear` marks elements whose absence would break the shot (structure, the two or three props the camera passes, contact targets). `must_not_appear` marks surfaces that exist in the plate but must be excluded from geometry (mirrors, glass reflections, screens, doorways on a monitor). The two flags are mutually exclusive.
**Numbers.** `must_appear` ⇒ volume, surface_area, pose, and ≥ min(4,N) evidence frames. `must_not_appear` ⇒ `lod = OMIT_PROXY` (schema `allOf` enforces it) and therefore no volume/area; it still carries dims, pose, and a confidence ≤ 0.5.
**Check.** Schema `allOf` + `tools/as_validate.py` mutual exclusion.

### AS-12 — Material, colour, LOD
**Requirement.** `material` from the enum (unknown is allowed but must be argued in `notes`), `color_srgb_hex` as uppercase `#RRGGBB` sampled from a mid-tone, shadow-free patch, `lod` and `tri_budget` consistent.
**Numbers.** L0_box ≤ 24 tris; L1_box_recess ≤ 400; L2_mesh ≤ 20 000; `OMIT_PROXY` = 0. L2 is only allowed if the asset is within 3 m of the camera path in ≥ 20 frames. Colour tolerance for downstream texture matching: ΔE00 ≤ 8 against the sampled patch.
**Check.** `tools/as_validate.py` enum + budget integer; LOD eligibility is AC-06.

---

## 3. Per-frame fields

One record per `(asset_id, frame1)`; the canonical file is NDJSON (`as-frames.jsonl`), the CSV is a derived twin (AS-26).

**Name mapping** (informal term → schema field, so nobody invents a synonym):

| informal | field | type |
|---|---|---|
| pts | `corners_px` (4 or 8 pts) + `keypoints[]` | `[[x,y],…]` px, 1 dp |
| projected bbox | `bbox_xywh_px` | `[x,y,w,h]` px |
| visibility | `vis` | 0–1, 2 dp |
| occlusion | `occlusion` + `occluders[]` | enum + ids |
| contact state | `contact` | enum |
| residual | `residual_px` | px, 1 dp |
| frame indices | `source_index0` (0-based) / `frame1` (1-based) | int |

### AS-13 — Identity and numbering
**Requirement.** `frame1 = source_index0 + 1` always (both stored so a 0- vs 1-based tool cannot desync). `1 ≤ frame1 ≤ N`. Every `asset_id` must exist in the assets doc (or be a logged `OMIT-*` id when tracking a transient occluder). No duplicate `(asset_id, frame1)`.
**Numbers.** Integer only; `shot` must equal a declared `shots[].id` and consistent with the shot ranges in the assets doc; optional `t_sec` 3 decimals from the measured fps.
**Check.** `tools/as_validate.py` codes `AS-13`.

### AS-14 — Sampling density
**Requirement.** Dense (every frame in which it is visible) for `must_appear` assets; for everything else, every 5th frame plus all evidence frames plus the first/last visible frame of each run. If a project profile sets a record cap and the proposed records exceed it, document the sampling change; preserve every `must_appear` frame and all event/evidence frames, and do not silently undersample.
**Numbers.** Asset/record volume is project-dependent and limited only by an explicit profile/resource budget. Interpolated rows are legal between measured rows but must carry `src=interp`; any interpolation ratio threshold belongs to the selected project profile or manual QA.
**Check.** Optional record cap comes only from `--profile`; interpolation ratio remains a separate temporal QA check.

### AS-15 — Pixel geometry per frame
**Requirement.** `corners_px` is either 4 points (front-face quad TL,TR,BR,BL) or 8 (full box). Bbox is the axis-aligned hull of the projected geometry, stored `[x,y,w,h]` with 1 decimal, clipped to the frame. Corners may leave the frame in only two situations: `occlusion ∈ {offscreen, unknown}`, or the asset genuinely runs past the frame border (a wall the camera stands beside) — in which case the bbox must touch at least one frame edge.
**Numbers.** Frame W×H; bbox/corner-hull area ratio ∈ [0.5, 1.6]; for an asset whose bbox does **not** touch a frame edge and is `visible`, ≥ 70 % of its corners must be inside; `area_px2 ≤ W×H`.
**Check.** `tools/as_validate.py` (corner count, out-of-frame policy, hull ratio).

### AS-16 — Visibility, occlusion, contact, residual
**Requirement.** `vis` ∈ [0,1] at 2 decimals = fraction of the asset's own projected area that is not occluded. `occlusion` ∈ {visible, partial, occluded, offscreen, unknown}; `occluded` requires ≥ 1 `occluders[]` id. `contact` ∈ {floor, wall, hand_hold, prop_support, none, unknown} — `floor` is the default for anything standing, `hand_hold` is required wherever the character touches (AS-04 contacts). `residual_px` = median reprojection error of the asset's corner points against its static pose in that frame.
**Proposed legacy QA numbers (not default validator gates).** `visible ⇒ vis ≥ 0.9`; `occluded/offscreen ⇒ vis ≤ 0.2`; the historical corridor guidance used `residual_px ≤ 8.0` unless `flag` is set. Per asset, median residual ≤ 2.0 px and p95 ≤ 5.0 px apply only when an approved project profile explicitly adopts them; otherwise report the measured distribution and uncertainty.
**Check.** `tools/as_validate.py` checks schema range and visibility/occlusion consistency; it does not enforce the 8 px convention. Median/p95 need a separate QA implementation; it is not shipped by this package. Do not promote any of these proposed thresholds to blocking gates without project approval and an implemented check.

---

## 4. Tracking and segmentation

### AS-17 — SAM 2 is the mask source; prompts are box-first
**Requirement.** Segment each asset once on its `best_view` with a box prompt, then propagate through the video with the video predictor, keeping one `object_id` per asset id (`add_new_points_or_box` + `propagate_in_video`). Re-prompt from the current mask at cuts and every ≤ 30 frames. Masks are used for bbox and `vis`, never for metric sizing.
**Accuracy limits (reported, not measured here):** SAM 2.1 checkpoints on A100 run at 91.2 / 84.8 / 64.1 / 39.5 FPS for tiny / small / base+ / large, with SA-V test J&F 76.5–79.5, MOSE val 71.8–74.6, LVOS v2 77.3–80.6 (`sam2` repo tables) — i.e. roughly a quarter of every mask's boundary is wrong by more than a pixel. Consequence: masks are localisation-grade. Budget **2–8 px** of boundary error at source-frame width W (0.06–0.23 %, an engineering estimate, not a published figure), worse on low-contrast plaster and the glass door. Do not read dimensions from mask edges.
**Numbers.** ≤ 30 frames between prompts; prompt games must be logged in `notes`; a mask that changes area by > 35 % within 3 frames without a plausible occluder is a failure, not an event.
**Check.** AC-08 inspects the re-prompt log; `tools/as_validate.py` cannot see prompts.

### AS-18 — CoTracker3 carries identity, not metrology
**Requirement.** Use CoTracker3 (`cotracker3_offline` for the whole clip, `cotracker3_online` when memory forces chunking) to propagate a small set of named corner points per asset and to fill frames between evidence frames. Tracks feed `corners_px` and `vis` only; world position comes from AS-20/21.
**Accuracy limits.** CoTracker3 publishes δ_avg^vis 67.8 / 76.9 / 78.0 / 85.0 (offline) and 68.3 / 76.7 / 78.8 / 82.7 (online) on Kinetics / DAVIS / RoboTAP / RGB-S. TAP-Vid defines δ_avg^x as the average over thresholds **1, 2, 4, 8, 16 px measured at 256×256** — at source width W that is ×13.43, so the "4 px" threshold is 54 px full-res. Reading: a good track is good to *tens of pixels*, which is why it can order a sequence but cannot set a wall length.
**Numbers.** Re-anchor to measured geometry every ≤ 24 frames or at each cut; max tracked displacement between anchors 120 px; reject a track whose δ proxy (distance to the homography-predicted position) exceeds 20 px median.
**Check.** AC-08 spot-checks 3 tracks per shot against manual clicks (± 6 px).

### AS-19 — ID-swap detection and repair
**Requirement.** A track is `swap_suspect` when ≥ 2 of these fire:
1. mask IoU < 0.50 for 3 consecutive frames while the asset is not occluded;
2. centroid jumps > 150 px in one frame with bbox-area change < 20 %;
3. mask area changes > 35 % in 3 frames with no listed occluder;
4. the track overlaps another asset's mask (IoU > 0.3) and exits with a colour shift ΔE00 > 12.
Repair = re-prompt at the frame before the break, relink the object id, and record the repair frame in `notes`; if unresolvable, truncate the track and mark the gap `occlusion=unknown`.
**Numbers.** Thresholds above; ≤ 5 % of records may carry `flag=swap_suspect` in a delivered doc; any record with the flag must have a matching line in the asset `notes`.
**Check.** `tools/as_validate.py` cannot detect swaps; a separate QA implementation would count flagged records (AC-09); it is not shipped here.

**Optical flow (when neither tool is trustworthy).** Farneback flow on 2× downsampled frames for short-baseline motion only: it is used to *validate* a track (flow-consistent displacement within 3 px over 5 frames) and to seed manual keyframes, never to define identity.

---

## 5. Area and volume with error propagation

### AS-20 — Planar area via homography, with its own error budget
**Requirement.** For every planar surface, pick ≥ 4 ground-control points (grid tiles, door corners, sign corners, handrail ends), fit `findHomography` (RANSAC, `ransacReprojThreshold = 3 px` default is acceptable; report the value used), then map the polygon into metric space and compute area from the metric polygon. Openings (door, window, monitor) are subtracted as separate polygons.
**Numbers.** ≥ 4 GCPs, ≥ 6 inliers, RMS reprojection ≤ 2.0 px, polygon must be convex-ish (no self-intersection), wall run ≤ 40 m per homography (beyond that, split). Derived error: `σ_A/A ≈ 2·σ_s/s + (σ_c/L)` where s is the metric scale, L the polygon's short dimension and σ_c the corner error; with σ_s/s ≈ 1.1 % (10 mm over a 0.9 m door) and 2 px corner error over 300 px, σ_A/A ≈ 2.6 %, which is why the tolerance is 5 %.
**Check.** GCP list is part of the deliverable (`anchors[]` + `notes`); AC-03 recomputes one wall's area from the GCPs.

### AS-21 — Box volume and its propagation
**Requirement.** For box-approximable assets `V = w·h·d`, `σ_V/V = sqrt((σ_w/w)² + (σ_h/h)² + (σ_d/d)²)`. Record `sigma_pct` rounded up to the next integer of that expression.
**Numbers.** Box σ_V/V ≤ 15 %; a 40 × 60 × 35 cm bin with 20/30/20 mm axis σ ⇒ sqrt(5.0² + 5.0² + 5.7²) = 9.1 % ⇒ record 10 %; a one-shot prop may round up to 15 % (see `PROP-BIN-001`, which records 15 %). Volume ≤ 5000 m³.
**Check.** `tools/as_validate.py` arithmetic; AC-05 recomputes σ for 3 assets.

### AS-22 — Irregular props: depth or mesh, then voxels
**Requirement.** Back-project the SAM 2 mask through a monocular metric-depth map (or a two-frame triangulated patch when depth is unavailable), trim depth to the 2 %–98 % percentile inside the mask to reject mask-edge bleeding, then voxelise at 2 cm and count occupied voxels (`V = n_vox · 8e-6 m³`). Report `method=depth_voxel` and a σ of 15–25 %.
**Numbers.** Reject any prop whose mask is < 5 000 px² in its best view; require ≥ 3 views before believing a volume; a voxel count that changes > 20 % between two independent views means "use a box instead". Known monocular-depth caveat: relative-depth models have no consistent metric scale, so every depth map must be rescaled by the shot anchor before use (MMDE survey).
**Check.** AC-10 recomputes one prop's voxel volume from the saved mask + depth crop.

**What to distrust.** Monocular depth is *relative* by default (survey 2501.11841); absolute scale must come from AS-08 anchors. Human-height priors (single-image metrology) are good to ~5 % at best and must be flagged `prior_categorical`.

---

## 6. Grid specification

### AS-23 — Ground grid (world space)
**Requirement.** A 0.25 m grid is generated in world space on the floor plane, not painted into the plate; it exists only where a floor homography is known. Grid axes follow the two dominant vanishing directions (VP-aligned), so grid lines converge to the measured VPs in render.
**Numbers.** Minor pitch 0.25 m with 2 px line width; major pitch 1.0 m with 4 px line width; label at every 1.0 m intersection, 4 characters max, digit height **0.20 m**, stroke 0.02 m, oriented to read along +X; label colour contrast ≥ 4.5:1 against the floor; opacity ≤ 40 %; z-offset 2 mm to avoid z-fighting; floor mean-luminance change ≤ 5 %; label legible at ≥ 18 px on screen up to 27 m at fx ≈ 2430. Grid must not cross walls or props (clipped by depth).
**Check.** Render one frame per shot at the source resolution and measure luminance change + label height in px (AC-07).

### AS-24 — 25 px review overlay (screen space)
**Requirement.** Review renders carry a screen-space overlay with 25 px minor cells, 100 px major, 1 px lines at 30 % alpha, 3-digit coordinate labels every 200 px along the top and left edges, and a crosshair at the principal point / VP. The overlay lives in the review render only and is never baked into delivered plates.
**Numbers.** W/25 cells across and H/25 down only for the 25 px review overlay; choose spacing from actual resolution; line 1 px (never 2), labels 12 px equivalent, overlay must not cover asset edges (draw under a 15 %-alpha mask, or offset 1 px outside the bbox).
**Check.** AC-07 inspects two overlays; any baked overlay is a rejection.

**VP alignment tolerance.** Grid axis vs fitted VP direction ≤ 0.5° (≈ 9 px over a 1000 px line). If the corridor has measurable roll, the grid inherits `roll_deg` from `shots[]`, never a free rotation.

---

## 7. Files, schema, CSV, acceptance

### AS-25 — Structural conformance
**Requirement.** `as-assets.json` validates against `as-assets.schema.json`; `as-frames.json` (or each NDJSON line) validates against `as-frames.schema.json`. Draft 2020-12, `additionalProperties:false` at root and asset level, no `NaN`/`Infinity` (invalid JSON), `null` only in nullable fields (`reference_anchor_id`, `parent_id`, `color_srgb_hex`, `flag`, `estimated_size_m`, `notes` optional), UTF-8 without BOM, 2-space indent in JSON, one compact object per line in JSONL.
**Numbers.** 0 errors from `Draft202012Validator`; schema version string `1.0.0` in `meta.schema_version` and in the frames wrapper.
**Check.** `python tools/as_validate.py tests/fixtures/as/as-assets.example.json tests/fixtures/as/as-frames.example.json --video <matching-source-video>` → only passes when source metadata also matches. The committed illustrative JSON fixture is not a measured source video.

### AS-26 — CSV twin: 17 columns, fixed order
**Requirement.** The tabular view is derived from the JSONL and must stay byte-comparable on shared fields. Unknown = empty cell (never `NA`, `-`, `null`). Decimal point `.`, no thousands separators, no index column, RFC 4180 quoting, UTF-8. `occluders` is `|`-joined. `corners_px` and `keypoints` are *not* in the CSV; the JSONL is authoritative wherever they differ.

```
asset_id,shot,source_index0,frame1,t_sec,bbox_x,bbox_y,bbox_w,bbox_h,vis,occlusion,occluders,contact,residual_px,area_px2,src,flag
```

**Numbers.** Exactly 17 headers in this order; `t_sec` 3 dp; bbox 1 dp; `vis` 2 dp; `residual_px` 1 dp; `area_px2` integer; `source_index0` 0-based, `frame1` 1-based.
**Check.** Header equality + row width + round-trip row count (examples/`as-frames.example.csv` is generated from the JSON, not hand-written).

### AS-27 — Naming, versioning, manifest
**Requirement.** `<scene>-as-v<MAJOR>.<kind>.json` with `scene = meta.scene_id`, `kind ∈ {assets, frames, omitted, anchors, shots, qa}`; e.g. `corr01-as-v1.assets.json`, `corr01-as-v1.frames.jsonl`, `corr01-as-v1.frames.csv`. MAJOR bumps when any `dims_m`, `pose`, or `volume` value changes; minor edits (notes, flags) do not bump. Ship `corr01-as-v1.manifest.json` with `sha256` per file plus `n_assets`, `n_records`, `n_unknowns`.
**Numbers.** Lowercase, `-` separators, no spaces/diacritics, ≤ 64 chars; every file listed in the manifest; downstream reads the manifest, never globs the folder.
**Check.** Manifest completeness is AC-01.

### AS-28 — Proposed acceptance checks (not shipped as an automated runner)

The thresholds in this table are the legacy corridor research profile; select/adapt them per project. No claim of automated completion unless a matching QA runner is actually present.

| ID | Check | Pass threshold |
|---|---|---|
| AC-01 | Manifest lists every file with sha256; versions agree with `meta.schema_version` | 100 % of files |
| AC-02 | Structural coverage: floor, 2 walls, ceiling, door(s), character proxy present as `must_appear` | 100 % |
| AC-03 | One wall area and one door width recomputed from GCPs | within 5 % / 2 % |
| AC-04 | Bottom-face convention: 5 assets' projected bottom centre lands on their recorded floor/contact line | ± 6 px |
| AC-05 | σ recomputation for 3 assets from AS-21 formula | recorded `sigma_pct` ≥ computed, ≤ +5 pp |
| AC-06 | LOD eligibility: every L2 asset within 3 m / 20 frames | 0 violations |
| AC-07 | Grid + overlay render: luminance ≤ 5 %, labels ≥ 18 px, no baked overlay | 0 violations |
| AC-08 | Tracking: re-prompt log ≤ 30-frame gaps; 3 tracks/shot within 6 px of manual clicks | ≥ 90 % of samples |
| AC-09 | Swap flags ≤ 5 % of records, each with a note | 100 % |
| AC-10 | One irregular prop volume recomputed from mask+depth | within 25 % |

**Numbers.** If a project explicitly adopts this proposed profile, all selected checks must pass before handoff. This repository ships no AC-01…AC-10 runner; only the checks explicitly described in `tools/as_validate.py` are automated.

### What the downstream builder reads (and ignores)

| Consume | Use |
|---|---|
| `id`, `class`, `parent_id` | object naming + hierarchy (door leaf under wall, wall under floor) |
| `dims_m`, `pose.position_m`, `pose.yaw_deg`/`quat` | the only inputs needed to place a box: bottom-face centre + yaw + w/h/d |
| `lod`, `tri_budget` | how much geometry to emit; `OMIT_PROXY` ⇒ emit nothing |
| `material`, `color_srgb_hex` | viewport shading + texture matching |
| `must_appear` / `must_not_appear` | inclusion gate; `must_not_appear` assets are reference-only |
| `volume`, `surface_area` | scene budgeting, paint/flooring takeoff, density checks — not placement |
| `confidence`, `uncertainty_m` | placement snapping policy: do not snap anything < 0.6 |

| Ignore (audit trail) | Why |
|---|---|
| `evidence_frames`, `anchors`, `shots`, `notes`, `flags` | provenance for QA and re-survey, not geometry |
| `as-frames.*` | verification of the same numbers; never a build input |
| `omitted[]` | scope defence: what was deliberately not built |

### Schema example — asset object (valid JSON, from `tests/fixtures/as/as-assets.example.json`)

```json
{
  "id": "ARCH-DOORLEAF-001",
  "class": "door_leaf",
  "name": "glass door leaf, right-hand side, mid corridor",
  "state": "door_leaf",
  "dims_m": { "w": 0.9, "h": 2.05, "d": 0.02 },
  "volume": { "value_m3": 0.0369, "method": "box", "sigma_pct": 5.0 },
  "surface_area": { "value_m2": 3.808, "method": "box_sum", "sigma_pct": 5.0 },
  "pose": { "position_m": [5.4, -0.95, 0.02], "yaw_deg": 0.0 },
  "method": "vp_box_2pt",
  "reference_anchor_id": "ANCH-DOOR-001",
  "confidence": 0.82,
  "uncertainty_m": { "w": 0.015, "h": 0.02, "d": 0.005 },
  "evidence_frames": [
    { "frame1": 18, "source_index0": 17, "shot": "shot_001", "role": "first_seen", "bbox_xywh_px": [2010, 250, 310, 760] },
    { "frame1": 30, "source_index0": 29, "shot": "shot_001", "role": "scale_ref", "bbox_xywh_px": [2200, 232, 288, 700] },
    { "frame1": 44, "source_index0": 43, "shot": "shot_001", "role": "best_view", "bbox_xywh_px": [2380, 210, 260, 640] },
    { "frame1": 63, "source_index0": 62, "shot": "shot_002", "role": "last_seen", "bbox_xywh_px": [2860, 190, 200, 560] }
  ],
  "must_appear": true,
  "must_not_appear": false,
  "material": "glass",
  "color_srgb_hex": "#9AA6A8",
  "lod": "L1_box_recess",
  "tri_budget": 120,
  "parent_id": "ARCH-WALL-002",
  "flags": ["transparent", "thin_glass"],
  "notes": "swing angle unresolved after shot_002; kept closed at yaw 0"
}
```

### Schema example — frame record (valid JSON, one `records` element)

```json
{
  "asset_id": "PROP-GURNEY-001",
  "shot": "shot_001",
  "source_index0": 5,
  "frame1": 6,
  "t_sec": 0.2,
  "corners_px": [[714, 698], [1602, 696], [1604, 1198], [706, 1202]],
  "bbox_xywh_px": [706, 696, 898, 506],
  "vis": 0.97,
  "occlusion": "visible",
  "occluders": [],
  "contact": "floor",
  "residual_px": 1.9,
  "area_px2": 449800,
  "src": "cotracker",
  "flag": null
}
```

### Schema example — frames schema, compact form of `as-frames.schema.json`

Same root, required list, enums and id pattern as the shipped schema; descriptions and a few numeric bounds are omitted for readability. Validates the 14 example records as a wrapper document (`{"schema_version":"1.0.0","records":[…]}`).

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://whitebox.local/as/v1/as-frames.schema.json",
  "type": "object",
  "additionalProperties": false,
  "required": ["schema_version", "records"],
  "properties": {
    "schema_version": { "const": "1.0.0" },
    "source": { "type": "string", "maxLength": 260 },
    "sample_policy": { "enum": ["dense_must_appear", "sparse_every5", "sparse_every10"] },
    "records": { "type": "array", "items": { "$ref": "#/$defs/frame" } }
  },
  "$defs": {
    "frame": {
      "type": "object",
      "additionalProperties": false,
      "required": ["asset_id", "shot", "source_index0", "frame1", "corners_px", "bbox_xywh_px", "vis", "occlusion", "contact", "residual_px", "area_px2", "src"],
      "properties": {
        "asset_id": { "type": "string", "pattern": "^(ARCH|FIX|PROP|CHAR)-[A-Z][A-Z0-9]{1,14}-[0-9]{3}$" },
        "shot": { "type": "string", "pattern": "^[A-Za-z][A-Za-z0-9_-]{0,31}$" },
        "source_index0": { "type": "integer", "minimum": 0 },
        "frame1": { "type": "integer", "minimum": 1 },
        "t_sec": { "type": "number", "minimum": 0 },
        "corners_px": { "type": "array", "minItems": 4, "maxItems": 8, "items": { "type": "array", "minItems": 2, "maxItems": 2, "items": { "type": "number" } } },
        "bbox_xywh_px": { "type": "array", "minItems": 4, "maxItems": 4, "items": { "type": "number" } },
        "keypoints": {
          "type": "array",
          "maxItems": 8,
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": ["name", "xy", "vis"],
            "properties": {
              "name": { "enum": ["floor_contact", "top_centre", "handle", "hinge", "head_top", "foot_left", "foot_right", "centre"] },
              "xy": { "type": "array", "minItems": 2, "maxItems": 2, "items": { "type": "number" } },
              "vis": { "type": "number", "minimum": 0, "maximum": 1 }
            }
          }
        },
        "vis": { "type": "number", "minimum": 0, "maximum": 1 },
        "occlusion": { "enum": ["visible", "partial", "occluded", "offscreen", "unknown"] },
        "occluders": { "type": "array", "maxItems": 6, "items": { "type": "string" } },
        "contact": { "enum": ["floor", "wall", "hand_hold", "prop_support", "none", "unknown"] },
        "residual_px": { "type": "number", "minimum": 0, "maximum": 300 },
        "area_px2": { "type": "number", "minimum": 0, "maximum": 4950720 },
        "src": { "enum": ["sam2", "cotracker", "flow", "manual", "interp"] },
        "flag": { "type": ["string", "null"], "enum": ["swap_suspect", "low_texture", "motion_blur", "glare", null] }
      }
    }
  }
}
```

The authoritative asset schema (all 39 classes and the conditional rules for `OMIT_PROXY`) is `as-assets.schema.json`; the two `allOf` clauses encode AS-11 and AS-06 so a dropped field fails loudly:

> `must_not_appear: true` ⇒ `lod` must be `OMIT_PROXY`; any `lod != OMIT_PROXY` ⇒ `volume` and `surface_area` are required.

---

## 8. QA

### AS-29 — Manual spot checks: adaptive frames, positions derived from each shot
**Requirement.** Every shot gets up to 6 distinct samples — first, first-after-cut when applicable, ¼, mid, ¾, last — deduplicated for short shots. Also add every frame carrying `swap_suspect`, `unknown` occlusion, or a `too_small` omission claim. A frame is clean only when: all `must_appear` assets are present, none of the `must_not_appear` assets is modelled, corners land within tolerance (AS-30), and contact states match what the plate shows.
**Numbers.** Let `Q` be the number of distinct sampled frames after deduplication; require `ceil(0.92×Q)` clean overall, and any shot with ≥2 dirty samples is re-surveyed end to end. These are the proposed review-rate rules; sample count follows K and each shot range. Log per frame: `frame1`, asset list, wrong ids, px error, verdict.
**Check.** QA sheet is part of the deliverable (`*.qa.json`, kind `qa` in AS-27).

### AS-30 — Bbox jitter, position tolerance, and marking unknowns
**Requirement.** Two different tolerances, do not mix them.

*Static geometry (one pose per asset, all frames):*
- projected corner vs recorded corner: **≤ 6 px** at source-frame width W (0.17 %), p95 ≤ 6 px over the asset's visible run;
- frame-to-frame corner motion for a static asset while the camera is still: median ≤ 2 px;
- after temporal smoothing, high-frequency jitter σ ≤ 2.5 px over any 10-frame window;
- position: ± 0.05 m when anchored to a measured reference, ± 0.10 m otherwise, ± 0.15 m for `depth_backprop` props;
- dimensions: ± 0.03 m (≤ 1 m) or ± 5 % (> 1 m); volume: ± 15 % (box) / ± 25 % (irregular); surface area: ± 10 %.

*Marking unknown.* Write `null` (never 0, never a guess), set `confidence ≤ 0.35`, add a `flags` entry (`unknown_scale`, `low_texture`, `glare`), and note what would resolve it. `occlusion = "unknown"` is allowed for ≤ 10 % of an asset's records; assets with `confidence ≤ 0.35` may not exceed **15 %** of the asset count, and no `must_appear` asset may be unknown.
**Numbers.** The historical corridor profile used 6 px, 0.05/0.10/0.15 m, 15/10 % and 2–8 px tracking estimates. These are not universal defaults; adopt only after confirming resolution, calibration, anchor uncertainty and task tolerance. Jitter is measured on projected corners, separately from raw masks.
**Check.** `tools/as_validate.py` enforces per-record residual ranges; per-asset p95 and unknown ratios require separate QA (not shipped here) or explicitly configured policy.

---

## 9. Minimum viable run order (12 steps)

1. Probe the supplied video (`ffprobe` plus a decode/count check) → actual width, height, decoded frame count N, rational FPS, pixel aspect and time base; write `meta.video`. Do not copy metadata from an example or infer N by duration×nominal FPS.
2. Shot-cut detection on a 4-frame-differenced luma curve → `shots[]` with ranges; do not assume a fixed number of cuts, and verify every proposed cut by eye.
3. Per shot: pick the frame with the strongest parallel-line structure; fit two vanishing points; `vp_uv`, `horizon_y_px`, `focal_px` from the VP pair + assumed principal point.
4. Measure one architecture anchor per shot (door width or handrail height) → `anchors[]`, `tol_m` is derived from the anchor source and uncertainty.
5. Ground homography from ≥ 4 floor GCPs → floor plane + metric scale; propagate scale to walls via the shared VPs.
6. Skeleton assets: floor, 2 walls, ceiling, doors (AS-04). Volume/area from AS-20/21.
7. Second pass: fixtures and props by AS-02 include rule; each gets method + anchor + confidence.
8. Character: proxy capsule and height anchor; create contact records for observed interaction episodes. Apply count limits only if present in the approved project profile.
9. SAM 2 pass for bboxes/vis; CoTracker3 pass for corners between evidence frames; re-prompt at cuts.
10. Swap audit (AS-19) → repair or truncate; log flags.
11. Emit assets + frames + omitted + anchors + shots. This legacy validator requires a video-bound, approved `--profile`; run it only when such a profile exists. Otherwise skip the validator instead of inventing a policy profile.
12. QA: AI 100% frame review per `ai-frame-review.md`; asset data spot-check adaptive to K and shot lengths (AS-29); grid/overlay and any project-selected AC checks. Mark manual/unimplemented checks as such.

---

## 10. Sources (fetched 2026-11-18, scrapling)

| Used for | URL | Status |
|---|---|---|
| SAM 2 API (`init_state`, `add_new_points_or_box`, `propagate_in_video`), checkpoint FPS/J&F tables | https://github.com/facebookresearch/sam2 | 200 |
| CoTracker3 API (`pred_tracks`, `pred_visibility`), online/offline, δ_avg^vis table | https://github.com/facebookresearch/co-tracker | 200 |
| TAP-Vid metric definition: δ_avg^x over 1,2,4,8,16 px at 256×256; inter-rater 92.5 % @4 px | https://ar5iv.labs.arxiv.org/html/2211.03726 | 200 |
| SAM 2 abstract (streaming memory) | https://arxiv.org/abs/2408.00714 | 200 |
| CoTracker3 abstract (online+offline, occluded points) | https://arxiv.org/abs/2410.11831 | 200 |
| `findHomography` default `ransacReprojThreshold=3`, RANSAC/LMEDS/RHO; `solvePnP` ≥ 4 pts, IPPE coplanar; `solvePnPRansac` 8 px / 0.99 | https://raw.githubusercontent.com/opencv/opencv/4.x/modules/calib3d/include/opencv2/calib3d.hpp | 200 |
| Homography = plane-to-plane up to scale; `decomposeHomographyMat` 4 solutions; positive-depth disambiguation | https://raw.githubusercontent.com/opencv/opencv/4.x/doc/tutorials/features2d/homography/homography.markdown | 200 |
| JSON Schema 2020-12 keywords (`$defs`, `additionalProperties`, `unevaluatedProperties`) | https://json-schema.org/draft/2020-12/json-schema-core | 200 |
| Validation keywords (`multipleOf`, `minItems`, `exclusiveMinimum`) | https://json-schema.org/draft/2020-12/json-schema-validation | 200 (1 timeout, then OK) |
| Meta-schema (authoritative keyword set) | https://json-schema.org/draft/2020-12/schema | 200 |
| Absolute scale via categorical priors (human height, bbox projections) | https://export.arxiv.org/api/query?search_query=all:%22single%20view%20metrology%22 (result: arXiv:2007.09529, ECCV 2020) | 200 |
| Relative depth has no consistent metric scale; MMDE survey | https://arxiv.org/abs/2501.11841 | 200 |
| TAP-Vid benchmark exists / task formalisation | https://arxiv.org/abs/2211.03726 | 200 |
| SfM camera poses for multi-shot (COLMAP docs) | https://colmap.github.io/ | 200 |
| Manhattan-frame / VP estimation for indoor axis alignment | https://export.arxiv.org/api/query?search_query=all:%22vanishing%20point%22%20AND%20all:indoor (arXiv:1605.03730, arXiv:2007.11855) | 200 |

**Failures / non-uses (recorded, not silently dropped):**

| URL | Status | Note |
|---|---|---|
| https://docs.opencv.org/4.x/d9/dab/tutorial_homography.html | 403 | Cloudflare-ish block; used raw GitHub markdown instead |
| https://docs.opencv.org/4.x/d9/d0c/group__calib3d.html | 403 | same; used `calib3d.hpp` instead |
| https://api.stackexchange.com/2.3/search/advanced?q=homography%20scale%20meters | 200 | returned a single **unanswered** question (SO 40386321), so no practitioner claim was taken from it |
| https://arxiv.org/abs/2203.07256 | 200 | **wrong id** — a muon-collider paper, not TAP-Vid; discarded, replaced by 2211.03726 |

### Claims I did **not** verify (do not quote as fact)
- SAM 2 supports backward/reverse propagation, and its exact memory window length (repo text confirms streaming memory and multi-object `object_ids`, not the window size).
- Any specific px error of SAM 2 masks on this corridor (the J&F figures are dataset-level; the 2–8 px figure is my engineering interpolation).
- CoTracker3 offline window length (README mentions `window_len=60` only inside an eval example command, so treat 60 as incidental, not a spec).
- Anything about this specific clip's fps (example says 25.0 as a placeholder), shot boundaries, camera height, or intrinsics.
- Anthropometric basis for 1.70–1.85 m character height (typology assumption, not a cited standard).
- OpenCV's exact numeric behaviour of `findHomography` at source width W scale (3 px default is documented; its adequacy here is judgement).
