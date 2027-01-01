# GeoLens | 地理推理工作台

## 真实题库试跑 · 25 张

本次预览新增 25 张公开许可的真实照片（城市、乡村、建筑、山地、沿海各五张）。首次启动或更新后，`python start.py --build` 会自动校验并导入题包（保持原有 SQLite 会话）。开始游戏将优先从真实题库按类别抽题；默认每局五题，可使用环境变量 `GEOLENS_QUESTION_COUNT=25` 检查全套。新手教程仍保留原流程演示。**不需要 GPU、云端模型调用或模型权重**。

真实 AutoDL GPU 试跑：1,193 个 SAM2.1 实例候选、2,237 个可选区域、1,480/1,480 条预定 Qwen3-VL 草稿解析成功；保留真值来源，自动对高置信语义和检测冲突作保守处理（20 处）。语义连通区域不是实例；检测/分割分数不是地理概率。视觉相似候选无可靠几何对应时，不展示虚假连线。照片三维为相对深度可见面，限小角度旋转；15 × 15 km 地形来自公开 Copernicus DSM，带有效掩膜。

`datasets/pilot/` 是用于本地验收的压缩题包，含公开图源和答案；不是隐藏测试集。真正上线应把正式题库保存在后端受保护目录，不在前端发送答案或原始来源地址。模型结果与地理解释仍需人工复核，不能将结构校验通过当作识别准确率。参考图通过实际 DINOv2 检索计算，非同地点证明。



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

浏览器访问 **http://127.0.0.1:8000/**。首次启动会验证并导入六道示例题、安装前端依赖及构建页面，后续启动不会重置会话或 EP；`python start.py --build` 可重新构建。无需 GPU 或密钥。默认附带公开领域的 Natural Earth 国界、一级区划和国名（粗略地理参考、无审图号），无需密钥或再下载。可选 `python start.py --local-map-preview` 本机下载更细的开发参考矢量。开发模式、详细导入与 Nginx/systemd 示例见 [部署指南](docs/DEPLOYMENT.md)。

## 如何游玩

| 工具 | 每题价格 | 游戏内作用 |
|---|---:|---|
| 查看、缩放、拖动与地图 | 0 EP | 在照片上观察可用线索；卫星地图、行政边界叠加、观察定位不限次数 |
| 点击推理 | 10 EP | 选择目标，解锁识别信息、知识与不确定性 |
| 特征比较 | 25 EP | 单张参考照片、独立缩放、匹配指标与可验证对应 |
| 立体地形 | 40 EP | 10 / 50 / 200 km 高程，二维/三维切换、旋转、光照 |
| 提交与完整复盘 | 0 EP | 滚动到「确认定位」自动收起照片并显示定位预览，移动地图后明确确认坐标；评分与复盘 |

同一题的已解锁内容免费复看；失败不扣费；刷新后仍保留当前题、点数及状态。定位最高 5,000 分、剩余 EP 每点 10 分，满分 6,000 分；默认5题。定位评分为 `round(5000 * exp(-distance_km / 2000))`（Haversine 距离），难度不区分档位。

## 功能与界面

主页为共享地球、小型黑白错位描边字标与右侧漫画游戏式拨轮卡片。滚动、触屏滑动或方向键切换焦点，点击或 Enter 执行；唯有切换到「确认定位」会自动预览地图，绝不自动提交。游戏页不显示字标和教程入口；原照片保持真实比例，以黑白双层边框和角落网点呈现，查看照片或证据时仅背景地图适度虚化，主体清晰；定位和结果回到清晰地图。右侧拨轮整合点击推理、特征比较、立体地形及确认定位；先选择目标、确认费用后显示证据，已解锁可直接复看，每类证据内部可选择已解锁条目，不另设证据总览。工具栏随时可收起/展开。选中确认定位后立即显示固定中心红图钉与非模态坐标提示，地图仍可拖动和缩放；点「确认当前位置」或再次激活定位项，才出现最后确认对话框。取消不提交；切换至其他工具焦点、点击图钉或「返回照片」恢复原图及背景虚化。复盘时同一拨轮提供已解锁工具、算法标注和结果。页面底部提供 GitHub 源码链接。

新手教程与正式界面共用同一地图及组件，独立练习状态，十步按「下一步」锁定对应操作，隐藏 EP；完成回主页，正式的题号、得分、余额及历史证据均保持。结算与完整算法复盘逻辑不变。

| 主页 | 正式游戏 |
|---|---|
| ![主页实际运行](docs/screenshots/comic/home.jpg) | ![原图工作台](docs/screenshots/comic/game.jpg) |
| 特征比较 | 立体地形 |
| ![特征比较旋转实测](docs/screenshots/comic/match.jpg) | ![三维地形实测](docs/screenshots/comic/terrain.jpg) |
| 固定图钉 | 整局结算 |
| ![图钉定位](docs/screenshots/comic/pin.jpg) | ![整局结算](docs/screenshots/comic/summary.jpg) |

[本次实际验收截图](docs/screenshots/comic/) · [本轮游戏视觉与定位验收记录](docs/COMIC_ACCEPTANCE.md) · [地图图源与授权调研](docs/MAP_SOURCES.md) · [第一阶段历史验收](docs/ACCEPTANCE.md)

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
storage/maps/          公开领域行政图层、离线卫星影像及来源记录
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
- 地图默认 EOX Sentinel-2 Cloudless 2025 原生约10m的真实影像，适合建筑群和街区观察（非商业教育许可、无密钥、完整署名）；限制瓦片z14及相机zoom13，不使用屋顶级信息。网络不通时使用 NASA Blue Marble (2004) 16张z2真实瓦片拼接的低精度离线图（含来源哈希）。两处城区影像实际瓦片及CORS已核验，正式境内公开服务仍需依法审图。默认行政叠加使用 Natural Earth 公开领域 China POV 国界、一级行政线和国家名（481/9836/200 个源要素，经0.04°简化；并非官方完整行政数据，不供导航）；无需购买或密钥，来源、许可及哈希可查。未取得正式公开地图审图认证，也未发布商业瓦片。详见 [图源调研](docs/MAP_SOURCES.md)。本地开发数据不是中国官方地图、导航或公开地图合规认证。
- 不做在线视觉推理、多人排行榜、上传/注册、真实支付。第二阶段用独立 GPU 环境预计算视觉结果，保持离线导入规范。
- 2核2GB 目标仅设计约束；未在真实生产服务器上部署/基准压测。

## 测试与验收

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

测试覆盖情况及未完成项见 [本轮游戏视觉与定位验收记录](docs/COMIC_ACCEPTANCE.md)；此前版本记录见 [上一轮扇形拨轮](docs/FAN_ACCEPTANCE.md)、[第一次交互重构](docs/REDESIGN_ACCEPTANCE.md) 和 [第一阶段验收记录](docs/ACCEPTANCE.md)。仅提交本次相关源码、测试和文档，未改现有服务器。
