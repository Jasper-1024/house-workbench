# House Workbench / 房产工作台 Frontend

当前目录承载当前前端主线：

- React 18 + Vite
- GaoDe official JavaScript API
- 本地 FastAPI 只读项目 API
- 最小单测

当前页面已经从“底图验证页”升级到“只读结果工作台”：

- 顶部紧凑 summary bar
- 顶部筛选条
- 当前条件 chips
- 地图标注字段切换条
- 全宽地图主画布
- 左侧悬浮结果列表
- 右上按需显示详情卡
- 手机端全屏地图 + 底部 sheet
- 结果列表、地图、详情三方联动
- 点位较多时最小聚合
- 桌面端支持临时地图 POI 搜索，可按环境变量决定是否限制到某个城市

## 数据来源

当前前端默认从本地后端读取项目数据：

- 项目列表：`GET /projects`
- 项目详情：`GET /projects/{project_id}`

说明：

- 当前本地后端默认导入的是仓库内 checked-in 的 synthetic public demo bundle：`demo/projects.json` 及其 companion 文件。
- 当前默认工作台输入不再绑定具体城市；公开演示数据来自 `demo/` 下的固定 synthetic 数据。
- 当前页面只使用预计算的 `longitude_gcj02` / `latitude_gcj02` 做渲染。
- 不在浏览器里做坐标转换。
- 当前默认底图使用高德官方 JavaScript API。
- 这个选择是因为官方底图能直接显示更细的小区和楼栋上下文，足以支撑下一阶段的看房标记需求。
- 当前页面运行时保持纯离线：户型图、相册图都只读取本地 `/media/*`。
- 当前户型详情支持本地图集切换；若某个户型同时有 `评测图` 和 `户型图`，浮层里会提供切换按钮。
- 当前桌面端已支持户型摘要编辑和户型详情编辑，写操作统一落到本地 SQLite + `/media/local-edits/*`。
- 当前手机端主版会把筛选、结果与详情统一收进底部 sheet；桌面端继续保持双侧悬浮面板。
- 当前手机端 bottom sheet 支持折叠 / 中间 / 全屏三段吸附；在全屏详情里继续向上滚轮可回到中间工作态。
- 当前手机端户型详情浮层采用“上图 / 下资料”分区，可通过中间分隔把手在两档比例之间切换。

## 临时地图 POI 搜索

当前桌面工作台左上角搜索框现在有两种语义：

- 直接输入时，仍然会继续过滤本地项目列表。
- 在同一个输入框里按 `Enter` 时，会把当前输入当作“临时地图 POI 查询”提交给高德 JS API。

当前限制：

- 默认不锁定城市范围；只有显式配置 `VITE_AMAP_POI_SEARCH_CITY` 时，前端才会把查询限定到该城市。
- `VITE_AMAP_POI_SEARCH_CITY_LIMIT` 可显式控制是否启用高德 `PlaceSearch.citylimit`；未配置时，若设置了城市则默认启用。
- 不做联想、不做自动补全，只响应显式提交。
- 结果只保留在当前页面运行时，不写回 backend，也不写入 SQLite。
- 地图搜索态下，左侧结果栏会切到“地图搜索结果列表”；清空搜索词后恢复本地项目浏览态。
- 点击地图搜索结果只会聚焦并高亮该点，不会替换当前项目详情，也不会进入项目编辑流程。

## 编辑并发租约

当前工作台的编辑模式已经接入全局 edit lease：

- 项目编辑、户型摘要编辑、户型详情编辑共享同一把锁；桌面和手机端遵循同一规则
- 点击 `编辑` 时，前端会先向 backend 获取租约；若另一端正在编辑，则当前端保持浏览态，并显示锁占用信息
- 当前默认租约时长为 `120s`，前端按 backend 返回的续租周期默认每 `30s` 续租一次；这些值由 backend 配置决定
- 页面刷新或移动端拍照回流后，工作台会先恢复当前项目 / 户型上下文；只有续租成功才重新进入编辑模式，未保存草稿不会跨刷新保留
- 受保护保存和 destructive 操作会附带 `X-TJ-House-Lease-Token` 与 `X-TJ-House-Expected-Revision`，避免旧页面晚保存覆盖新状态

## 桌面户型编辑

当前桌面端的户型交互已经分成两层：

- 户型摘要区:
  - 使用 `编辑 / 退出编辑 / 保存`
  - 支持新增户型、删除户型、修改基础字段
- 户型详情浮层:
  - 使用独立的 `编辑 / 退出编辑 / 保存`
  - 支持修改户型字段
  - 支持删除已有户型资料图、实拍图和笔记

直接新增行为不强依赖进入编辑模式：

- 可直接上传 `户型图` / `评测图`
- 可直接上传 `实拍图`
- 可直接新增笔记

仍然要求进入编辑模式的 destructive / 结构化操作：

- 删除已有户型资料图
- 删除已有实拍图
- 删除已有笔记
- 保存户型字段修改
- 新增或删除户型

上传入口说明：

- 桌面端使用隐藏文件输入框
- 实拍图额外带 `capture="environment"`，移动浏览器可复用同一入口直接唤起后置相机
- `capture` 只是浏览器提示，不保证所有 Android / iOS 浏览器都一定直接打开相机；不支持时仍会退回普通文件选择

## 桌面项目范围编辑

当前桌面端详情抽屉已经进入统一项目编辑模式，项目范围编辑规则如下：

- 只有桌面端提供范围编辑；手机端仍然只读。
- 主点编辑也只在桌面端开放：进入编辑态后，详情抽屉会额外显示 `GCJ-02` 经度 / 纬度输入框，和地图上的可拖动主点保持双向同步。
- 地图右键可直接 `添加小区`；前端会用离线区边界给点击点推断 `district` hint，然后调用 `POST /projects`，新建成功后自动刷新列表并选中新项目。
- 浏览态只显示当前生效范围，不显示其它候选范围。
- 进入编辑态后，地图会分层显示：
  - 当前主范围 / 当前本地草稿
  - 几何去重后的候选范围 group
  - 当前主点
- 范围编辑工具固定在详情抽屉顶部：
  - `新增范围块`
  - `编辑顶点`
  - `整体平移`
  - `删除选中`
  - `停止工具`
- 所有改动都先留在当前页面本地草稿里，只有点击 `保存` 才会提交到 `PUT /projects/{project_id}/edit-session`。
- `Ctrl+Z / Cmd+Z` 会撤销当前项目本次桌面编辑会话里的最近一次草稿变更。
- 如果直接输入的主点坐标和原位置相差很大，地图会自动把视角带到新点附近，避免手动重新找回。
- 当前所有进入编辑模式的保存，都要求先拿到全局 edit lease；若锁已被另一端持有，详情仍可浏览，但不能进入编辑态。

当前版本限制：

- 不支持手机端范围编辑。
- 不做孔洞、多边形布尔运算、自动吸附裁剪。
- 范围候选的 provenance 主要保留在后端 / SQLite；前端编辑态只消费几何去重后的 group 视图。

## 边界编辑接口迁移

前端当前优先消费新的 grouped boundary 字段：

- `boundary_candidate_groups`
- `selected_boundary_group_id`
- `boundary_draft`

保存桌面编辑会话时，前端会优先提交：

- `boundary_draft`
- `selected_boundary_group_id`
- `deleted_boundary_group_ids`

兼容说明：

- `boundary_candidates`
- `selected_boundary_candidate_id`
- `deleted_boundary_candidate_ids`

这些 legacy 字段仍保留兼容路径，但新的桌面范围编辑逻辑优先走 grouped model。

## 启动

```bash
cd /home/js/Git/home/app/backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e '.[dev]'
house-workbench-backend import-demo
house-workbench-backend serve --host 127.0.0.1 --port 8010
```

另开一个终端：

```bash
cd /home/js/Git/home/app/frontend
npm install
npm run dev
```

默认用 Vite 本地地址访问页面。

如果你直接使用仓库根目录的 `./scripts/run-app.sh demo`，空 demo runtime 会先自动导入这套 checked-in demo bundle；上面的手工步骤则仍然需要先自行执行一次 `house-workbench-backend import-demo`。完整公开启动路径见 `docs/setup.md`。

### 高德配置

在 `app/frontend/.env.local` 中补齐：

```bash
VITE_AMAP_KEY=你的高德Web端Key
VITE_AMAP_SECURITY_JS_CODE=你的安全密钥
VITE_API_BASE_URL=http://127.0.0.1:8010
VITE_AMAP_POI_SEARCH_CITY=
VITE_AMAP_POI_SEARCH_CITY_LIMIT=
```

然后直接打开默认地址，例如 `http://localhost:5173/`。

说明：

- 开发态 `VITE_API_BASE_URL` 继续推荐使用绝对 URL，例如 `http://127.0.0.1:8010`
- 部署态现在也支持相对前缀，例如 `/api`，以便同一份前端构建产物同时挂在 LAN 地址和 Cloudflare 域名下
- 若公开版不想绑定具体城市，可让 `VITE_AMAP_POI_SEARCH_CITY` 留空；若私有部署需要城市锁定，再按部署环境填写。

## 测试

```bash
cd /home/js/Git/home/app/frontend
npm test
```

## 手工验收

完成实现后，按下面顺序检查：

1. 先启动 backend，并确认 `curl http://127.0.0.1:8010/health` 返回 `200`。
2. 页面正常加载，没有空白页。
3. 如果未配置高德 key，会看到明确配置提示。
4. 补齐 `.env.local` 后，官方 SDK 底图能正常显示。
5. 页面顶部能看到 summary bar、筛选条、当前条件 chips 和地图标注字段切换条。
6. 页面主体以地图为主画布，左侧悬浮结果列表；未选中项目时右上不显示详情卡。
7. 修改 `district`、`sale_status`、`finish_year` 或单价范围后，结果列表与地图同步收缩。
8. 当前筛选条件会显示为 chips，并可逐个移除或全部清空。
9. 点击结果列表中的任一项目后，地图选中态和右上详情卡同步更新；地图只平移定位，不强制深缩放。
10. 点击地图点位后，结果列表选中态和右上详情卡同步更新，并且详情来自 `/projects/{id}`。
11. 当筛选结果为空时，结果列表和地图都会显示明确空状态。
12. 自定义点位标注在不同缩放级别下仍保持圆点与项目坐标准确对齐。
13. 在手机尺寸下，页面应切到“全屏地图 + 底部 sheet”，而不是桌面悬浮双栏的压缩版。
14. 手机上拖动底部 sheet 时，应能在折叠 / 中间 / 全屏三档之间吸附；折叠态只保留底栏。
15. 手机上点选项目后，sheet 应自动切到详情模式；关闭详情后应回到结果模式。
16. 手机上打开户型详情卡片后，应能通过中间分隔把手在“图片优先 / 资料优先”两档之间切换。
17. 桌面端在“户型摘要”点 `编辑` 后，应能新增或删除户型，并在点击 `保存` 后刷新到最新详情。
18. 打开户型详情浮层后，应能看到 `编辑`、资料图上传、实拍图上传和笔记新增入口。
19. 户型详情浮层进入编辑态后，应能修改字段、删除已有资料图/实拍图/笔记，并在点击 `保存` 后保留结果。
20. 若在手机浏览器打开页面，实拍图上传入口应至少能弹出系统文件选择；支持 `capture` 的浏览器可直接调起相机。
21. 在桌面左上角输入一个学校 / 医院 / 地铁站 / 地标名称并按 `Enter` 后，左侧结果栏应切到地图搜索结果，地图渲染临时 POI 点。
22. 清空同一个搜索框后，地图临时 POI 点应被整批清掉，左侧结果栏恢复项目列表。
