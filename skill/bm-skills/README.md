# bm-skills 2.8.0

本仓库发行 Codex/Claude Code 可读取的 bm-skills 白模生产技能、工作流协议、验证脚本和 RTX 3060 适配入口。只包含 skill 文件和机器无关的示例；不包含视频、客户文件、L3 Blend、模型权重、令牌或可恢复任务输入。2.7.0 新增带断点校验的压缩场景状态，以及逐帧解码验证的紧凑审核帧包。

[安装 whitebox3d 制作节点并验证（Windows/3060）](comfyui/README.md)。如果只跑动作 worker 的诊断包，不需要该插件。

[3060 单帧原图写入 / 占位描述与真实向量核验](tools/frame_write/README.md)（独立 ZIP 即可执行）。

## 安装

克隆仓库后，技能根在 `skill/bm-skills`（不是仓库根）。若使用 Release 中的 `bm-skills-2.8.0.zip`，解压得到的 `bm-skills` 就是技能根。进入技能根后验证：

```powershell
py -3 -B .\tools\verify_install.py
py -3 -B -m unittest discover -s .\tools\tests -v
```

若本机实际 GPU 是 RTX 3060，在开始改 ComfyUI/装模型前运行 `tools/rtx3060/Read-AdaptationPrompt.ps1`。脚本首先盘点 GPU；只在确认 3060 时显示 `PROMPT_3060_SELF_ADAPTATION.md`。主机须按任务明确选择任务包 worker 或 production-host；未经明确授权不能互相升级。完整实际兼容性须在 RTX 3060 主机与其指定 L3 上复测。

## 当前业务规则

- 资产与场景允许简化装饰细节，但须保持可见几何、关键支撑/空隙、位置/朝向、遮挡关系及受光/投影结果；不还原物体本色/灯光色。
- 可比较尺寸/比例/距离逐项 `≤5%`，包含恰好 `5.00%`；单项超标不可被整体平均抵消。证据不足记 unknown，不虚构精度。
- 场景清单先于建模；全帧/同镜核对相机和可见光影；Q0 在角色/L3 前；Q1 与用户视觉签收分开。
- 最终交付白模视频、原片/白模对比视频、可重新渲染的 `.blend`。来源/测绘/审核标签只在内部知识库。客户来料可按获准范围调用云 API，不推定其素材已授权训练。

## 远程 WeKnora

2.8.0 的视频帧工作流使用 [WeKnora API Key 接入和复测](references/weknora-api.md)。先设置 Windows 环境变量，然后通过 `tools/rtx3060/Test-WeKnora.ps1` 逐步验证。

### 旧版只读 MCP 与 host 模式

此用户环境的 HTTPS 域名提供 WeKnora 原生只读 MCP 示例配置 `tools/rtx3060/weknora-mcp.example.json`：限于经验库 ID `cc59c799-a707-4494-b265-a0296b7ec2d5`、只开放 `list_knowledge_bases`、`search_knowledge`、`grep_chunks`、`list_documents`、`read_document`。MCP token **不随仓库提供**。RTX 3060 上的 Claude Code 可用 `Configure-WeKnoraMcp.ps1` 将管理员通过安全渠道单独交付的只读令牌使用 Windows CurrentUser DPAPI 保存并注册 user-scope endpoint。其它客户端必须按其本机安全 credential 机制配置。管理 token、个人登录密码、截图、MCP 凭据不可提交。

`tools/weknora_domain.py` 供获准的读写型 REST 接入；每次必需同时提供经验证的 KB ID 与名称、只从本地 token 文件读取 Bearer、强制 HTTPS/loopback、拒绝重定向，并在 read 时核实文件归属目标库。它不会提供该主机的 embedding 模型、数据库或 GPU。不能将远端数据库映射到笔记本。

## 证据与限制

当前版本已实际检查域名 TLS/API、用户登录、KB 身份、远程 search/read 回读和独立只读 MCP 调用。测试夹具不是生产视频验收。开放词汇/SAM/超分仍以相应的已知片/盲测回执为限，不宣称新片泛化、项目全体资产 5% 通过或 L3 成品已通过。
