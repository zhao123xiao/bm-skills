# BM-07 / BM-08 发布包自检

以下三步用于检查解压后的包身份、实际程序入口和只读台账自检。它们不代表 Blender、画面质量或生产流程验收，也不证明 ZIP 的发行方身份。

## 运行前：安装工作流依赖

包内 `verify_install.py`、`review_journal.py` 和台账自检使用 Python 标准库。其他审核/媒体工具按需使用 Pillow 与 jsonschema；`prepare_measurement_package.py` 需要 Pillow（JPEG 编码），`light_probe.py` 需要 numpy，`scene_constraints.py` 需要 numpy + opencv-python。使用 Python 3.10 或更新版本安装：

```powershell
py -3.12 -m pip install "Pillow>=10" "jsonschema>=4.18" numpy opencv-python
```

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
