# 3060 端 WeKnora 接入与复测 · 2.8.0

## 给接手的 Codex

本任务只测 WeKnora。保持该机已适配的 ComfyUI、节点、模型和任务包不变。在仓库的 `skill/bm-skills` 或已验证的解压根目录运行。使用 Windows 本机 Python 3.10+、NumPy、Pillow。先运行 `py -3 -IB .\tools\verify_install.py`，核对 2.8.0 和载荷摘要。Git 检出请记录分支及 `git rev-parse HEAD`。本次使用 `codex/weknora-api-key-2.8.0`，主分支合并前请指定该分支。

用户在 Windows 环境变量提供 `BM_WEKNORA_API_KEY`。不要输出变量值、完整请求头、密钥文件、原始响应或完整环境。Key 仅需 `retrieve`、`ingest`、`manage_kbs` 且无 KB 白名单。管理能力涵盖同空间其他 KB，脚本只向本次新建的合成库写入。按目标空间提供 `BM_WEKNORA_EMBED_MODEL_ID`，该 ID 可以是字符串。主机管理员可从该空间的模型设置核实 `qwen3-vl-embedding-2b-int8` 的 ID。不要照搬另一空间的 ID。可另设 `BM_WEKNORA_EXPECTED_TENANT_ID`。

在 Windows PowerShell 运行下列命令。WSL 中的 Codex 可用 `powershell.exe -NoProfile -File <脚本的Windows路径> -Phase check` 调用，脚本从 Windows 进程或当前用户环境读取变量，退出后恢复进程设置。若有专用 Python，逐条附加 `-Python <python.exe完整路径>`。默认目录为 `$HOME\bm28-test`，改目录时四步都传同一个 `-Root`。

```powershell
$test = '.\tools\rtx3060\Test-WeKnora.ps1'
& $test -Phase prepare
& $test -Phase check
& $test -Phase first
```

`prepare` 在本地生成由当前测试配置指定数量的独立合成 JPEG 和清单。`check` 只读检查环境、帧包和 KB 列表，库尚未创建时会提示待建。`first` 自动创建隔离库，预检模型和标签地址，仅提交首帧。确认 `first.json` 中 `scope=one`、`pass=true`、`verified_originals=1`，并检查对应的 `receipts` 下有精确标签和 `caption_attestation.verified=true`。单帧任务到此结束。获准执行完整合成测试时继续。

```powershell
& $test -Phase full
```

`full` 会重新核对首帧，再逐帧上传并验证。随后测试文本、帧号、图片检索，构建和核对全量缓存，按三镜生成候选，回写测试用首尾帧并回读。生产视频仍由 Agent 根据画面选择。只回传版本、提交号、`first.json`、`handoff.json` 和必要的脱敏错误码。主机用仓库 `scripts/weknora/compare.py` 独立复算。主机对照结果、3060 验收和视觉签收分别记录。测试库由用户保留或另行处置。

## 实际视频

[配置表](../templates/bm-weknora.env.example) 只列变量，不加载 `.env` 文件。PowerShell 复测脚本提供域名和标签服务默认值。单独运行 Python 时请在当前终端显式配置。

```powershell
$env:BM_WEKNORA_MODE = 'api'
$env:BM_WEKNORA_BASE_URL = 'https://REPLACE_WITH_APPROVED_WEKNORA_HOST'
$env:BM_WEKNORA_LABEL_URL = 'http://host.docker.internal:3318/v1'
$cfg = '.\video.json'
py -3 -IB .\tools\wb_kb_ingest.py --config $cfg --dry-run
py -3 -IB .\tools\wb_kb_ingest.py --config $cfg --first-only
```

以 [视频模板](../templates/wb-video.example.json) 配置一片一库。帧包须带 `manifest.jsonl`，源 SHA、PTS、time base、从 0 开始的帧号和 `S01` 起的切点一致。`video_name` 始终作库名。`PROJECT_NAME` 只影响标签模型名。项目名的 ASCII 字母数字转小写，以连字符隔开，取前 32 位，空时为 `project`，再附原名 SHA-256 前 8 位。`LABEL_MODEL_NAME` 可覆盖推导结果。标签文字沿用视频 `label_prefix` 和补零帧号。主机固定描述服务从 `<<WB_LABEL:…>>` 取出标签。模型 ID 仅在管理员预注册并要求 KB 级 VLM 时设 `VLM_MODEL_ID`，每帧仍要求本地 inline 轨迹。预检返回的内部地址须与 `LABEL_URL` 一致，客户端只向同源 HTTPS 发送 Key。

首帧通过且任务允许全片写入后，逐条执行。任何非零退出码都先停止检查。

```powershell
py -3 -IB .\tools\wb_kb_ingest.py --config $cfg
py -3 -IB .\tools\wb_vec_query.py --config $cfg --text 'project subject' --frame 1 --top 5 --json
py -3 -IB .\tools\wb_vec_cache.py build --config $cfg
py -3 -IB .\tools\wb_vec_cache.py verify --config $cfg
py -3 -IB .\tools\wb_keyframe_candidates.py --config $cfg
# 审阅后生成 keyframes_selected.json
py -3 -IB .\tools\wb_keyframe_commit.py --config $cfg --dry-run
py -3 -IB .\tools\wb_keyframe_commit.py --config $cfg
```

- 只读恢复用 `wb_kb_ingest.py --verify-only --config $cfg`，按同一帧包重取严格回执。`one_frame.py` 也可在 API 模式按指定帧验证已有库，沿用 `--apply` 和 `--resume`，不用 `--login`。若有自定义 `label_prefix`，使用视频配置入口。首次提交前保存独占意图，遇到超时或 409 只接受身份完全相同的记录。意图存在但查无同一帧时，先人工核对服务端提交状态。不会自动删帧或重发。401/403 请检查 Key、空间与能力。`image_model_or_prompt_mismatch` 请核对主机模型配置。
- 输出位于 `BM_WEKNORA_OUT_ROOT/<视频名>`，默认 `~/.bm-skills/weknora/<视频名>`。`kb.json` 与 `receipts/` 按项目绑定。仅解析完成或返回向量仍需等待严格回执。核对持久化图像向量、实际处理轨迹、原图字节和主机同图直算余弦 ≥0.9999。上传并发按串行执行，单客户端请求限制为 1 或 2，主机上限保持 3。
- `wb_vec_query` 也接受 `--image`、`--shot`、`--skip-adjacent` 和 `--keyframes-only`。服务端最多召回 200 条，筛选后可能不足，分数只用于排序。缓存用每页最多 100 条的完整导出，与逐帧回执比对向量哈希。字节相同的 JPEG 复用首个向量，复用帧无独立文档。`info`、`refresh-index` 需在线。`survey_discovery` 的测绘文本快照仍由 host 执行。
- `weknora_domain.py` 的 `check/search/image-search/list/read/status/upload/metadata` 需提供同一库的 ID、名称或对应环境变量。通用上传的 `--metadata` 和 `--process-config` 接收 JSON 文件，`--file-name`、`--channel` 可选，`metadata --values` 接收标量字段 JSON 文件。通用上传仅报告提交状态。生产帧使用上面的严格流程。
- 显式 `BM_WEKNORA_MODE=host` 或完全没有 `BM_WEKNORA_*` 环境变量时，沿用主机 JSON、旧单帧探针和原配置。API 模式忽略 `WB_ENV` 和 `--env`。旧只读 MCP 可继续用于经验检索。跨版本旧帧库缺少 2.8 回执身份时仍按原流程读取，避免混写。
