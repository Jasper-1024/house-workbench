# House Workbench / 房产工作台 Backend

当前后端承载 `P2-2` 到 `P2-4` 这条最小只读链路：

- `FastAPI`
- `SQLite`
- `SQLAlchemy`
- demo 数据导入
- 最小规范化存储：`development` / `permit` / `source_value` / `manual_override`
- 项目范围离线 companion 数据导入：`project_boundary`
- 项目主点运行期只保留直接主点编辑；历史点位 companion / override 表仍保留在库中
- 户型归一化本地编辑层：`project_floorplan` / `project_floorplan_image` / `project_floorplan_photo` / `project_floorplan_note`
- 兼容当前前端的 `project` 只读投影
- `CSV` / `GeoJSON` 导出
- `GET /health`
- `/media/*` 本地静态媒体目录

当前阶段仍不包含：

- 主观标记、学区或通勤计算

当前已提供：

- `GET /health`
- `GET /edit-lease`
- `POST /edit-lease/acquire`
- `POST /edit-lease/renew`
- `POST /edit-lease/release`
- `GET /projects`
- `POST /projects`
  - 用桌面地图右键点击得到的 `GCJ-02` 点新建一个最小本地小区骨架
  - 当前只要求 `longitude_gcj02` / `latitude_gcj02`，可附带前端离线推断出的 `district` hint
- `GET /projects/{project_id}`
  - 当前详情接口会在项目已导入范围时返回 `boundary`
  - 当前详情里的 `media.floorplans[]` 优先从归一化户型表组装，并附带图片、实拍图和笔记
- `GET /projects/{project_id}/edit-context`
  - 当前编辑上下文会返回 `boundary`、`boundary_candidate_groups`、`boundary_draft`
- `PUT /projects/{project_id}/edit-session`
  - 当前统一编辑会话会同时保存字段草稿、主点草稿、范围 group 选择 / 删除，以及手工 `boundary_draft`
- `POST /projects/{project_id}/floorplans`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}/edit-session`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}`
- `POST /projects/{project_id}/floorplans/{floorplan_id}/images`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/images/{image_id}`
- `POST /projects/{project_id}/floorplans/{floorplan_id}/photos`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/photos/{photo_id}`
- `POST /projects/{project_id}/floorplans/{floorplan_id}/notes`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}`

运行期边界：

- 当前系统运行时保持纯离线。
- 项目详情、户型图、相册图只从本地 SQLite 与 `/media/*` 读取。
- Fang 远程图片 URL 只作为采集期/取证字段保留，不是运行期依赖。

## 默认路径

- SQLite: `tj-house-runtime/state/sqlite/visualization.db`
- demo 输入: `demo/projects.json`
- 边界 companion 输入: `demo/project-boundaries.json`
- 边界 alias companion 输入: 默认关闭，仅在显式传参时加载
- 点位 override companion 输入: 默认关闭，仅在显式传参时加载
- 点位 candidate companion 输入: `demo/project-point-candidates.json`
- 楼栋销售 companion 输入: `demo/project-building-sales.json`
- 户型 enrichment companion 输入: `demo/project-floorplan-enrichment.json`
- 通勤摘要 companion 输入: `demo/project-transit-summaries.json`
- 媒体根目录: `tj-house-runtime/state/media`

可通过环境变量覆盖：

- `TJ_HOUSE_BACKEND_DB_PATH`
- `TJ_HOUSE_BACKEND_DEMO_JSON_PATH`
- `TJ_HOUSE_BACKEND_BOUNDARY_JSON_PATH`
- `TJ_HOUSE_BACKEND_POINT_OVERRIDE_JSON_PATH`
- `TJ_HOUSE_BACKEND_POINT_CANDIDATE_JSON_PATH`
- `TJ_HOUSE_BACKEND_MEDIA_ROOT`
- `TJ_HOUSE_BACKEND_CORS_ORIGINS`
- `TJ_HOUSE_BACKEND_ENABLE_RUNTIME_COMPANION_SYNC`
- `TJ_HOUSE_EDIT_LEASE_DURATION_SECONDS`
- `TJ_HOUSE_EDIT_LEASE_RENEW_INTERVAL_SECONDS`

V3/P0 Copilot 相关运行期变量（公开运行说明见 `docs/setup.md`）：

- `TJ_HOUSE_COPILOT_ENABLED`（默认 `0`）
- `TJ_HOUSE_COPILOT_AMAP_MCP_KEY`
- `TJ_HOUSE_COPILOT_TAVILY_MCP_KEY`（可选，Web evidence）
- `TJ_HOUSE_COPILOT_XHS_MCP_API_KEY`（可选，小红书 evidence）
- `TJ_HOUSE_COPILOT_XHS_MCP_UPSTREAM_URL`（可选，小红书 MCP upstream 覆盖）
- `OPENAI_API_KEY`
- `OPENAI_BASE_URL`（可选，OpenAI-compatible provider）
- `OPENAI_DEFAULT_MODEL`（可选）
- `OPENAI_AGENTS_DISABLE_TRACING`（可选）

## 本地安装

```bash
cd app/backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e '.[dev]'
```

## 初始化数据库

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend init-db
```

## 导入 demo 数据

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend import-demo
```

## 运行本地 MCP（Copilot P0）

本地 MCP 以 **stdio** 模式运行，用于把当前 SQLite 里的楼盘数据以结构化工具形式暴露给 Copilot：

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend mcp-local --db-path ../../tj-house-runtime/state/sqlite/visualization.db
```

> 说明：这是一个 stdio server，正常情况下由 Copilot runtime 以子进程方式拉起。

成功后会输出：

- `input_path`
- `database_path`
- `imported_project_count`
- `applied_point_override_count`
- `stored_project_count`
- `stored_development_count`
- `stored_permit_count`
- `stored_project_boundary_count`
- `stored_source_value_count`
- `stored_manual_override_count`
- `stored_point_candidate_count`
- `stored_runtime_point_override_count`

说明：
- 当前默认导入路径不会自动应用历史 point override。
- 只有显式传入 `--point-override-json-path` 或设置 `TJ_HOUSE_BACKEND_POINT_OVERRIDE_JSON_PATH` 时，`applied_point_override_count` 才可能大于 `0`。

- 当前默认 demo 输入是仓库内 checked-in 的 synthetic public demo bundle。
- 默认 companion 输入同样来自 `demo/`，不再依赖 `pipeline/reference_datasets` 或历史 artifact 目录。
- 主项目 JSON 包含额外的 `media` / `fang_data` 扩展字段；当前导入器会保留这些扩展字段用于详情读取。
- 当前运行时初始化会为“还没有任何本地户型记录”的项目，从 `raw_payload_json.media.floorplans[]` 幂等回填归一化户型与户型图片记录。
- 边界 companion JSON 独立保存项目范围来源、原始百度坐标和派生坐标，避免每次补边界都重写主项目 JSON。
- 点位 candidate / override companion 仍作为历史 artifacts 保留，供后续取证或回溯，但不再作为当前运行时点位纠偏主流程。
- 当前导入器只会应用 `status = accepted` 的 point override 记录；运行时默认不再自动回灌点位候选。
- repeated import 会刷新源数据层，但保留 `project_point_candidate.review_*` 和 `project_point_override`，然后按项目重投影 `project`。
- repeated import 不会直接覆写已经存在的 `project_floorplan*` 本地编辑数据。
- 当前桌面编辑模式已经切到统一的小区编辑会话：头部 `编辑 / 保存 / 退出编辑`、基本字段统一草稿输入、主点拖动、主点 `GCJ-02` 经纬度直接输入、候选范围删除 / 选择，以及 `boundary_draft` 手工几何草稿，都会先停留在本地草稿，只有点击 `保存` 才写入 SQLite。
- 当前桌面端支持从地图右键直接新建小区；backend 会立刻创建 `development` + `project` 的最小骨架记录，新项目无需单独的“临时项目”模式。
- 当前桌面范围编辑已经支持多块 `Polygon / MultiPolygon`、新画范围块、顶点编辑和整块平移；手机端仍不提供范围编辑能力。
- 当前后端编辑上下文优先返回几何去重后的 `boundary_candidate_groups`，`boundary_candidates` 只保留兼容读取，不再是桌面 UI 的主消费结构。
- 当前户型上传 API 统一使用 multipart；前端既可用普通文件选择，也可在移动浏览器用 `capture` 提示直接唤起相机。
- 当前项目编辑、户型摘要编辑和户型详情编辑统一受全局 edit lease 保护；backend 会把锁状态持久化到 SQLite `global_edit_lease`。

## 全局编辑租约

- 后端默认提供一把名为 `global_edit` 的全局编辑租约，进入任一编辑模式前都要先 `POST /edit-lease/acquire`
- 租约默认时长 `120s`，默认续租周期 `30s`；可分别通过 `TJ_HOUSE_EDIT_LEASE_DURATION_SECONDS` 和 `TJ_HOUSE_EDIT_LEASE_RENEW_INTERVAL_SECONDS` 调整
- 锁持有者信息来自受信请求头 `X-Forwarded-User`，前端的稳定客户端标识来自 `client_id`
- 所有受保护写操作都要求同时带上 `X-TJ-House-Lease-Token` 和 `X-TJ-House-Expected-Revision`；后端会校验有效租约与当前 revision
- 项目级 revision 存在于 `development.edit_revision`，户型级 revision 存在于 `project_floorplan.edit_revision`
- 页面异常退出或网络断开时，不需要手动清锁；只要续租停止，租约过期后其他客户端就能重新获取

## 无锁追加例外

以下追加型操作明确不要求持有全局 edit lease：

- `POST /projects/{project_id}/floorplans/{floorplan_id}/images`
- `POST /projects/{project_id}/floorplans/{floorplan_id}/photos`
- `POST /projects/{project_id}/floorplans/{floorplan_id}/notes`

以下 destructive / 结构化写操作仍然要求持锁：

- `PUT /projects/{project_id}/edit-session`
- `POST /projects/{project_id}/floorplans`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}/edit-session`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/images/{image_id}`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/photos/{photo_id}`
- `PUT /projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}`
- `DELETE /projects/{project_id}/floorplans/{floorplan_id}/notes/{note_id}`

## 当前存储结构

- `development`: 当前阶段的项目主表，保留稳定字段和基础坐标
- `permit`: 从官方许可证聚合字段拆出的最小许可证表
- `source_value`: 字段级来源归因，记录当前被选中的来源值
- `manual_override`: 字段级人工覆盖值
- `project`: 兼容当前 `/projects` 与 `/projects/{project_id}` 的只读投影表
- `project_boundary`: 项目范围离线表，保留边界来源、原始百度坐标和派生几何
- `project_point_candidate`: 历史点位候选归档表，保留别名复核 run 的候选元数据
- `project_point_override`: 历史 runtime 点位 override 记录；当前运行时主线不再依赖
- `project_floorplan`: 户型主记录，保存摘要字段与可编辑详情字段
- `project_floorplan_image`: 户型资料图，按 `layout` / `review` / `other` 区分
- `project_floorplan_photo`: 户型现场实拍图
- `project_floorplan_note`: 户型笔记

当前阶段仍然不拆到 `building` / `unit`。

## 本地媒体文件

后端现在固定挂载：

- `/media/*` -> `tj-house-runtime/state/media/*`

当前 Fang 媒体的本地落盘规范：

- 实际文件：
  - `tj-house-runtime/state/media/fang-<district_slug>/floorplans/<newcode>/01.jpg`
  - `tj-house-runtime/state/media/fang-<district_slug>/floorplans/<newcode>/01-detail.*`
  - `tj-house-runtime/state/media/fang-<district_slug>/photos/<newcode>/<category>/01.jpg`
- JSON 数据集引用：
  - `/media/fang-<district_slug>/floorplans/<newcode>/01.jpg`
  - `/media/fang-<district_slug>/floorplans/<newcode>/01-detail.*`
  - `/media/fang-<district_slug>/photos/<newcode>/<category>/01.jpg`

当前本地编辑新增媒体的落盘规范：

- 实际文件：
  - `tj-house-runtime/state/media/local-edits/floorplans/<project_id>/<floorplan_id>/layout-*.jpg`
  - `tj-house-runtime/state/media/local-edits/floorplans/<project_id>/<floorplan_id>/review-*.jpg`
  - `tj-house-runtime/state/media/local-edits/floorplans/<project_id>/<floorplan_id>/photo-*.jpg`
- API 返回：
  - `/media/local-edits/floorplans/<project_id>/<floorplan_id>/layout-*.jpg`
  - `/media/local-edits/floorplans/<project_id>/<floorplan_id>/review-*.jpg`
  - `/media/local-edits/floorplans/<project_id>/<floorplan_id>/photo-*.jpg`

这意味着后续前端接图片时，应该直接引用本地 `/media/...`，而不是直接引用 Fang 远程图片 URL。

## 启动服务

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend serve --host 127.0.0.1 --port 8010
```

说明：

- 如果走 `./scripts/run-app.sh demo`，空 demo runtime 会先自动用 checked-in demo bundle 补种后再启动。
- 如果直接手工运行 `house-workbench-backend serve`，仍然需要先执行一次 `house-workbench-backend import-demo`。

健康检查：

```bash
curl http://127.0.0.1:8010/health
```

当数据库已经初始化并且 `project` 表可查询时，返回 `200`。
如果数据库还没准备好，返回 `503`。

项目列表：

```bash
curl http://127.0.0.1:8010/projects
```

项目详情：

```bash
curl http://127.0.0.1:8010/projects/<project_id>
```

例如：

```bash
curl http://127.0.0.1:8010/projects/b80b5f3cb3945457
```

项目点位编辑上下文：

```bash
curl http://127.0.0.1:8010/projects/b80b5f3cb3945457/edit-context
```

静态媒体示例：

```bash
curl http://127.0.0.1:8010/media/fang-hexi/floorplans/1110132237/01.jpg --output /tmp/sample.jpg
curl http://127.0.0.1:8010/media/fang-hebei/photos/1110229199/999_360全景看房/01.jpg --output /tmp/sample-photo.jpg
```

## 导出当前项目快照

导出 `CSV`：

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend export-projects --format csv --output ./data/exports/projects.csv
```

导出 `GeoJSON`：

```bash
cd app/backend
. .venv/bin/activate
house-workbench-backend export-projects --format geojson --output ./data/exports/projects.geojson
```

## 本地前端联调

默认允许这些前端开发源跨域访问：

- `http://127.0.0.1:5173`
- `http://localhost:5173`

如果需要覆盖，可设置：

```bash
export TJ_HOUSE_BACKEND_CORS_ORIGINS="http://127.0.0.1:5173,http://localhost:5173"
```

## 测试

```bash
cd app/backend
. .venv/bin/activate
pytest
```
