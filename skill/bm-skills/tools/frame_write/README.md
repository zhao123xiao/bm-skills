# FV-03：3060 单帧远端入库与路线核验

> 新建视频库和合成测试见 [API 模式](../../references/weknora-api.md)。API 模式下单帧脚本使用环境变量和通用回执，不传 `--login` 或 `--credential-file`。以下固定项目探针用 `BM_WEKNORA_MODE=host`。

3060 是**上传端**：只发已校验帧包的原始 JPEG；不用在笔记本安装 Qwen，不要把它的 localhost 当作服务主机。必须把下面两件事分开：

| 环节 | 实际执行者 | 通过条件 |
|---|---|---|
| 帧描述（占位） | WeKnora 主机上的 `whitebox-label-stub`，同一个脚本按每帧标记返回固定名 | 只允许 FV-03 的 `<前缀><零基帧号>`，不得调用 DeepSeek/其他真实 VLM、OCR 或让 Agent 猜描述；不为每帧安装/启动新模型。 |
| 图像向量（真实） | 主机 GPU 上 `qwen3-vl-embedding-2b-int8` 读取原图及 `Represent this image.` | 只认可原图 SHA 对应的、库中持久化的 `image_vector[2048]`；与主机同图直算余弦 ≥0.9999。标签文本、摘要、假向量均不算。 |

这仅约束全帧入库，不限制之后对关键帧做经授权的视觉测绘或独立审核。网页默认上传和普通文档上传不是本探针；即使已有向量，走过真实视觉模型也不合规。只读规则 MCP 不用于写入。

## 只测试一帧

- **Git 检出**：从仓库根执行 `py -3 -B .\scripts\frame_write\one_frame.py`（兼容入口）。**独立 ZIP**：进入解压后的 `bm-skills` 根，执行 `py -3 -B .\tools\frame_write\one_frame.py`。两者是同一实现。没有 Python 启动器时使用本机实际 Python 3.10+。不要去另一个旧技能安装目录找脚本。
- 交互式 PowerShell 设置 `$cli` 为上述对应路径，`$pkg` 为含 `manifest.jsonl` 的帧包。用任务交接中的真实库 ID、库名、帧号及总数；下面数字仅为单帧复测示例。

```powershell
$job = @('--package', $pkg, '--kb', '<本片库ID>', '--name', '<本片库名>', '--total', '133', '--frame', '1', '--out', "$env:USERPROFILE\bm-frame-receipts", '--login')
py -3 -B $cli @job               # 只读预检；失败即停
py -3 -B $cli @job --apply       # 预检通过且已经获准才执行一次
py -3 -B $cli @job --resume      # 待解析、断线或已有 knowledge_id 时只续查，不发新图
```

`--login` 由有片库写权限的用户在本地交互终端输入；不要把密码给 Agent。已有单片授权的 WeKnora API Key 文件时，可用 `--credential-file <路径>` 代替 `--login`；文件仅该用户可读，放在 Git、帧包和回执目录之外。也可使用 `mcp_stdio.py` 的 `frame_preflight` → 经批准 `write_one_frame` → `resume_frame_receipt`，不要让 MCP 自动批量写入。

## 不能回退的条件

预检会检查占位服务端点、embedding、片库配置。若提示 `kb_wiki_enabled_or_unknown_no_upload`，当前 WeKnora 会在文档入库后另行生成 Wiki；这不是帧描述，也不能当作“未调用 LLM”。请项目负责人决定是否单独关闭该片库**以后的 Wiki 自动处理**或改用获准的隔离测试库；3060 不改配置、不给默认上传开例外。自动打标开启、占位服务不可用、标签缺失/冲突、同一帧 SHA 冲突或权限不足同样停止。不要覆盖旧 Web 记录，不重建帧包。

## 如何报告

成功时新版输出 `Caption verified: whitebox-label-stub -> <预期标签>` 和 `PASS: original SHA-256, persisted image_vector[2048]`。`.receipt.json` 同时绑定帧、SHA、PTS、knowledge_id；`caption_attestation` 来自 WeKnora 对该文档保存的固定端点配置、**本次已完成的图像处理轨迹及实际生成的描述内容**，不是信任客户端自己声明。还须证明 OCR 关闭，未派发摘要、Wiki、问题、图谱或自动标签任务。缺轨迹/读权限不判通过；若已有多次解析尝试，本单帧探针要求人工核对较早尝试，不用最后一次覆盖历史，也不自动重发。只回报复测结果、帧号、SHA、标签、文档 ID、维数和余弦；不回传密钥、原图或完整向量。一次通过不能代表其余 132 帧、Q0/Q1 或 L3 通过。
