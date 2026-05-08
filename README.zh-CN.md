# 房产工作台

房产工作台是一个基于本地数据层运行的房产研究工作台，包含 synthetic demo 数据底座、可选的移动端网页采集链路，以及桌面端/移动端的一体化浏览与编辑界面。这个公开版只提供固定的虚假演示数据，并继续沿用母仓当前这条本地运行主线。

## 当前公开内容

- `app/`：当前桌面端/移动端工作台
- `pipeline/`：公开版可选的移动端网页 bootstrap/completion 主线
- `demo/`：首次运行所用的 checked-in synthetic demo 数据
- `scripts/run-app.sh`：权威公开 demo 入口
- `docs/`：启动说明与公开发行裁剪说明

## Demo 视图

下面两张图是基于当前 checked-in synthetic demo 数据，实际跑起 demo 后抓取的真实界面截图。

### 桌面端

<img src="docs/media/demo-desktop.png" alt="桌面端 demo 视图" width="1100" />

### 移动端

<img src="docs/media/demo-mobile.png" alt="移动端 demo 视图" width="360" />

## 快速开始

先安装当前本地运行依赖：

```bash
cd app/backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
pip install -e '.[dev]'

cd ../frontend
npm install
```

然后准备配置：

- 在 `app/frontend/.env.local` 中填写你的高德浏览器端凭据。
- 如果你需要补充后端或 Copilot 配置，再把 `app/.env.example` 复制为 `app/.env` 后按需修改。

启动当前公开主路径：

```bash
./scripts/run-app.sh demo
```

公开 demo 命令会固定使用仓库内 `tj-house-runtime/` 这套本地 runtime，以及 checked-in 的 `demo/` synthetic 数据。若 demo runtime 为空，脚本会先自动导入这套数据，再启动前后端。

## 配置边界

- 地图界面必需：
  - `VITE_AMAP_KEY`
  - `VITE_AMAP_SECURITY_JS_CODE`
- 额外后端设置可选：
  - `app/.env`
- Copilot 可选：
  - `TJ_HOUSE_COPILOT_ENABLED=1`
  - `VITE_COPILOT_ENABLED=1`
  - `OPENAI_API_KEY`
  - `TJ_HOUSE_COPILOT_AMAP_MCP_KEY`

仓库不会提供任何真实 key、Cookie、browser-state 导出或私有运行凭据。

## 数据边界

- `demo/` 中只有固定的 synthetic 项目、companion 数据和媒体素材。
- 本地 runtime 数据库与媒体目录只留在用户机器上，不进入公开仓。
- 公开版 `pipeline/` 不是首次运行的前置条件。
- anonymous bootstrap 目标是不依赖 Cookie。
- authenticated completion 需要用户显式 opt-in，并自行在本地提供 browser-state / Cookie。

更具体的数据采集说明见 [pipeline/README.md](pipeline/README.md)。

## 支持矩阵

- `core`：本地 app 启动、demo 初始化、桌面端/移动端浏览、本地编辑，以及公开文档本身
- `optional`：移动端网页采集/导入链路，以及显式开启并完成配置后的 Copilot
- `experimental`：边界复核、点位探针等低稳定度辅助能力
- `private-only`：私人笔记、真实采集数据、真实运行态、browser-state/Cookie、`private/` 与 `openspec/`

## 项目口径

- 这个仓库对外定位是个人研究与实践用的工作台，不是长期维护型产品。
- 不承诺长期兼容性，也不承诺上游数据源长期稳定。
- 如需定制，可联系 `<public-contact@example.com>`。
- 如认为公开内容需要删除或下架，可联系 `<abuse-contact@example.com>`。

## 更多文档

- [本地启动说明](docs/setup.md)
- [公开发行裁剪说明](docs/public-release-cut.md)
- [Demo 数据说明](demo/README.md)
- [Pipeline 主线说明](pipeline/README.md)

## 许可证

本仓库以 [GPLv3](LICENSE) 发布。
