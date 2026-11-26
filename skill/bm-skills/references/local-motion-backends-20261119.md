# 本机动捕后端选型与证据（2026-11-19）

> 范围：独立整理本机 XPU / OpenVINO / CPU 后端、现存模型资产和相关调研证据。只读检查；未下载、移动或改写模型。本文件不是 L3 转换或生产验收报告。
>
> 证据优先级：可复核的本机命令输出/脚本和文件存在性 > 当日测量记录 > 报告中的结论性描述 > 更早的推断。`HANDOFF-动捕调研-20261119.md` 的修订 A（§0.5）声明优先于该文档旧正文；本文件再对照 `out/XPU_RESEARCH.md`、`out/HANDOFF.md`、`out/report.md`、`out/xpu_measured.txt` 和盘上文件复核。


**本轮复测优先于下文历史读数**：独立 `D:\models\envs\pytorch-xpu\Scripts\python.exe` 实测 `2.15.0+xpu`、Arc B370，4×4 FP32 matmul 同步结果与 CPU 相同（不计时）；`omnivoice-ov` 实测 OpenVINO `2026.4.1`，CPU/GPU/NPU 可枚举。用 OpenVINO GPU 加载 YOLOv10m、ViTPose-L、注册 OMZ IR，并先运行莫比亚斯三帧连续衍生片，再运行原片。全片 251 帧中 178 帧有粗 3D（177 个单人未核、1 个多人歧义），30 帧只有 2D，43 帧未检测；`validate-observations` 报 100% coverage 但身份 251 帧未核、尺度 177 帧未决、接触 1004 个标签未决，最终仍 blocked。`2.13.0+xpu` 与 `2026.5.0-22953` 仅指旧 benchmark 环境，不是本轮版本。见 `/mnt/d/3D-test/whitebox-skill-work/bm-l3-validation-20261119` 的 `xpu-runtime.json`、`openvino-runtime.json`、`openvino-gpu-inspect.json`、`ov-gpu-mobius-251f-validate.json` 与 `REPORT.md`。


> **生产状态（Skill 1.3.0）**：指定 L3 角色的当前生产默认是人工/半自动 Blender 制作；OpenVINO Intel Arc GPU 的历史全帧观测只作本地姿态线索。251 帧身份/接触未核验，不能称为动作捕捉或 L3 全身动作通过。CPU/NPU 未在该全片记录中复测。详见 `l3-local-first.md` 与原始报告。

## 1. 可执行选型（先分阶段，不把“设备可用”当成“模型可用”）

| 任务 | 当前建议后端 | 选择条件 / 备注 |
|---|---|---|
| 2D 检测、关键点/视觉网络 | 先以 **OpenVINO GPU** 或已验证的 PyTorch **XPU** 做单模型端到端对照；有准确率、预处理、解码和完整模型延迟数据后再定主后端 | 本机可见 ViTPose-L/H wholebody ONNX；XPU 测量只有形状代理，不是 RTMPose/ViTPose 权重实测。不要把 0.16 ms 的 stem 代理当作姿态模型帧时延。OpenVINO 报告给出的 ViTPose-L GPU 26.8 ms/帧可作候选基线，需复跑确认输入精度和完整后处理。 |
| OpenPose 快速链路基线 | **OpenVINO GPU/CPU**，前提是找到并校验模型文件 | 当前列出的两个盘上目录未发现 `openpose.xml/.bin`；报告提到 Intel 仓库有 IR 不等于本机已落盘。 |
| HMR / SMPL(-X/H) 回归或拟合 | **先不选模型/后端**；优先把输入输出、许可、身体模型、权重来源和逐帧拟合门槛明确 | 两处模型盘检查没有发现 SMPL、SMPL-X、HMR、SOMA-X / SAM-3D-Body 权重。XPU 算子可运行不证明 HMR 可运行。SMPL-X 商用许可需单独解决；SOMA-X 也须验证包、权重、Warp CPU 路径和许可链。 |
| SMPL/LBS、几何、比例标定、FK/IK、接触、烘焙、mesh QA | **CPU / Blender**（数值核心 fp32） | XPU LBS 结果仅是随机权重/矩阵的 LBS-like 微基准，不是目标 rig 拟合或 Blender 场景测试。将 GPU 作为可选加速，必须先做与 CPU 一致性和数据搬运测量。 |
| SAM / 分割 | 先用 **CPU 基线** 或 OpenVINO GPU；按独立模型的算子/内存实测决定是否 XPU | 通用 SAM 文件存在，但它们不等于 SAM-3D-Body。不得从算子覆盖推断整个分割管线已兼容。 |
| 生成式动作候选（Kimodo / ARDY / MotionBricks） | 研究性候选；**当前不进入生产默认链** | XPU smoke test 运行的是合成 Transformer 形状代理，不是这些 checkpoint。MotionBricks 无本机推理验证。只有许可、原始权重、预处理、端到端输出、骨架映射和接触 QA 均通过后才可纳入。 |

**保守执行顺序**：CPU 确定性阶段保持可运行 → 对目标输入运行完整 OpenVINO GPU 基线 → 用相同权重/输入比较 XPU eager（关闭 `torch.compile`）→ 比较关键点精度、数值误差、显存/共享内存峰值、端到端吞吐和稳定性 → 再锁定后端。模型不可用、shape 不固定或精度未验收时，退回 CPU 基线，不静默宣称支持。

## 2. 测量与运行事实（精确到测试对象；“代理”不是生产模型）

| 后端 / 日期 | 测试对象与输入形状 | 环境、结果 | 没有测试 / 限制 |
|---|---|---|---|
| PyTorch XPU，2026-11-19 | XPU 算子 smoke tests：如 conv2d `(1,3,256,192)`、conv-transpose、interpolate、grid_sample、SDPA、topk、scatter_add、einsum、layer norm；扩展项含 conv3d、线代、索引及 autograd | `out/XPU_RESEARCH.md` 记录 Windows `torch 2.13.0+xpu`；Arc B370，22.1 GiB 共享池、96 CU、驱动 `1.17.39894+4`、oneAPI UR/Level Zero。所列算子通过；`svd` 曾有 XPU→CPU fallback 警告。 | 算子通过不等于任一第三方模型通过。没有全面覆盖动态 shape、长视频内存峰值、所有模型自定义算子。 |
| PyTorch XPU，`out/xpu_measured.txt` 对应 `tools/xpu_bench.py` | “RTMPose-ish stem” `(1,3,256,192)` fp16；1080p resize `(1,3,1080,1920)→(1,3,256,192)` fp16；ViT-B/16 代理 `(1,197,768)`、12 层 fp16；LBS-like `10475×55` fp32；UNet conv `(1,320,64,64)` fp16；GEMM `4096×4096` bf16，batch 1/8 | 分别记录 0.16 ms、0.04 ms、12.5 ms、0.04 ms、0.3 ms、7.4/69.8 ms。设备名为 Arc B370。该脚本明示为“real pipeline shapes”，但内部是手写简化网络/算子形状，不加载 RTMPose、ViTPose 或 LBS 正式实现。 | 不是关键点端到端延迟；没有真实预处理、检测框、SimCC/热图解码或视频吞吐。LBS 是随机张量 proxy，不含绑定/拟合/接触。 |
| PyTorch XPU，Transformer smoke test | `tools/xpu_smoketest.py` 合成 `TransformerEncoder`，24 层、`d_model=1024`、`seq=300`、bf16，目标约 282M 参数 | `out/XPU_RESEARCH.md` 将实测概括为约 35 ms/forward、20 次约 0.7 s；脚本实际构造的是通用 Transformer 结构代理。 | **不是** Kimodo、ARDY 或 MotionBricks checkpoint，也不是实际采样流程；20 倍仅乘法外推，未计条件编码、采样器、I/O 和后处理。不能据此写“Kimodo/ARDY 已在本机跑通”。 |
| PyTorch XPU `torch.compile` | 小型 Linear/GELU 网络 | `tools/xpu_smoketest.py` 尝试执行；`out/XPU_RESEARCH.md` 报告进程静默退出/不稳定，建议禁用；`out/xpu_measured.txt` 的另一支 bench 明确写着 `torch.compile test skipped`。 | 不能从 bench 文件本身声称该项复测通过/失败；后续只用 eager，重新评估需独立隔离进程并记录退出码、日志和版本。 |
| OpenVINO，2026-11-19，报告记录 | `YOLOv10m (1,3,640,640)`；`ViTPose-L wholebody (1,3,256,192)`；`MMDiT` 量级代理 `(0.228B,T=360)` | `HANDOFF-动捕调研-20261119.md` §2.2 记录 OpenVINO `2026.5.0-22953`，设备 `CPU/GPU/NPU`；GPU 推理分别 4.8 ms、26.8 ms、11.6 ms/step；对应 CPU 116.6 ms、489.9 ms、408 ms。报告称编译时间 2.75/4.26/4.11 s、CPU 0.74/2.51/2.19 s。 | 这里是交接文档转述的当日 benchmark，不是本轮重跑；需确认脚本、IR/权重精度、完整前后处理、同步与重复次数。MMDiT 是量级代理，非动捕模型。报告所称 GPU ≠ 已验证 XPU PyTorch 路径。 |
| 本轮只读环境核查，2026-11-19 | Windows 默认 `py -3.12` 的 `import torch` | 实际回报 `2.13.0+cpu`, `torch.xpu.is_available() == False`；在默认解释器盘点时没有运行 ComfyUI。`D:\3D-test\libs_xpu` 隔离目录存在，且 XPU 记录来自其中的定制 wheel/库路径。 | 因而“机器上 XPU 有实测记录”和“默认 Python 当前可直接用 XPU”是两件事。默认 Python 当前不是 XPU 环境；要复现须显式配置隔离 `PYTHONPATH`/DLL PATH 并重新探测。 |

## 3. 本机模型资产盘点（只证明文件在盘，不证明可加载/可推理）

本轮只读检查的根目录为 `/mnt/d/models`（Windows `D:\models`）和 `/mnt/d/comfyUI/ComfyUI_Intel_XPU/ComfyUI/models`。后者当前文件数为 0。

| 资产 | 盘上证据（Windows 路径） | 能支持什么判断 | 状态边界 |
|---|---|---|---|
| ViTPose-L wholebody ONNX | `D:\models\vision\comfyui\detection\vitpose-l-wholebody.onnx`，1,234,579,166 bytes | 有一个可用于 133 点关键点候选的 ONNX 文件 | GPU 编译和全片候选观测 smoke；图形状 `(1,3,256,192)→(1,133,64,48)`，未测关键点质量。 |
| ViTPose-H wholebody | `D:\models\vision\comfyui\detection\vitpose_h_wholebody_model.onnx`（420,252 bytes）及 `vitpose_h_wholebody_data.bin`（2,548,958,740 bytes） | 外置权重形式的模型/数据文件存在 | 未验证二者匹配、ONNX external data 路径或可运行性。 |
| YOLOv10m 检测器 | `D:\models\vision\comfyui\detection\yolov10m.onnx`，61,659,339 bytes | 有人体检测候选 | GPU 编译和完整 251 帧检测 smoke：`(1,3,640,640)→(1,300,6)`；不是完整检测质量评估。 |
| 粗 3D pose | `D:\models\l3-motion-models\human-pose-estimation-3d-0001.xml/.bin`（326,618 / 10,115,064 bytes）；PyTorch 文件 `...\omz-3d\human-pose-estimation-3d-0001.pth`（20,509,788 bytes） | Open Model Zoo 粗 3D 姿态候选 | XML/BIN SHA-256 核对、GPU 编译；短片 2/3、全片 178/251 帧有粗姿态候选（全片含 1 帧多人歧义）；不是 SMPL(-X/H) 回归，未测 PyTorch `.pth`。 |
| 分割 | `D:\models\vision\comfyui\sams\sam_vit_b_01ec64.pth`（375,042,383 bytes）、`sam_vit_h_4b8939.pth`（2,564,550,879 bytes）、`sam2\sam2_hiera_base_plus.safetensors`（323,407,992 bytes）；另有 `ultralytics\segm\person_yolov8m-seg.pt` | 通用分割候选存在 | 不是 SAM-3D-Body；运行时、许可和动捕精度需另验。YOLOv8m-seg 许可/用途须按上游核验。 |
| 手部框候选 | `D:\models\vision\comfyui\ultralytics\bbox\hand_yolov8s.pt`，22,507,643 bytes | 有本地手部检测权重候选 | 非报告提到的 RT-DETR-Hand；未测，也不直接提供手掌接触点。 |
| 缺失项（以本轮两根目录的命名/类型盘点为限） | 未发现 RTMPose 权重、OpenPose IR、SMPL/SMPL-X body model、SMPL-X/H HMR checkpoint、SOMA-X / SAM-3D-Body、Kimodo/ARDY/MotionBricks 资产 | 不能声称这些模型已在本机落盘 | 文件名检索不是全盘语义保证；但 `D:\models` 的已知任务资产清单亦明确报告缺少 SMPL/HMR。需要使用前必须指定来源并独立验证许可、hash、配置和权重。 |
| ComfyUI Intel XPU 模型目录 | `D:\comfyUI\ComfyUI_Intel_XPU\ComfyUI\models\`：本轮 `find -type f` 计数 0 | 该目录当前没有可直接复用的模型文件 | 不代表 ComfyUI 安装/插件已完成运行测试；本轮没有 ComfyUI 进程。 |

**安装/运行状态分级**：①盘上存在（以上表格）；②运行环境存在（隔离 XPU 库目录存在；默认 Python 为 CPU-only）；③模型可加载（大多数未验证）；④原片 251 帧观测链已运行（正确性和全身重定向未验证）；⑤达到逐帧验收/生产（未验证）。不得跨级推断。

## 4. 文档之间的过时/矛盾结论，按证据校正

1. **XPU 前提反转**：`HANDOFF-动捕调研-20261119.md` §2.1 正文仍写“torch 2.13.0+cpu、无 XPU”，并据此建议不要走 torch-XPU；其 §0.5 修订 A 明确声明优先级更高且前提已变。`out/XPU_RESEARCH.md` 和 `out/HANDOFF.md` 记录了独立 XPU wheel、设备识别和算子/代理测试。校正为：**本轮独立 XPU venv 重新验证可运行；默认 `py -3.12` 仍是 CPU-only**。两句描述不同 Python 环境/时点，并不互相否定。
2. **“转换不再需要”过度概括**：XPU eager 可用只说明 PyTorch 的部分算子能在设备运行，不意味着具体第三方 checkpoint、自定义算子、动态 shape、后处理或精度均已验证。OpenVINO 仍是可选部署路径，不是已证明全面优于/无需 XPU。
3. **“RTMPose 主力 / 2–4 ms”证据不足**：盘上未找到 RTMPose 权重；`xpu_measured.txt` 的 0.16 ms 是“RTMPose-ish stem”代理；不能支持真实 RTMPose 全链延迟或 2–4 ms 总预算。应降为待测候选。
4. **“Kimodo / ARDY / MotionBricks 本机可跑”过强**：35 ms 证据来自通用 Transformer 代理，不是模型权重。代理规模的表述还不一致：smoke 脚本标题写 282M，`out/XPU_RESEARCH.md` 写 302M，而 `out/xpu_measured.txt` 没有附该测试的 stdout/参数计数；因此此处不把参数量当作已复核值。MotionBricks 的报告状态本身也是“需自写入口/未实测”。以上模型统一标记为“未在本机实测 checkpoint”。
5. **CPU 版本结论与 XPU 研究记录口径不同**：报告的 `2.13.0+cpu` 是本机默认环境；XPU 报告使用 `2.13.0+xpu` 隔离安装。核查时必须同时记录解释器完整路径、torch 版本、`xpu.is_available()`、驱动和 DLL 路径。
6. **OpenVINO 数字不能直接与 XPU proxy 横比**：OpenVINO 表中是报告所记的模型/量级任务；XPU bench 多为简化算子代理，shape、精度、预热和计时协议不同。没有同一权重、预处理、同步和重复测量前，不据此选“更快”后端。
7. **许可与生产状态**：catalog 中的仓库存在/许可标签、模型文件落盘、后端可用、L3 转换和生产验收是独立命题。特别是 SMPL-X 模型许可、NVIDIA Open Model 条款、数据集许可及商业可用性须按实际权重/用途逐项审查。

## 5. 模型 catalog 与原始证据路径

| 证据用途 | 原始路径 | 用法 / 注意 |
|---|---|---|
| XPU 能力、算子、局限及原始设备口径 | `/mnt/d/3D-test/out/XPU_RESEARCH.md` | 查 §1、§3–4、性能与原结论；报告中解释性结论需与脚本/日志区分。 |
| 设备安装约定和流水线候选 | `/mnt/d/3D-test/out/HANDOFF.md` | 查 §2、§3、§4；是执行建议，不等于每个模型已安装。 |
| 三组织候选、许可与适配审计 | `/mnt/d/3D-test/out/report.md` | 查 §2、§3、§4–5；远端仓库审计不能替代本机资产/运行验证。 |
| XPU benchmark 原始文本 | `/mnt/d/3D-test/out/xpu_measured.txt` | 具体逐项读数；和脚本一起理解测试对象。 |
| XPU 形状代理脚本 | `/mnt/d/3D-test/tools/xpu_bench.py`、`/mnt/d/3D-test/tools/xpu_smoketest.py`、`/mnt/d/3D-test/tools/xpu_ops2.py` | 核实 shape、网络是否简化、是否加载权重；复测时保存 stdout、退出码和解释器环境。 |
| 调研 HANDOFF（修订 A 与旧正文） | `/mnt/d/3D-test/HANDOFF-动捕调研-20261119.md` | §0.5 是后加修订，优先于旧 §2.1；§2.2 为 OpenVINO 报告值；§2.3 是本机资产摘要。 |
| 可机读研究 catalog | `/mnt/d/3D-test/whitebox-plugin/skill/bm-skills/references/motion-capture-research-evidence-20261119.json` | 研究候选与采集证据；不作为权重已安装/生产通过证明。 |
| 汇总候选表 | `/mnt/d/3D-test/out/models_catalog.csv` | 适合筛选候选；许可、组织命中、性能均需回看原始证据。 |
| 本机任务模型候选 | `/mnt/d/models/vision/comfyui/detection/`、`/mnt/d/models/l3-motion-models/`、`/mnt/d/models/vision/comfyui/sams/` | 文件清单见 §3；只读检查，不做加载或改写。 |
| Intel XPU ComfyUI 模型目录 | `/mnt/d/comfyUI/ComfyUI_Intel_XPU/ComfyUI/models/` | 本轮为空目录（0 个文件）。 |

## 6. 后续进入门槛（未满足前不标记“已通过”）

- **复现环境**：显式选定 Python 解释器；同时保存 `sys.executable`、`torch.__version__`、设备可用性/名称、驱动/运行时版本和 DLL 搜索路径。默认 Python CPU-only 与隔离 XPU 环境分开报告。
- **真实模型 smoke test**：为每个 checkpoint 记录来源、许可/用途、SHA-256、文件清单、config、实际输入输出 tensor shape、精度；用正式权重跑至少 1 张图和一段短视频并验证输出语义，不用结构代理替代。
- **可比基准**：同权重、同预处理/后处理、同 batch/shape/dtype、相同预热和同步规则；报告 compile/load 时间、稳态 p50/p95、峰值共享内存、质量指标和失败案例。OpenVINO / XPU / CPU 三方分开测冷启动与热推理。
- **CPU 责任边界**：先验收可复现的 CPU 几何、FK/IK、接触和烘焙；任何 GPU 加速必须与 CPU 输出在容差内一致，并验证无隐式 device copy/fallback。
- **许可门**：明确权重、代码、身体模型和训练数据许可及商业用途；目录名或 HF 可见不等于可商用。
- **L3 集成门**：骨架映射、单位/朝向、Action Slot 烘焙、源帧对齐、碰撞/穿透、支撑脚滑移、投影误差、逐帧 QA、可编辑 `.blend` 和人工视觉确认分别验收。现有 XPU/OV benchmark **不构成 L3 转换、技术通过、视觉通过或生产通过**。

**当前总判定**：本机有过 Arc B370 + PyTorch XPU 的真实设备/算子实验记录；默认解释器当前仍是 CPU-only。OpenVINO GPU 有全片观测实测（一次 wall time 48.58 s）；旧环境的模型算子基准不可直接比较。盘上有关键点/检测/粗 3D/通用分割候选，但没有已确认的 SMPL/HMR/生成式动作模型权重。现在足以做后续受控 smoke test 和同模型对照，**不足以宣称完整动捕链已落地或 L3 转换/生产状态通过**。
