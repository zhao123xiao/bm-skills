# RTX 3060 新主机适配

**2.8.0 API Key 测试任务** 请直接打开[四步接手说明](../../references/weknora-api.md)，在 Windows 运行 `Test-WeKnora.ps1`。保留已有模型和 ComfyUI。以下旧单帧探针和动作任务仍按各自范围执行。

**如果分派的是“单帧知识库写入复测”，先读 [FV-03 操作与停机条件](../frame_write/README.md)。** 用 `one_frame.py`：描述只走 `whitebox-label-stub`，图像向量由主机真实 Qwen 计算。不要用网页上传，不要把一帧任务扩为整片。

动作诊断只用本任务包的 `bm3060`；不是缺少 whitebox3d 就不能运行。获准使用制作节点时见 [当前可拉取的 20 节点插件、安装与复测](../../comfyui/README.md)，不要再找历史 18 节点包。

在安装、改动 ComfyUI 或下载模型前，在 Windows PowerShell 运行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\Read-AdaptationPrompt.ps1`。只有检测到此电脑的实际 GPU 为 RTX 3060/3060 Laptop GPU 时，脚本才会显示 `PROMPT_3060_SELF_ADAPTATION.md`。先按提示词只读盘点；默认 task-pack worker 模式，不得擅自升级为主制作机。用户没有给此机授权的 L3 时不得猜骨架或宣称完成接入。

WeKnora HTTPS/MCP 使用方法和模型/环境占位见随包 `PROMPT_3060_SELF_ADAPTATION.md` 与 `weknora-mcp.example.json`。Claude Code 可运行 `Configure-WeKnoraMcp.ps1` 在目标机本机安全注册已发布的只读 endpoint。管理员需另外安全提供端点 token；示例文件和任务 ZIP 都不包含 token。本机配置后必须在真实 Claude Code 会话以 `/mcp` 检查连接，再进行知识检索。

# RTX 3060 角色动作工作包 · v1（Windows / ComfyUI）

**交给笔记本上的执行者：** 这是本地离线传递的诊断包，有两个来自开发素材的 3 帧短视频。先验证 ComfyUI → 解码 → 回包，再测试真正的 CUDA 单人/双人二维关节观测。无需账号、SSH 或本机 WeKnora。没有打包整套 ComfyUI、Python、权重或 L3 工程；先准备依赖，运行时不自动下载东西。不向默认 8188/8189 队列投任务。

## 从零开始

1. 在 Windows 10/11 笔记本准备官方 **ComfyUI Windows Portable 的 NVIDIA 版**；从官方安装页选适用于本机显卡驱动的版本，解压到普通本地目录（例如 `D:\ComfyUI_windows_portable`）。该层应同时有 `python_embeded\python.exe` 和 `ComfyUI\main.py`。如需初始化或排查驱动，先按官方说明正常启动一次并关闭。无需安装第三方节点包。发行说明：`https://docs.comfy.org/installation/comfyui_portable_windows`。
2. 完整解压本 ZIP（不要从资源管理器的 ZIP 预览中运行），进入 `BM3060-test`。双击 **`01_smoke.cmd`**，提示时粘贴上面的 portable 根目录。它只用 CPU 跑真实 ComfyUI 技术链，不加载模型；成功显示 `transport_only`。如电脑缺依赖，保留失败结果或报错，不要在别的 Python 环境盲装包。
3. 要跑**真实动作观测**，把 Comfy-Org 的 `sdpose_wholebody_fp16.safetensors` 放到 `ComfyUI\models\checkpoints\`。只认文件名和 SHA-256 均匹配的原件：`63d01f9a7494560693b24767f4469d59c9d3266b31ff0a253e74d1e611442721`，1,916,645,792 字节。官方文件：`https://huggingface.co/Comfy-Org/SDPose/blob/main/checkpoints/sdpose_wholebody_fp16.safetensors`。按原项目许可获取；本包不分发权重。需要含核心节点 `SDPoseKeypointExtractor` 且支持有框输入 `bboxes` 的 ComfyUI。旧版缺节点会阻断，不会悄悄换模型。
4. 双击 **`02_observe_solo.cmd`**。成功后再试 **`03_observe_duo.cmd`**。第一次不要两项同时开。使用 NVIDIA CUDA；观察节点必须看到 RTX 3060，CPU、Intel 或其他卡一律不能冒充。诊断准入要求可用系统 RAM 至少 9.14 GiB、CUDA 可用显存至少 4 GiB；不是“6 GB 一定跑得动”的承诺。请先保存自己的工作。设备不够、错误或非有限值会保留失败，不自动重试/降精度。两人样例有预先给定的可见区域、按框依次推理，不是自动跟踪成功，也不保证肢体不可见部分正确。
5. 把 **`returns\` 下的 ZIP 原样发回**，成功和失败都要。回包带状态、源/任务摘要、运行 ID；成功还含独立队列 prompt ID、设备/版本、原帧/时刻与像素空间观测。无需发送模型、工作目录或登录信息。若连 Python 都没有或路径选错，尚未产生回包，发窗口中的报错即可。图形工作流在 `workflows\*.ui.json` 供查看，执行用同目录 `*.api.json`；不要在已有的普通服手动连跑：节点要求当前任务包的源文件、端口及唯一运行目录，缺上下文会拒绝。

## 样例、输出和限制

- `solo`：亚当斯一家开发片 f7–9，25 fps，缩为 480×260。`duo`：海上钢琴师 f110–112，25 fps，640×272。未裁切，原始与包内帧号、时基、源片/片段摘要、每帧每人框及演员 ID 在各自 `jobs/*/job.json`。人物框是为诊断手工提供的，不是目标检测或身份追踪真值。只传短片，不传整部原片。
- `diagnostic_2d_observations` 只指在指定框里得到了有限数值；有低置信度标记时为 `needs_review_low_confidence`，需回看原帧。字段为工作画幅、左上原点的二维像素 `(x,y,score)`，除以工作尺寸再乘原画幅才能换算原像素。`body_joints_score_ge_0_30` 是诊断计数，**不是**准确率、关节可见性证明或 Q1 阈值。不能由这些点推出世界坐标、根位移、真实接触或可直接套 L3 的 FBX。
- `transport_only` 不需要权重，不含任何动作；`blocked_or_failed` 无可用动作。出现 NaN 不归零、不忽略坏人/坏帧，不将另一批成功算进原作业。首次遇到流程启动错误看本机 `runs\<run_id>\comfy.log`；包不自动收集完整主机日志。退出时只结束本次启动的 ComfyUI 进程。
- 本版只执行 `diagnostic_only`。正式任务必须等待主机独立 Q0、固定人员/时轴并另验接口；本包不会导入 L3、生成视频、写知识库或签 Q0/Q1。不要把本测试路径当成真实 3D 动捕、已完成的新片冷启动或已通过的生产方案。
- 回包入站复核（主机 Python 标准库，不解压执行返回物）：`python worker.py verify --job-dir jobs/solo --return-zip <返回的ZIP>`。`duo` 使用 `jobs/duo`，必须用发出前保留的原包核对。SHA/回执用于防误用，不是远程硬件签名。
- 高级：可用 `powershell -File .\run_job.ps1 -Mode observe -Job solo -PortableRoot D:\ComfyUI_windows_portable`，或设置本地 `COMFY_PORTABLE_ROOT`。默认创建仅监听本机的隔离服务器 `127.0.0.1:8217`，端口占用就停，不重启其他服务。模型放置路径可在 CLI 用 `--checkpoints <目录>` 明确指定；不改变现有模型配置。

**可选准备权重**：先建好官方 portable 目录。如不希望自己下载文件，可显式执行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\prepare_model.ps1 -CheckpointDirectory "D:\ComfyUI_windows_portable\ComfyUI\models\checkpoints"`。仅从上述官方地址下载、校验后移动，不覆盖同名文件；追加 `-CheckOnly` 只读校验，不联网。包内没有安装驱动、执行第三方安装器或自动清理模型的脚本。
