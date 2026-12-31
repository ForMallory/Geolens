# GeoLens | 地理推理工作台

**观察照片，用视觉证据推断地理位置。** 计算机视觉负责理解，玩家负责推理。

GeoLens 是一个可本地运行的计算机视觉地理推理游戏：5 道固定题目、每题 100 EP，观察、地图与定位免费，三种工具解锁技术线索，提交后开放完整算法复盘。第一阶段使用真实授权照片和明确标注的模拟模型结果；没有在线模型、注册登录、充值、自动预测地点或倒计时。

## 快速开始

下载本仓库 ZIP 并解压，或执行：

```bash
git clone https://github.com/ForMallory/Geolens.git
cd Geolens
conda create -n geolens python=3.11 -y
conda activate geolens
conda install -n geolens -c conda-forge nodejs=22 -y
python -m pip install -r requirements.txt
python start.py
```

浏览器访问 **http://127.0.0.1:8000/**。首次启动会验证并导入六道示例题、安装前端依赖及构建页面，后续启动不会重置会话或 EP；`python start.py --build` 可重新构建。无需 GPU 或密钥。开发模式、详细导入与 Nginx/systemd 示例见 [部署指南](docs/DEPLOYMENT.md)。

## 如何游玩

| 工具 | 每题价格 | 游戏内作用 |
|---|---:|---|
| 查看、缩放、拖动与地图 | 0 EP | 在照片上观察可用线索；世界地图三模式不限次数 |
| 点击推理 | 10 EP | 选择目标，解锁识别信息、知识与不确定性 |
| 特征比较 | 25 EP | 单张参考照片、独立缩放、匹配指标与可验证对应 |
| 立体地形 | 40 EP | 10 / 50 / 200 km 高程，二维/三维切换、旋转、光照 |
| 提交与完整复盘 | 0 EP | 在地图定位，评分、全部解锁、下一题 |

同一题的已解锁内容免费复看；失败不扣费；刷新后仍保留当前题、点数及状态。定位最高 5,000 分、剩余 EP 每点 10 分，满分 6,000 分；默认5题。定位评分为 `round(5000 * exp(-distance_km / 2000))`（Haversine 距离），难度不区分档位。

## 功能与界面

三个核心流程：交互式新手指导、游戏工作台（照片 + 动态鉴定/比较/三维地形 + 始终可用世界地图）、答案结算/复盘及整局统计。指导可跳过、重新进入，免费。所有主照片、参考照片以及权限范围内结果共享版本化题库数据结构。

| 新手指导（免费） | 游戏工作台 |
|---|---|
| ![新手指导实测](docs/screenshots/01-tutorial.jpg) | ![游戏工作台实测](docs/screenshots/05-game.jpg) |
| 特征比较（现场 / 单参考图） | 立体地形（三维 DEM） |
| ![特征比较实测](docs/screenshots/02-comparison.jpg) | ![三维地形实测](docs/screenshots/11-mountain-terrain.jpg) |
| 答题技术复盘 | 整局结算 |
| ![复盘实测](docs/screenshots/06-game-review.jpg) | ![结算实测](docs/screenshots/07-summary.jpg) |

[查看更多截图（含平板与手机）](docs/screenshots/) · [验收记录与五项 Skills](docs/ACCEPTANCE.md)

## 技术栈

- Vue 3 / TypeScript / Vite / Vue Router：组件化 UI、状态管理、响应式交互
- Canvas / SVG：原图像素坐标映射、框/多边形/蒙版及关键点
- Three.js / WebGL：真实 DEM 数值三角网格、多尺度视角、光照
- MapLibre GL JS：边界、地形、道路模式、地图标记与判题后位置展示
- FastAPI / Pydantic / SQLite / Uvicorn：权威会话、事务扣费、幂等、权限、评分、离线文件服务

## 项目结构

```text
frontend/              Vue 工作台和组件、前端测试
backend/app/           FastAPI / schema / game / repo / core
backend/tests/         API、状态、并发、安全与导入集成测试
backend/openapi.json   OpenAPI 接口文件
datasets/demo/         1 道指导 + 5 道模拟游戏题（完整包）
schemas/               版本化题库字段规范
storage/maps/          本地开发占位地图资源
storage/public/        公共资源占位（不直接挂载）
storage/protected/     私有运行时题库（不提交实际数据）
scripts/               题库验证导入、开发地图生成
deploy/                Nginx 与 systemd 示例
docs/                  架构、数据、测试、部署指南
start.py               本机一键启动
```

## 导入与接口

```bash
python scripts/validate_dataset.py --source datasets/demo
python scripts/import_dataset.py --source datasets/demo --dry-run
python scripts/import_dataset.py --source datasets/demo
```

同题重复导入会拒绝，已导入可直接启动。新增独立题库包不需要改前端。API 使用 `/api/v1`，OpenAPI 在 http://127.0.0.1:8000/docs。详见 [接口清单](docs/API.md)、[题库规范](docs/DATASET_SCHEMA.md)、[导入操作](docs/DATA_IMPORT.md) 和 [架构](docs/ARCHITECTURE.md)。

## 数据来源 / 合规与限制

- 模拟题库为真实许可照片（各题 `sources.json` 提供出处及许可），手工标注演示框及示例知识、模型分数、匹配与 DEM；不是运行 Grounding DINO、SAM、OCR、DINOv2 等模型的输出。模型分数不是同国概率，模拟地形没有地理配准。答案公开在演示源码，用于开发验收；实际游戏服务不发送锁定材料，正式真实题库应私下保存。
- 地图开发占位层：Natural Earth [1:110m 边界](https://www.naturalearthdata.com/downloads/110m-cultural-vectors/110m-admin-0-countries/)（不修改源几何；不显示名称）、[1:10m 道路](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/roads/)（简化，非导航）与 NOAA [ETOPO1](https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.html) 1° 样点及统一绝对高程色标。**未审图，不宣称符合中国大陆标准地图规范，正式公开部署前须替换依法授权并满足适用审查的地图**。正常运行不调用外部地图 API。
- 不做在线视觉推理、多人排行榜、上传/注册、真实支付。第二阶段用独立 GPU 环境预计算视觉结果，保持离线导入规范。
- 2核2GB 目标仅设计约束；未在真实生产服务器上部署/基准压测。

## 测试与验收

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

测试覆盖情况及未完成项见 [第一阶段验收记录](docs/ACCEPTANCE.md)。仅提交仓库代码和示例，未改现有服务器。
