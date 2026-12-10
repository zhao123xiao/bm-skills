# WeKnora 单帧入库测试（3060 Windows）

仅限获准的项目写入者。原始 JPEG 和源帧信息由 3060 发送到本片的 WeKnora；生成图像向量的是 WeKnora 所在主机的 INT8 Qwen3-VL-Embedding-2B GPU，不是 3060，也不是公网 API。只检查 `image_vector`。本片写入不使用云 VLM；本机的固定标签应答只给图像提供可追溯的名称，不用于视觉描述或测绘。固定命名/图片处理覆盖仅作用于本次文档。主机没有向笔记本提供数据库、embedding 服务或管理员令牌。

**完整客户端说明及判据：** [Git / 独立 ZIP 共用的 FV-03 操作手册](../../skill/bm-skills/tools/frame_write/README.md)。在仓库根仍运行 `py -3 -B .\scripts\frame_write\one_frame.py`。本机 MCP 保留 `scripts/frame_write/mcp_stdio.py` 入口。二者委托给随 Skill 发布的客户端，避免两套规则漂移。

## 服务端维护边界

`receipt_service.py`、`receipt_view.sql`、`nginx-location.conf` 和 `label_service.py` 是现有部署的实现，不是给笔记本运行的。原图走原生 WeKnora HTTPS 上传认证；新路由只允许读、每次验证 KB 和文档权限。只读数据库账号仅能读取固定租户/视频/探针帧的图像向量视图，不能读基表或写入。标签服务只映射到服务机回环，数据库、模型端口均不对外开放。不得把项目身份、数据库配置或任何 token 复制进公开仓库。在新服务实例上需管理员单独部署；本工具不会自动重配公共域名或新建知识库。

若把服务代码复制到隔离容器而非运行完整 Git 检出，使用 `python scripts/frame_write/stage_server.py <新的暂存目录>` 输出独立服务文件，勿复制仓库兼容入口 `common.py`。此命令不带令牌、不修改运行中的部署。
