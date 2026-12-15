# BM-07 / BM-08 发布包自检

以下三步用于检查解压后的包身份、实际程序入口和只读台账自检。它们不代表 Blender、画面质量或生产流程验收，也不证明 ZIP 的发行方身份。

## 运行前：安装工作流依赖

包内 `verify_install.py`、`review_journal.py` 和台账自检使用 Python 标准库。其他审核/媒体工具按需使用 Pillow 与 jsonschema；`prepare_measurement_package.py` 需要 Pillow（JPEG 编码），`light_probe.py` 需要 numpy，`scene_constraints.py` 需要 numpy + opencv-python。使用 Python 3.10 或更新版本安装：

```powershell
py -3.12 -m pip install "Pillow>=10" "jsonschema>=4.18" numpy opencv-python
```

## YOLO 查漏模块（视频测绘）

主机检测环境执行 `python -B -m unittest discover -s tools/survey_discovery/tests -v`；实片和实际 Comfy 回执仍需独立生成。运行说明见 `references/survey-discovery.md`。

## 三步核验

在包含 `bm-skills/` 解压目录的 PowerShell 窗口中运行：

1. 核对解压包版本戳与文件载荷：

   ```powershell
   py -3.12 .\bm-skills\tools\verify_install.py .\bm-skills
   ```

   成功时输出 `PASS bm-skills <版本>`、文件载荷数和汇总 SHA-256。也可进入 `bm-skills/` 后运行 `py -3.12 .\tools\verify_install.py`。

2. 检查包内审核台账程序的命令入口：

   ```powershell
   py -3.12 .\bm-skills\tools\review_journal.py --help
   ```

   成功时显示 `init`、`record`、`status`、`export` 子命令帮助。

3. 运行包内测绘失败台账的只读正反例：

   ```powershell
   py -3.12 .\bm-skills\tools\measurement_failure_ledger_selfcheck.py
   ```

   成功时各项输出以 `PASS:` 开头。只有需要核对 Ocean Piano 项目证据时才另传 `--project <项目目录>`；该路径不是随包提供的内容。

## 缓存与摘要范围

`VERSION.json` 自身不纳入文件载荷摘要。构建器和包内核验器一致地忽略任意层级中相对包根路径包含 `__pycache__` 或 `.pytest_cache` 的文件，以及后缀为 `.pyc` 的文件；其他文件均纳入摘要。空目录不作为文件载荷计算。

摘要算法：将每个 payload 文件的相对路径写为 UTF-8，将文件内容计算为小写 SHA-256 十六进制串，再按相对路径的 Unicode 字符串升序排列。逐项拼接 `路径 + TAB + 文件SHA256 + LF`，对所得字节流计算 SHA-256。`VERSION.json` 使用 UTF-8、无 BOM、键排序、无多余空格、末尾一个 LF；仅包含 `version`、`built_at_utc`（ISO-8601 UTC，`Z` 结尾）和 `payload_sha256`。

包内自检能发现相对该版本戳发生的文件增删或内容变化，但版本戳与文件同在 ZIP 内，不能认证发行方，也不能抵御同时伪造文件和版本戳的重打包。需要独立来源校验时，应将 ZIP 的 SHA-256 从可信且独立发布的渠道取得，再用 `Get-FileHash -Algorithm SHA256 <ZIP路径>` 比对；该值也可与可信渠道公布的 `VERSION.json` 内容交叉核对。

## 外部 quick_validate

`quick_validate` 由宿主或技能安装环境提供，不在此包内，也不是上述三步的一部分。安装后按宿主记录的命令对已安装的 `SKILL.md` 执行，并保留完整输出和退出码。包内自检通过不代表外部 `quick_validate` 通过。

## 2.5.0 清单预演回归

`python tools/scene_manifest/check_regression.py --root <资源根目录> <单镜清单> <多镜清单>`：只读验证两份真实清单，分别变异源哈希、关键帧 PTS、运镜覆盖、镜段、实例和视觉签收字段，多镜变焦再删一条焦距键，要求基线通过、每个坏样本以指定原因被拒。此检查不渲染、不签发 Q0/Q1；变焦和硬切运行时表现要在实际 Blender 工程内复开核对。

## 3060 执行端（2.5.1）

标准库合约回归：`python tools/rtx3060/tests/test_worker.py`（合成控制不等于推理）。只有独立的笔记本测试 ZIP 含两个实际三帧视频；按 `tools/rtx3060/START_HERE_先读.md` 测。主机收回 `returns/` 后，用发出前保存的原包 `worker.py verify`（校验绑定、状态及输出；不会执行回传 Python）。低置信度/失败单独报告。没有目标卡回执前不得写“3060 已推理”。


## 2.6.0 严格容差与 WeKnora 域名接入回归

```powershell
py -3.12 -B -m unittest discover -s .\tools\tests -v
py -3.12 -B -m unittest discover -s .\tools\survey_discovery\tests -v
py -3.12 -B -m unittest tools\rtx3060\tests\test_worker.py -v
```

6 个数值门测试覆盖精确 `5.00%`、小于/大于边界、浮点窄舍入、零基准和非有限数；域名回归覆盖 HTTPS/loopback、远端 HTTP 拒绝、跨域凭据拒绝、重定向失败和精确 KB 身份。没有本机授权令牌时，只跑模拟回归，不把公网连通说成现场 WeKnora 认证成功。

Windows 端（不能在 Linux shell 中用实际 NVIDIA 硬件结果代替）运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\rtx3060\Read-AdaptationPrompt.ps1
```

只有脚本当场识别到真实 NVIDIA RTX 3060 才会输出自适配提示词；该行为不执行模型。Claude Code endpoint 配置脚本解析可静态检查；真实笔记本联通必须由 RTX 3060 用户安全取得只读 MCP token 后在该设备上运行 `Configure-WeKnoraMcp.ps1`，并用 `/mcp`/目标知识检索回执确认，不能由本机模拟冒充。`Get-WeKnoraHeaders.ps1` 的 DPAPI 路径可用无意义测试 token 在 Windows 隔离临时目录回归，不接入远端。用户令牌、实际源视频、Blend 工程、隐藏密钥和客户数据不得用于测试。

## 2.6.1 whitebox3d 换机安装回归

见 [whitebox3d 安装/复测说明](comfyui/README.md)。先验证包，再授权联接并重启本机 ComfyUI，执行 `python comfyui/verify_whitebox3d.py --port 8188 --smoke`。核对的是 20 个注册名、便携版标记、真实提示词执行和独立合成测试产物；不能据此声称动作/显卡/L3 验证通过。

## 2.6.2 帧描述路由回归

在解压出的技能根执行 `py -3 -B -m unittest discover -s tools/tests -p test_frame_caption_gate.py -v`。正例必须是原图、准确占位标签及真实图像向量；反例包括真实 VLM、背景 Wiki、错标签、缺失执行轨迹、自动 OCR 与缺少标记。操作顺序见 [3060 单帧测试](tools/frame_write/README.md)。

## 2.8.0 WeKnora API 工作流

Windows 接手步骤见[四阶段测试](references/weknora-api.md)。在 Git 仓库根目录执行 `python -B -m pytest -q tests/test_weknora_roundtrip.py skill/bm-skills/tools/tests` 可离线复核。回环测试用模拟数据、真实 CLI 和回执校验器，包含跨库拒绝、409、超时、重复帧、分页漂移、配置错误、首帧失败和篡改回执。

2026-12-15 在维护主机的隔离 WeKnora 应用、独立 PostgreSQL 与 Redis、真实 Qwen3-VL-Embedding-2B INT8 GPU 服务上使用合成 JPEG 实测。应用镜像为 v0.9.0-migfix-bm25-stage。临时 Key 具备 retrieve、ingest、manage_kbs，未开启 full_access，无 KB 白名单。成功自动建库，逐文件 inline 标签可用，无需 KB 级 VLM。第一次模型缺少图像提示词，余弦 0.945314，严格回执拒绝。校正测试模型后使用新隔离库，首帧通过再扩到全片。主机已新增模型配置预检。

- 230 个独立原图的 SHA、描述轨迹、2048 维持久化向量全部核验，最低直算余弦 0.9999999535。文本、帧号、图片检索都有 image_vector 命中。
- 每页 100 条，三页共 230 个向量。三镜分别得到 40、37、27 个候选。测试选取 6 个镜头边界，写入、回读、刷新缓存和再次核验成功。合成镜头边界由夹具指定，向量最大跳变未命中全部边界。
- 同一测试库通过 host 直接读库复算，候选帧、覆盖区间和逐帧分配的联合 SHA-256 均为 `9882c12a7af37b91f9849f2571865eeac6e9ba4eb82cb18e721acaf88b9cb535`。临时 Key 已通过删除 API 撤销，临时容器已移除。
- 维护主机上的正式域名已检查缺 Key 的拒绝响应、代理配置及主机内部依赖。正式空间的授权读写和 RTX 3060 实机验收等待对应机器回传。未进行生产素材或视觉签收。
