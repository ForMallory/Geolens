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

浏览器访问 **http://127.0.0.1:8000/**。首次启动会验证并导入六道示例题、安装前端依赖及构建页面，后续启动不会重置会话或 EP；`python start.py --build` 可重新构建。无需 GPU 或密钥。可选 `python start.py --local-map-preview` 仅在本机下载公开领域的未审图开发数据，验证一级行政区与国家文字交互，不是正式地图；默认不下载或启用。开发模式、详细导入与 Nginx/systemd 示例见 [部署指南](docs/DEPLOYMENT.md)。

## 如何游玩

| 工具 | 每题价格 | 游戏内作用 |
|---|---:|---|
| 查看、缩放、拖动与地图 | 0 EP | 在照片上观察可用线索；卫星地图、行政边界叠加、观察定位不限次数 |
| 点击推理 | 10 EP | 选择目标，解锁识别信息、知识与不确定性 |
| 特征比较 | 25 EP | 单张参考照片、独立缩放、匹配指标与可验证对应 |
| 立体地形 | 40 EP | 10 / 50 / 200 km 高程，二维/三维切换、旋转、光照 |
| 提交与完整复盘 | 0 EP | 收起照片，移动固定红图钉下的地图，悬停/长按后确认定位，评分与复盘 |

同一题的已解锁内容免费复看；失败不扣费；刷新后仍保留当前题、点数及状态。定位最高 5,000 分、剩余 EP 每点 10 分，满分 6,000 分；默认5题。定位评分为 `round(5000 * exp(-distance_km / 2000))`（Haversine 距离），难度不区分档位。

## 功能与界面

主页为共享地球与右侧极简文字拨轮；滚动/触屏上下滑动/键盘方向键仅切换焦点，点击选项或 Enter 执行。进入工作台，原照片居中与地图互不干扰；右侧同一拨轮选择点击推理、特征比较、立体地形。先选择目标，再明确确认费用；已解锁可复看，Esc 返回原图。右键或左下角证据按钮查看总览及图片许可。收起照片后红色图钉尖端固定在屏幕正中央，移动地图后悬停图钉（触屏长按／键盘聚焦），点击「确认定位」浮框才提交；点击图钉本身只恢复照片。

新手教程与正式界面共用同一地图及组件，独立练习状态，十步按「下一步」锁定对应操作，隐藏 EP；完成回主页，正式的题号、得分、余额及历史证据均保持。结算与完整算法复盘逻辑不变。

| 主页 | 正式游戏 |
|---|---|
| ![主页实际运行](docs/screenshots/redesign/home.jpg) | ![原图工作台](docs/screenshots/redesign/game.jpg) |
| 特征比较 | 立体地形 |
| ![特征比较旋转实测](docs/screenshots/redesign/match.jpg) | ![三维地形实测](docs/screenshots/redesign/terrain.jpg) |
| 固定图钉 | 整局结算 |
| ![图钉定位](docs/screenshots/redesign/pin.jpg) | ![整局结算](docs/screenshots/redesign/summary.jpg) |

[本次实际验收截图](docs/screenshots/redesign/) · [交互重构验收记录](docs/REDESIGN_ACCEPTANCE.md) · [地图图源与授权调研](docs/MAP_SOURCES.md) · [第一阶段历史验收](docs/ACCEPTANCE.md)

## 技术栈

- Vue 3 / TypeScript / Vite / Vue Router：组件化 UI、状态管理、响应式交互
- Canvas / SVG：原图像素坐标映射、框/多边形/蒙版及关键点
- Three.js / WebGL：真实 DEM 数值三角网格、多尺度视角、光照
- MapLibre GL JS：全站唯一共享地图，球面到平面连续过渡、卫星影像与行政透明叠加、固定图钉精确反投影、复盘位置展示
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
- 地图默认 EOX Sentinel-2 Cloudless 2025 原生约10m的真实影像，适合建筑群和街区观察（非商业教育许可、无密钥、完整署名）；限制瓦片z14及相机zoom13，不使用屋顶级信息。网络不通时使用 NASA Blue Marble (2004) 16张z2真实瓦片拼接的低精度离线图（含来源哈希）。两处城区影像实际瓦片及CORS已核验，正式境内公开服务仍需依法审图。行政区划一键叠加保留现有 Natural Earth 开发国界占位；完整国家名、一级行政区图层仅在授权数据配置后用于正式地图。未提交新未经审图的边界资产或商业瓦片，也未购买、申请或泄露密钥。详见 [图源调研](docs/MAP_SOURCES.md)。本地开发数据不是中国官方地图、导航或公开地图合规认证。
- 不做在线视觉推理、多人排行榜、上传/注册、真实支付。第二阶段用独立 GPU 环境预计算视觉结果，保持离线导入规范。
- 2核2GB 目标仅设计约束；未在真实生产服务器上部署/基准压测。

## 测试与验收

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

测试覆盖情况及未完成项见 [交互重构验收记录](docs/REDESIGN_ACCEPTANCE.md)；此前版本记录见 [第一阶段验收记录](docs/ACCEPTANCE.md)。仅提交本次相关源码、测试和文档，未改现有服务器。
