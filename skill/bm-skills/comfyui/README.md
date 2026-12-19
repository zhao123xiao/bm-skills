# whitebox3d：从 GitHub 安装到本机 ComfyUI

此目录附带可执行的插件源码，**不需要另找“18 节点原包”**。便携版 **0.3.1** 源自制作机 **0.3.0**（源文件 SHA-256：`184ddd79bc28cda16344f3bb37bdc8c880d1a78d39fc3533fd47daf6c8a6da25`）；保留其 20 个注册名和连线接口，**不是**对历史 18 节点原件的恢复。17 → 18 加了 `WBSanitizeKeypoints`，18 → 20 加了 `WBVecCache` 和 `WBVecQuery`。`WBKeyframes` 仅供旧图回放，不用于生产选帧。

**先选任务：** 3060 只跑派发的动作 smoke / observe 时，用任务包自己的 `bm3060`；不需要 whitebox3d。只有要用 `WB…` 制作节点时才安装本插件；安装插件不改变 worker 身份，不自动配置模型、WeKnora 或 L3。

## Windows：首次安装 / 以后更新

1. 把 [仓库](https://github.com/zhao123xiao/bm-skills) 克隆到 **ComfyUI 之外的本地目录**。已有此仓库的 `main` 检出就直接在仓库根执行 `git pull --ff-only origin main`，不用再克隆。若有未提交修改或正在使用旧标签，先保留原目录，另作干净检出；不要强制重置。

   ```powershell
   git clone --branch main https://github.com/zhao123xiao/bm-skills.git
   cd bm-skills
   ```

2. 经本机所有者同意，在仓库根执行以下命令。输入**正在使用的那一套** ComfyUI 目录（包含 `main.py` 和 `custom_nodes`，也支持 Portable 父目录）。安装器在 `custom_nodes` 中创建本地 NTFS 目录联接，不改驱动、不装包、不覆盖已有插件，不需将整个 Git 仓库放进节点目录。

   ```powershell
   $comfy = Read-Host "ComfyUI directory"
   powershell -NoProfile -ExecutionPolicy Bypass -File .\skill\bm-skills\comfyui\Install-Whitebox3d.ps1 -ComfyRoot "$comfy"
   ```

   同一路径重复执行是无操作；若已有实体目录或指向其他版本的链接，脚本会停止。先备份并将旧插件移到所有 `custom_nodes` **之外**，再执行；只改名仍可能被重复加载。若从版本 ZIP 安装，完整解压并保留 `bm-skills` 根目录（不要只复制节点文件），运行里面的 `comfyui\Install-Whitebox3d.ps1`。不要移动已链接的仓库。Linux/macOS 可用目录符号链接将同一 `whitebox3d` 目录挂到本机 `custom_nodes/whitebox3d`。

3. 用笔记本**原有的 NVIDIA 启动方式**重启 ComfyUI（不要复制 Intel/XPU 的启动参数）。在同一台机器运行下面的检查；`8188` 换成启动日志里的实际端口。`py` 是 Windows 的 Python 启动器；没有它时用本机 Python 3，Portable 也可用自己的 `python_embeded\python.exe`。

   ```powershell
   py -3 .\skill\bm-skills\comfyui\verify_whitebox3d.py --port 8188 --smoke
   ```

   第一项检查 `/object_info` 的**准确 20 个注册名、来源模块和便携版标记**；第二项在空队列提交 `WBLightProbe` 实际工作流，检查本机助手读出的 16×16 合成灰阶图、中位数和输出报告。检查只访问 `127.0.0.1`，不下载模型、不访问知识库。打印的临时目录含可核验的小型产物。不能把两项通过写成 3060 CUDA、动捕、L3 或 Q0/Q1 通过。

4. **以后更新只需**在该仓库运行 `git pull --ff-only origin main`、重启 ComfyUI、重跑检查。联接始终指向仓库；`git pull` 不会热更新已经在运行的 Python 进程。要回退，停用此节点、保留当前工作，改用对应历史检出/ZIP 并重新指向它；删除联接不要递归删除仓库。

## 本机依赖

| 要执行的功能 | 需要的条件 |
|---|---|
| 注册节点 / 灯光 smoke | 可启动的本机 ComfyUI（torch、NumPy）、Pillow；不需要模型或显卡推理 |
| 拆帧、切点、几何、逐帧差异 | FFmpeg + ffprobe 在 PATH；相应的 Python 环境有 Pillow、NumPy、带 SIFT 的 OpenCV。帧包与 JSON 的路径应指向本机真实输入 |
| prefab、导入、渲染、相机落地 | 辅助源码随包提供，Blender 另装；`WHITEBOX3D_BLENDER` 指定可执行文件或将 `blender` 放在 PATH |
| COLMAP | `WHITEBOX3D_COLMAP` 指向可执行文件或将 `colmap` 放在 PATH；此包装走 CPU，不承诺 CUDA 加速 |
| 向量缓存 / 检索 | 使用同版本 skill 的工具；提供本机的 `video_config`、`WB_ENV` 或 `env_json` 及所需服务权限。只读远程 MCP **不是**写入、embedding 或数据库直连能力 |
| 旧 `WBKeyframes` | 回放时才需兼容的 OpenVINO 环境和 `WHITEBOX3D_LEGACY_OV_MODEL`；旧节点默认 OV GPU，不等于 NVIDIA CUDA。正常生产不要为它下载权重 |

Cycles 的 `WHITEBOX3D_CYCLES_DEVICE` 默认 `AUTO`：仅从 Blender 实际枚举到的后端选取（先 OptiX/CUDA），没有可用后端则用 CPU。要验证 3060 而不接受回退，在启动 ComfyUI 之前设置 `$env:WHITEBOX3D_CYCLES_DEVICE="OPTIX"`（或 `CUDA`）；找不到指定设备即失败。日志/渲染元数据记录所选后端。提供已有 .blend 时保留其活动相机、灯光和世界；只从 manifest 做诊断预览时才创建示意灯光与机位。

子工具默认用启动 ComfyUI 的 Python；如需独立环境，启动前设置 `WHITEBOX3D_PYTHON` 为该解释器的绝对路径。默认写入本机 ComfyUI 输出目录下的 `whitebox3d`；可用 `WHITEBOX3D_OUTPUT` 指定输出根。输入文件由任务明确提供；旧工作流中保存的绝对路径仍须替换。插件可读写本机文件并启动受信任的本机工具，**仅在受信任的本机 ComfyUI 和工作流中使用，不要将这组节点开放到公网**。本包不提供客户素材、测绘工程、L3 角色、凭据、模型权重或第三方二进制。

## YOLO and SAM score diagnostics

For an explicitly supplied low score review queue, the optional diagnostic-only node is in [`bm_score_diagnostic`](bm_score_diagnostic/README.md). It runs YOLOv10 ONNX on CPU and SAM ViT-B on the explicit `sam_device` (default `xpu`) for each listed source frame and the same indexed candidate frame, checks paired PTS and time base, and records native RGB hashes, boxes, masks, weights, workflow, each actual device, ComfyUI prompt ID, and history references. XPU selection fails without CPU fallback when XPU is unavailable. A project-configured score mean may trigger human review. It never releases a candidate and never replaces full-frame Q0/Q1 review or user visual approval. SAM and YOLO are localization evidence only.
