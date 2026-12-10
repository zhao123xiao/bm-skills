# WeKnora 单帧入库测试（3060 Windows）

仅限获准的项目写入者。原始 JPEG 和源帧信息由 3060 发送到本片的 WeKnora；生成图像向量的是 WeKnora 所在主机的 INT8 Qwen3-VL-Embedding-2B GPU，不是 3060，也不是公网 API。只检查 `image_vector`。本片写入不使用云 VLM；本机的固定标签应答只给图像提供可追溯的名称，不用于视觉描述或测绘。固定命名/图片处理覆盖仅作用于本次文档。主机没有向笔记本提供数据库、embedding 服务或管理员令牌。

## 第一次：交互式 PowerShell

1. 使用完整且已校验的本片帧包（`manifest.jsonl` 和 `frames/all-frames`）；不要重新抽帧或缩放。把库 ID、名称、总帧数和本次允许的帧号换成管理员实际交付的信息，库名不包含书名号。`--package` 指向帧包目录，`--out` 放在帧包外。
2. 在仓库根执行以下三条中的第一条。只读预检必须先通过；会在**本机交互终端**提示输入这位用户自己的 WeKnora 邮箱和密码。密码隐藏且不保存，不要发给 Agent 或写入命令。已经有私下发放的本片 retrieve + ingest API Key 时可去掉 `--login`，使用隐藏输入框。MCP 的**只读** token 不能代替 REST 写权限。不要使用管理员密钥。

```powershell
$cli = '.\scripts\frame_write\one_frame.py'
$job = @('--package', '<帧包绝对路径>', '--kb', '<本片库ID>', '--name', '<本片库名>', '--frame', '1', '--total', '133', '--out', "$env:USERPROFILE\bm-frame-receipts", '--login')
py -3 -B $cli @job                  # 无写入；核对单帧 SHA 和服务
py -3 -B $cli @job --apply          # 用户同意后，只提交这 1 帧
py -3 -B $cli @job --resume         # 仅在超时、断线或待解析时用，不会重复上传
```

`frame=1` 是零基第 2 帧；只有服务端允许的帧可用于本探针。客户端检查编号连续、该帧的文件与字节数、原图 SHA、PTS、time_base 及镜号，只发所选 JPEG。相同身份的已存在条目只续查；同帧号/同名不同身份，或同内容跨帧导致的 409，停止并人工核对，不删除/覆盖。请使用同一份输出目录，不要同时启动两个上传作业。流程不会自动提交整片。

成功必须看到 **`PASS: original SHA-256, persisted image_vector[2048]`**，拿到 `knowledge_id` 和 `.receipt.json`（内含库内向量及摘要）。`knowledge_id`、HTTP 200、解析完成、图片命中或本地重算向量本身均不算通过。服务端按登录人向 WeKnora 验证本片及原图读取权限，核对落库的文档、图像块、2048 维向量，并下载同一原帧校验 SHA；用相同 prompt 直调主机模型比较，要求余弦 `>=0.9999`。`202` 是待处理，若持续缺向量则保留 state 文件并排查服务端。`401/403` 联系知识库所有者核对账号、空间及库权限；看到“不匹配/冲突”立即停，不要另建库或重复提交。对外回报只给帧号、SHA、文档 ID、维数和余弦，不传凭据、原图或整份向量。

## 可选：Agent 以本机 stdio MCP 调用

另行私下配置有本片读写权限的 API Key 文件，仅限 Windows 当前用户读取，放在项目与 Git 之外。客户端已有自己的 API Key 管理方式则直接复用；没有密钥可以先用上面的 `--login`，不必等待 MCP。可在本地 MCP 客户端配置 `command` 为本机 Python 3.10+ 的**绝对路径**，`args` 为以下独立参数（逐项替换，路径含空格不要再拆分）：

```text
-B  <仓库>/scripts/frame_write/mcp_stdio.py
--package <帧包目录> --kb <目标库ID> --name <目标库名>
--frame 1 --total 133 --out <独立回执目录> --credential-file <仅本机可读的API-Key文件>
```

三个工具不收任意路径、URL、模型、SQL 或库参数，部署时固定范围：`frame_preflight` → 经用户确认 `write_one_frame` → 按需 `resume_frame_receipt`。客户端须显示写入审批；不要设置自动批量写入。此 MCP 不取代原有的只读项目知识 MCP。插件安装、CUDA 和 L3 与此探针无关。

## 服务端维护边界

`receipt_service.py`、`receipt_view.sql`、`nginx-location.conf` 和 `label_service.py` 是现有部署的实现，不是给笔记本运行的。原图走原生 WeKnora HTTPS 上传认证；新路由只允许读、每次验证 KB 和文档权限。只读数据库账号仅能读取固定租户/视频/探针帧的图像向量视图，不能读基表或写入。标签服务只映射到服务机回环，数据库、模型端口均不对外开放。不得把项目身份、数据库配置或任何 token 复制进公开仓库。在新服务实例上需管理员单独部署；本工具不会自动重配公共域名或新建知识库。
