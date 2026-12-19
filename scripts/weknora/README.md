# WeKnora 主机部署和回滚

操作范围为 Windows Docker Desktop 的 `xiaoxiao_xiaoxiao-net`、WeKnora 0.9.0 bm25-stage、PostgreSQL 17 和已有 GPU 推理服务。只部署在 WeKnora 主机。3060 使用 [客户端说明](../../skill/bm-skills/references/weknora-api.md)。

## 首次安装

在仓库根目录操作。先核对当前 app 镜像含 Python 3 与 psql、现有网络、回环 3318 端口空闲、前端 Nginx 的活动文件与模板。确认 `BM_HOST_MODEL_TOKEN` 指向管理员提供的现有模型服务凭据文件，保持只读挂载。该变量只在部署时使用。主机无需保存用户的 WeKnora Key。

```powershell
$dir = 'D:\bm-skills-api'
$env:BM_READER_IMAGE = docker inspect --format '{{.Config.Image}}' weknora-app
py -3 -B .\scripts\weknora\stage.py $dir --init-reader
docker compose -f "$dir\compose.yaml" config -q
docker compose -f "$dir\compose.yaml" up -d
```

`--init-reader` 会在事务中试运行并回滚 SQL，随后首次建立只读视图和单独角色。随机数据库口令通过标准输入写入独立 Docker 卷中的 0600 文件，卷存在即拒绝覆盖。以后只更新代码时去掉此参数，复核差异后重启这两个服务。数据库没有新增发布端口。`image_models` 视图只允许启用图像输入的 `qwen3-vl-embedding-2b-int8`，维数 2048，`spec.compat.image_format=messages`，`spec.compat.image_prompt=Represent this image.`。`frames` 视图限定新管线、正确标签、启用且就绪的图像向量，主机有 `validity` 列时只取 `active`。不要把历史库转换成测试库。

主机标签端点为 `http://host.docker.internal:3318/v1`，仅发布 127.0.0.1，WeKnora 应用须已允许该主机。保持旧 3317 和 `/api/bm-frame/v1` 原样。`route.py` 用于当前前端可写且下一次重建由独立宿主模板提供的环境。传入实际 Compose 使用的模板和未使用过的备份目录。

```powershell
py -3 -B .\scripts\weknora\route.py --template $StartupTemplate --backup "$dir\rollback"
docker exec weknora-frontend nginx -t
```

安装脚本核对模板一致性并备份活动配置与模板，在现有 `server` 块加入 `nginx-location.conf`，测试并热加载，失败回滚。若模板已只读挂载，在宿主模板同一位置插入该片段，按该环境既有流程验证并重建前端。`conf.d/*.conf` 的顶层不能直接放 `location`。

## 接口和验收

`GET /api/bm-skills/v1/kb/{uuid}/` 下的 `preflight`、`image-vectors?page=1&page_size=100`、`receipt/{knowledge_id}` 每次只接受一份 `X-API-Key`。先经同一 Key 调用 WeKnora，核对库、空间、文档、轨迹及下载权限。分页返回总数、快照、完整 float32le-base64 数据和向量摘要。处理中返回 202。失败只给错误码。Key 缺失应返回 401，非 GET 应返回 405。兼容服务不开公网端口，禁止缓存。不要将任何 Key 存入仓库、截图、输出包或日志。

3060 交回合成测试 `handoff.json` 后，在能用 Docker CLI 读取该测试库的主机环境中，设置 `BM_WEKNORA_MODE=host` 并运行 `py -3 -IB .\scripts\weknora\compare.py <handoff.json>`。仅按相同库的数据库向量重新计算选帧和覆盖，比较摘要。真实视频仍须经过原有测绘和画面审核。

## 回滚

确认当前差异只有新增的路由。将备份的 `default.conf`、`default.conf.template` 恢复到前端 `/etc/nginx/conf.d/`、`/etc/nginx/templates/` 和宿主启动模板。通过 `nginx -t` 再执行 `nginx -s reload` 并验证旧探针和原 API。只对独立 `compose.yaml` 运行 `down`，保留凭据卷、只读视图和已有回执。需要停用读权限时由管理员执行 `ALTER ROLE bm_skills_reader NOLOGIN`。不要重置 WeKnora 或删除 KB。
