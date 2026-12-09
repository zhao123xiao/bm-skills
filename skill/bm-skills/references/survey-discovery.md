# YOLO 查漏：补看哪帧，不替 Agent 填测量值

**适用：**有源视频的 M0 测绘。流程：全帧入同片库 → 向量初选、回写角色并导出关键帧 PNG → **原视频全帧 YOLO → 待查漏队列 → 独立原帧核对** → 在原有关键帧文档补测，或提出额外关键帧 → 测绘清单。纯文本任务没有原片，不调用本入口。YOLO 不替代第一个关键帧选择器，不改变运镜逐帧核对；也不作为盘点完成的判据。

## Agent 默认入口（Windows PowerShell）

在已配置 bm-skills 和 WeKnora 的主机，使用有 NumPy、ONNX Runtime CPU、OpenCV、Pillow 的 Python，PATH 需有 ffprobe、ffmpeg、docker；若使用非默认读库配置，加 `--env <wb-env.json>`，不要将令牌值放到命令或图内。权重不随包发布；目前只接受已核实的 640 输入、COCO80 头、SHA `89b526498a6d55f869a6ab52e3a2eb20ad45b3711c1f7de3dd9ca0b399dfd6d7` 的本机 YOLOv10m ONNX；未知导出或映射变化应报错，不能替换后沿用旧缓存。下例只读 tar10。`$out` 应在每次调用前设为全新目录：

```powershell
$py = (Get-Command python.exe).Source  # 本机已验证 Windows Python 3.12 CPU；勿指向 WindowsApps 别名
$S = 'D:\3D-test\bm-skills-release\bm-skills'; $T = "$S\tools\survey_discovery"
$cfg = 'D:\3D-test\pkg-20261203\tar10\video.json'; $manifest = 'D:\3D-test\pkg-20261203\tar10\pkg\manifest.jsonl'
$vid = 'D:\3D-test\白模视频\测试题\tar10.mp4'; $out = "D:\3D-test\out-comfy\survey-discovery\$([guid]::NewGuid().ToString('N'))"
& $py -B "$T\native_stage.py" --config $cfg --source $vid --frame-manifest $manifest --out $out
if ($LASTEXITCODE -ne 0) { throw '测绘查漏未完成，查看 activity-failed.json 或 run/failed.json' }
```

同一只读事务核对数据库内 `role=keyframe`、全部图像向量与本机缓存，按 `source SHA + 帧号 + 镜号 + PTS/时基` 绑定。已有关键帧可以**尚无**测量正文；帧包导出、库内初选、存在匹配的测绘记录是三件事。`has_bound_survey_record` 不是“这件物体已经量过”。现有工具一次只接收每关键帧最多一个已启用文本块；出现多个或角色/缓存不一致时报错，由操作方核对，不静默选一块。

**读结果：**`run/result.json` 必须为 `complete_review_candidates_only`；`run/supplement-queue.json` 的区域在同一镜头内最多覆盖 12 帧，用于工作量分组，不是稳定资产 ID。`selected_keyframe_check_inventory`＝原有关键帧查漏，`not_in_initial_selection_review_native`＝初选外补看，`unresolved_label_conflict`＝同一处有多个标签，未定类。零框不是零资产；0.25 是本模型候选分数线，不是尺寸容差。候选不改光线、相机、尺寸或 5% 门禁。对文字、窗/墙/柱、烟雾等无合适类别的内容仍需 Agent 系统扫查。

## 同一个任务，在隔离 ComfyUI 执行

选择 ComfyUI 时，上面 `native_stage.py` 命令加 `--prepare-only`；这一步**不算推理成功**。用同一 `$py` 签发本地登记，ComfyUI 本身可用既有独立解释器。不要对正在运行的主服务安装或重启节点。如下在控制台 A：

```powershell
$p = Get-Content -Raw "$out\prepared.json" | ConvertFrom-Json
$base = "$out\comfy-base"; New-Item -ItemType Directory "$base\custom_nodes" -Force | Out-Null
Copy-Item "$T\comfy\bm_survey_discovery" "$base\custom_nodes\bm_survey_discovery" -Recurse
& $py -B "$T\comfy_bridge.py" seal --job clip "$out\job.json" $p.job_sha256 --run-root "$out\workers" --out "$out\registry.json"
if ($LASTEXITCODE -ne 0) { throw '任务登记失败' }
$env:BM_SURVEY_REGISTRY = "$out\registry.json"; $env:BM_SURVEY_REGISTRY_SHA256 = (Get-FileHash $env:BM_SURVEY_REGISTRY).Hash.ToLowerInvariant()
$Comfy='D:\comfyUI\ComfyUI_Intel_XPU\ComfyUI'; $ComfyPy='D:\comfyUI\ComfyUI_Intel_XPU\.venv313\Scripts\python.exe'
& $ComfyPy -B "$Comfy\main.py" --listen 127.0.0.1 --port 8204 --base-directory $base --cpu --disable-auto-launch --disable-all-custom-nodes --whitelist-custom-nodes bm_survey_discovery
```

控制台 B（同样设置 `$py,$T,$out`，沿用 A 的目录和登记摘要；端口已占用时不要终止别的服务）：

```powershell
$pin = (Get-FileHash "$out\registry.json").Hash.ToLowerInvariant()
& $py -B "$T\comfy_bridge.py" submit --port 8204 --registry "$out\registry.json" --registry-sha256 $pin --job clip --cache-policy fresh --out "$out\dispatch"
```

UI 可打开 `tools/survey_discovery/workflows/discovery.ui.json`，同一 job 名、原片 SHA、全新 32 位十六进制 run ID 须与登记匹配；API 图 `discovery.api.json` 由工具填入这些值。成功须有匹配的 prompt 历史、worker 终态和队列 SHA，不是 `/prompt` 返回 200。也支持 `seal --cache clip <inference.json> <外部确认的SHA>` 再 `submit --cache-policy pinned_reuse`，复用与重推分开记账。测试完只退出自己的隔离进程。

## 原帧复核与模糊处理

- 独立观察者先盲看源片同一帧原生 RGB/PNG，不看框、模型名、超分或前一判词；统筹再对区。需补帧时用 `selection_draft.py --help`：需固定 job、result、独立观察原件、对齐判词和原生 PNG，产出**独立新文件**，不改原选择；正常 Agent 审阅和 `wb_keyframe_commit.py --dry-run` 后才可走原提交、补导 PNG 和同库回读流程。已选帧则复核原文档，不重复建帧；异类同框、遮挡/模糊不能判种类时写 `unknown`。
- 首选同镜相邻清晰原帧。若可读性仍差，可将去模糊/超分登记为可视辅助，`derived_view.py --help` 记录原片和 PNG SHA、帧号、裁剪坐标、倍率、模型 SHA 和输出 SHA。原片不能被替换，增强图不能进 embedding、实例测量、光照取样、5% 对比或独立投票。YOLO→SAM 同一提示链也不是独立第二票。
- 自动测量和独审对**同一条可见边**冲突时，第三 Agent 独立读原帧、在同一坐标系重测；两份独立原始证据同意才用相应结果。对象、边缘定义不同或原始像素仍无法辨认则保留分歧与 `unknown`；不因“二比一”还原被遮住的结构。

注意：既有 `wb_keyframe_commit.py --dry-run` 不会写库，但**会写本地** `keyframes.json` 和 `frame_to_keyframe.json`。仅验草稿时在隔离 `out_root` 的向量缓存副本上运行；不要覆盖工作中的本地索引输出。
