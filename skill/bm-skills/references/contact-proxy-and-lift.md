# 接触代理与 lift 双通道

**本文解决的唯一问题**：红线 7 说"支撑脚/掌面在接触窗内滑移超容差即 fail"，但**没规定用什么代理去量**。同一个"支撑脚"，这一轮取 ankle、下一轮取 toe、再下一轮取 mesh 最低点，就会得到三个不同的滑移量——这正是红线 7 自己警告的"三者不得互换"最容易从内部被破坏的地方。

**本文不新增任何容差**。容差仍按 `references/contact-and-time-evidence.md` 的窗口口径与逐镜 `2σ` 传播（`σ_contact² = σ_anchor² + (d/f)²σ_px² + ((x-cx)d/(fHc))²σ_Hc² + σ_model²`）。本文只固定**测点**与**通道结构**。

**状态**：候选规则（`basis: external_implementation`），需一次真实项目试用后由用户批准。

---

## 1 接触代理：13 个固定标记

在 L3 的派生副本上，为每根相关骨骼挂一个空物体（Empty），命名固定、父子关系固定、**不参与渲染**。

| 标记名 | 父骨骼（按 `inspect_l3_rig` 实测骨名为准） | 半径来源 |
|---|---|---|
| `WB_CONTACT_foot_L_toe` | 左脚 / 脚趾 | 该部位 mesh 包围盒短边的 1/2 |
| `WB_CONTACT_foot_L_heel` | 左脚 / 脚跟 | 同上 |
| `WB_CONTACT_foot_R_toe` | 右脚 / 脚趾 | 同上 |
| `WB_CONTACT_foot_R_heel` | 右脚 / 脚跟 | 同上 |
| `WB_CONTACT_knee_L` / `_R` | 左/右小腿 | 同上 |
| `WB_CONTACT_hand_L` / `_R` | 左/右手掌 | 同上 |
| `WB_CONTACT_elbow_L` / `_R` | 左/右前臂 | 同上 |
| `WB_CONTACT_hip_L` / `_R` | 左/右大腿根 | 同上 |
| `WB_CONTACT_head` | 头 | 同上 |

**CP-01**：骨名**必须**来自 `inspect_l3_rig` 的实测 `pose_bones`，禁止猜。这与 §2 动作边界的既有要求一致。

**CP-02**：标记位置写在骨骼局部空间，**不逐帧打关键帧**；它的世界坐标由骨骼驱动，任何时候都可求值。

**CP-03**：半径由 mesh 包围盒算出后**冻结并记入报告**（`contact_proxy_radius_m`），不得逐镜改。改了就是换了测点。

**CP-04**：标记所在的 collection 必须命名 `WB_EXEMPT_RENDER`（见 §7 洁净模式），确保渲染集合里不出现。

---

## 2 三条可机检的断言

### 2.1 接地（G）

对每个接触窗内的支撑标记：

```
|world_z(marker) - ground_z(world_xy)| <= tol_contact
```

- `ground_z` 取该 x/y 位置的地面高度（**不是**全局 0；台阶、斜坡、桌面都要取实际面）。
- `tol_contact` 用该镜该窗口的 `2σ`。
- **G-01**：接触窗由动作阶段与支撑关系定义，**必须先声明窗口**再检查；不得先看结果再画窗口。
- **G-02**：全部支撑标记都在窗内接地，才判该窗口 `contact_ok`。

### 2.2 滑移（S）

对同一窗口内的相邻帧：

```
distance_xy(marker, frame_i, frame_i+1) <= slide_tol
```

- `slide_tol` 用窗口 `2σ`（**不是**一个全片默认厘米数）。
- **S-01**：只对**支撑相**计算。摆动相不适用，但摆动相必须有不接地的证据（否则是"贴地滑行"）。
- **S-02**：`slide_tol` 必须逐镜、逐窗记录；**全片只用一个容差 → 红线 12**。

### 2.3 lift 与支撑的一致性（L）

```
lift(frame) > 0  =>  该帧必须存在"腾空依据"
```

- **L-01**："腾空依据"指：该角色在该帧处于跳跃/下落/飞行/被举起的动作段内，且该段落由动作事件或位移样式声明过。
- **L-02**：`lift > 0` 且无腾空依据 → 判 `float_without_support`（即红线 6 的"人物漂浮"），**阻断**。
- **L-03**：`lift` 全程为 0 但角色在画面上明显离地 → 说明 lift 通道没建，同样判阻断（缺通道不是豁免理由）。

---

## 3 通道结构：`root_xz` 与 `lift` 必须分开

**动机**：如果把"贴地"和"离地高度"写在同一条 root 高度曲线上，两件事会互相打架——为了让跳跃看起来对，就必须牺牲贴地；为了贴地，跳跃就只能靠挪机位。一旦分开，两件事各自可断言。

### 3.1 结构

| 通道 | 内容 | 约束 |
|---|---|---|
| `root_xz` | 角色根节点的水平位置（x, z） | 只受走位/位移驱动；**贴地是默认状态，不需要额外键** |
| `lift` | 离地高度（米），独立曲线 | 非负；0 表示贴地 |
| 其余通道 | 旋转、姿态、动作 | 不变 |

**TS-01**：`lift` 必须是**独立可读的曲线**（自定义属性 / 驱动器 / 独立 F-Curve 任一），不能只体现为"root.z 比地面高"。求值时最终高度 = `ground_z + lift`。

**TS-02**：`root_xz` 的每一帧不因 `lift` 变化而变化。**开与不开 lift，x/z 曲线逐字节相同。**

**TS-03**：`lift` 为 0 的区间内，G 断言必须成立——即"贴地段"是硬约束，不是近似。

### 3.2 为什么值得

- "人物漂浮"从"看画面发现"变成一条可机检的断言（L-02）。
- 空中动作（跳、落、被举）不需要破坏贴地规则。
- 返修时定位变清楚：`root_xz` 错 → 走位问题；`lift` 错 → 起落时机问题；两者都不错但画面对不上 → 相机或场景问题。

### 3.3 与既有文档的分工

| 文档 | 管什么 |
|---|---|
| `references/staging-action.md` | 走位四元组、步态三件套、hold 与缓冲 |
| `references/contact-and-time-evidence.md` | 接触窗与容差的口径 |
| **本文** | 测点（标记）、通道结构（root_xz / lift）、三条断言 |

**本文不改动前两者的任何阈值。** 若本文与它们冲突，以它们为准，并把冲突登记为 `blocked_by_spec_conflict`。

---

## 4 记录格式

每镜必须产出：

```json
{
  "shot_id": "S02",
  "ground_z_source": "measured | assumed_0 | surface_probe",
  "contact_proxy_radius_m": { "foot_L_toe": 0.042, "foot_L_heel": 0.038, "...": 0.0 },
  "windows": [
    {
      "window": [131, 164],
      "markers": ["foot_L_toe", "foot_L_heel", "foot_R_toe"],
      "tol_contact_m": 0.011,
      "slide_tol_m": 0.012,
      "sigma_terms": { "anchor": 0.006, "px": 0.007, "height": 0.002, "model": 0.004 },
      "verdict": "contact_ok | slide_fail | float_without_support | unknown"
    }
  ],
  "lift_segments": [{ "range": [140, 152], "style": "jump", "peak_m": 0.35, "declared": true }]
}
```

**RC-01**：`verdict` 只能是四个枚举值之一。`unknown` 必须写明缺什么证据。
**RC-02**：`sigma_terms` 必须逐项列出，**不得只给合计数**——否则无法判断是锚点错还是像素错。
**RC-03**：`ground_z_source = assumed_0` 时，该镜的接地结论降级为 `unknown`（因为你不知道地面在哪），除非该镜确实是平地且已有证据。

---

## 5 停止条件

1. 没建接触标记就开始判接触 → 判 `not_run`。
2. 支撑标记用的是 mesh 最低点而不是约定标记 → 结论不成立（换测点了）。
3. 全片只有一个 `slide_tol` → 红线 12。
4. `lift` 没建独立通道，却给出"漂浮已检查"的结论 → 证据不足，判 `unknown`。
5. 用"目标高度不变"当接触正确的证据 → 红线 7 明令禁止。