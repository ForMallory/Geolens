# GeoLens · 地理推理工作台

**观察照片，使用计算机视觉证据推断地理位置。**

GeoLens 是一个可本地运行的地理推理游戏。玩家观察真实照片、选择实例或语义区域、解锁线索、比较参考图、查看地形，并在地图确认位置。作答后展示真实来源和算法效果。所有主要视觉模型均在离线环境中预计算，网页运行无需 GPU、模型下载、付费 API 或注册。

[快速开始](#快速开始) · [功能演示](#功能演示) · [技术栈](#技术栈) · [离线模型流程](#离线模型流程) · [数据与验证](#数据与验证) · [模型复用](#模型复用)

> **公开部署地图说明：** 正式模式停用未审图的历史行政边界与国界判定，待接入实际授权的官方数据。参见 [官方地图接入与下载](docs/OFFICIAL_MAP_DEPLOYMENT.md)。下方边界截图为本机历史教学验收，不是官方地图。国家级候选数据：[cnmaps 本地验证](docs/CNMAPS_LOCAL_PREVIEW.md)。

## 功能演示

以下为真实 V3 数据运行截图（不是设计稿、不是第一阶段模拟数据）。第一组为原版验收，第二组为交互和计分改进后的验收。

| 主页 | 游戏工作台 |
|---|---|
| ![真实首页](docs/screenshots/v3/00-v3-home.jpg) | ![原图工作台](docs/screenshots/v3/01-v3-original.jpg) |
| **点击推理** | **特征匹配** |
| ![真实点击推理](docs/screenshots/v3/03-v3-clue.jpg) | ![真实参考匹配](docs/screenshots/v3/04-v3-instance-match.jpg) |
| **照片三维** | **15×15 km 地形** |
| ![单图相对深度](docs/screenshots/v3/05-v3-photo-mesh.jpg) | ![区域地形](docs/screenshots/v3/06-v3-regional-terrain.jpg) |
| **真实新手教程** | **教程的真实几何对应** |
| ![山地练习照片](docs/screenshots/v3/11-v3-tutorial-photo.jpg) | ![匹配实际内点](docs/screenshots/v3/13-v3-tutorial-match.jpg) |
| **定位复盘** | **移动端** |
| ![真实技术复盘](docs/screenshots/v3/07-v3-review.jpg) | ![移动端证据](docs/screenshots/v3/10-v3-mobile-semantic.jpg) |

| 增强起伏及旋转指北针 | 参考全图及匹配区域 |
|---|---|
| ![增强起伏及旋转指北针](docs/screenshots/v3-polish/01-terrain-compass.jpg) | ![独立参考全图](docs/screenshots/v3-polish/04-full-reference.jpg) |
| **定位距离、结果与右侧下一题** | **五题整局匿名结算** |
| ![定位结果同页](docs/screenshots/v3-polish/03-combined-result.jpg) | ![五题结算](docs/screenshots/v3-polish/05-final-score.jpg) |
| **首页排行榜入口** | **移动端排行榜** |
| ![首页匿名排行榜](docs/screenshots/v3-polish/06-lobby-ranked.jpg) | ![移动端匿名排行榜](docs/screenshots/v3-polish/07-mobile-board.jpg) |

[环球寻踪国界判定运行截图](docs/screenshots/locate-boundary/) · [30类气候与新版教程运行截图](docs/screenshots/climate-detail/) · [全部真实 V3 运行截图](docs/screenshots/v3/) · [V3 真实题库与浏览器验收](docs/v3/ACCEPTANCE.md) · [五题对局与界面验收](docs/v3/PLAY_POLISH.md)

- **点击推理**：选择 SAM2.1 实例候选或 SegFormer 语义补充区域，显示识别类别、简洁地理提示和真实计算参数。
- **特征匹配**：查看独立参考全图与实际匹配裁剪区域及相似度；仅在几何验证通过时展示实际对应点，不绘制虚假连线。
- **立体地形**：照片可见面相对深度网格、局部地形、15 × 15 km 区域 DSM；可旋转、缩放，区域地形指北针随视角实时转动，并可切换增强起伏。
- **确认定位与复盘**：自动收起照片定位地图，确认后先显示猜测点、真实点和距离，停止背景自动旋转；同页复盘展示真实图源、地理线索和各项技术效果，从右侧滚轮进入下一题。

## 快速开始

Python 3.11、Node.js 22、Git（或直接下载 [ZIP](https://github.com/ForMallory/Geolens/archive/refs/heads/main.zip)）。

```bash
git clone https://github.com/ForMallory/Geolens.git
cd Geolens
conda create -n geolens python=3.11 -y
conda activate geolens
conda install -c conda-forge nodejs=22 -y
python -m pip install -r requirements.txt
python start.py
```

访问 <http://127.0.0.1:8000/>。首次启动验证并导入真实题库（约200 MB）、从参考原图生成实际裁剪图、构建前端；需预留约1 GB运行空间，首次导入耗时较长。之后数据库和排行榜会保留；每次返回首页或重新打开页面会开始新的游戏，不恢复上次未完成的轮次。更新后使用 `git pull --ff-only origin main`、`python start.py --build`。默认每局5题，开发验收时可通过环境变量 `GEOLENS_QUESTION_COUNT=200` 检查全部题目（非五题轮次不进入排行榜）。

可使用 `python start.py --port 8001` 指定端口。开发模式及服务器配置示例见 [部署指南](docs/DEPLOYMENT.md)。

## 玩法

每题100 EP，观察地图与提交均免费。点击推理10 EP、特征匹配25 EP、立体地形40 EP，购买过的证据免费复看；不存在可靠匹配时不会强行扣费。每轮固定 5 题，每题最高 1000 分、每轮满分 5000 分。Haversine 距离为 `d`（km），`f = exp(-d/2000)`，以定位为主（`900 × f`），剩余 EP 为辅助（`100 × f × 剩余EP/100`）；分别四舍五入后相加，总分越高越好。距真实地点越远，EP 奖励也相应衰减。完成五道非教程真实 V3 题目后由服务端自动记录匿名总分，首页滚轮的「排行榜」展示累计前 10 名；不登录、不注册、不填昵称，提前退出、模拟题、旧版题和教程不计入。首页有独立新手教程，使用真实 V3 山地题图及真实匹配/地形（练习不消耗正式游戏 EP）；普通随机对局不重复抽取这道已公开答案的教程题，明确请求200题用于全量验收时仍含全库。游戏右下角地图模式可在卫星图原图、卫星＋行政区、独立全球气候图之间逐次点击循环切换（30类柯本–盖格细分类、平滑矢量边界），保持相机参数和定位点不变，气候图免费查看、首页只用卫星地图。详见 [全球气候地图来源与复现](docs/CLIMATE_MAP.md)。右侧拨轮支持滚动、键盘和触屏操作，可折叠；照片展开时背景地图模糊，切换定位时恢复清晰地图。

## 环球寻踪

首页右侧拨轮新增独立国家定位小游戏。完整收录按外交部国家名录整理的 195 个国家条目（193 个联合国会员国及两观察员国），以公开首都或行政中心的城市坐标为目标。猜测时仅展示卫星图；定位在目标国境内即准确（0 km），境外显示最近边界连线及误差距离，确认后叠加行政区划；可无限重玩，不计分、不进排行榜，也不需要 AI 模型。详见 [题库来源与规则](docs/CAPITAL_PRACTICE.md)。

## 技术栈

| 模块 | 技术 |
|---|---|
| Web UI | Vue 3、TypeScript、Vite、Vue Router |
| 图像交互 | Canvas / SVG、实例与语义掩膜、像素坐标映射 |
| 地图 | MapLibre GL JS、真实卫星影像、公开行政图层、Köppen–Geiger 全球气候分类 |
| 三维 | Three.js / WebGL、相对深度网格、Copernicus DSM |
| 服务 | FastAPI、Pydantic、Uvicorn、SQLite |
| 离线视觉 | SAM2.1、Grounding DINO、SegFormer、RapidOCR、DINOv2、SIFT/RANSAC、Depth Anything V2 |
| 多模态文字 | Qwen3-VL-4B-Instruct、40类提示工程、证据整理与文本安全筛查 |

## 离线模型流程

本项目不是从零训练一个新的大模型，也没有修改预训练模型权重：以固定版本的多个开源/公开预训练模型执行真实离线推理，并生成可重复使用的地理视觉证据库。

```text
公开图片 + 题库 manifest                     242 张独立参考图
         │                                        │
         ├─ SAM2.1 / Grounding DINO / SegFormer ───┤
         ├─ RapidOCR（题图文字）                    │
         ├─ 实例候选 + 语义连通区域                 │
         ├─ DINOv2 区域描述符 ─── 语义类别约束 + 余弦检索
         │                              └─ SIFT / RANSAC 核验
         ├─ Depth Anything V2 ─── 相对深度 + GLB 可见面
         ├─ Copernicus DSM ────── 局部 / 15×15 km 地形
         └─ Qwen3-VL + V3.0 规则 ── 可核验文字候选 / 补充证据
                       │
                   结构审核与导入
                       │
                   GeoLens 网页
```

### 模型与主要参数

| 模块 | 具体模型 / 方法 | 参数及输出 |
|---|---|---|
| 实例候选 | [SAM2.1 hiera tiny](https://huggingface.co/facebook/sam2.1-hiera-tiny/tree/de431c4043854a71d8101e17995dfe596bf101a5) | 点网格参数32、每批16、预测 IoU≥0.78、稳定度≥0.88、无多层裁剪 |
| 开放词表检测 | [Grounding DINO tiny](https://huggingface.co/IDEA-Research/grounding-dino-tiny/tree/a2bb814dd30d776dcf7e30523b00659f4f141c71) | 框和文本阈值均0.25、标签与候选框 |
| 语义分割 | [SegFormer B0 ADE20K](https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512/tree/489d5cd81a0b59fab9b7ea758d3548ebe99677da) | 像素类别、未覆盖的语义连通区域 |
| OCR | RapidOCR | 可辨文字、区域、多边形与识别分数 |
| 区域特征 | [DINOv2 small](https://huggingface.co/facebook/dinov2-small/tree/ed25f3a31f01632728cabb09d1542f84ab7b0056) | L2归一化的区域描述符、同类独立样本余弦排序，Top-5 |
| 几何验证 | OpenCV SIFT / RANSAC | 双向Lowe比率0.75、3px重投影；至少8内点、内点率≥0.35、源/参考覆盖比≥0.035 |
| 照片深度 | [Depth Anything V2 Small](https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf/tree/5426e4f0f36572d16453bbda7a8389317b1bef99) | 单目相对深度、近视角可见面GLB；不代表测量尺寸 |
| 地形 | 公开 [Copernicus DEM](https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model) | 局部与15×15km范围，30m/90m来源，根据实际有效掩膜处理 |
| 文本推理 | [Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct/tree/ebb281ec70b05090aa6165b016eac8ec08e71b17) | BF16、SDPA、每提示8区域、单模型最多8条提示批量生成、确定性生成；图片与编号局部证据拼图 |

### 文字提示词 V3.0

完整 [最终提示词（40 类）](docs/GeoLens-V3.0.md) 保留原版本及机器输出契约。实际游戏规则包括：

- 车牌只在版式有可靠支持时提供最多大洲级信息，不显示完整号码或国家。
- 路牌、招牌、品牌解释含义、语种与文字体系，不公布能够直接定位的专名。
- 植物说明可靠物种/类群及自然分布；宗教建筑只说明宗教类型。交通方向只输出左/右侧或无法可靠判断；天空与阴影仅天气。
- 特殊地貌在可靠时给出地貌类型及形成环境；电杆、消防栓、建筑等不凭普通外观编造地域标准。
- 独有地理标志奖励要求照片识别、地域独有性、来源地点三个方面独立核验；未核验则不显示。
- 游戏提示不提供操作建议，不直接揭露国家或答案；复盘与游戏提示分离。

## 数据与验证

真实题库（非模拟）：200道公开许可照片，另有242张不作为答题图片的独立参考照片。所有原始来源、作者、许可与哈希在数据清单中。用户可用于本地课程验证；这不是隐藏测试集。

实际离线推理在 RTX PRO 6000 Blackwell 96GB、PyTorch 2.8.0 + CUDA 12.8 环境运行。第一个文字生成任务因 JSON 格式不兼容而中断；修复解析、恢复缓存并补跑后，获得如下真实结果：

| 项目 | 实测数量 |
|---|---:|
| 题图 / 独立参考图 | 200 / 242 |
| SAM2.1 实例候选 | 8,021 |
| 可选择区域（实例 + 语义） | 15,117 |
| Grounding DINO 检测候选框 | 7,168 |
| OCR 识别文本区域 | 66 |
| DINOv2 视觉参考候选（原始 / 展示） | 11,940 / 11,684 |
| 通过严格二维几何验证的候选 | 2 |
| 预定VLM文字区域 / 成功解析原始草稿 | 13,490 / 12,771（94.7%） |
| VLM文字完整题目 | 192 / 200 |
| 余下8题人工证据整理 | 784个可选区域（719个原计划VLM区域），227个基于图像的补充提示，557个谨慎回退 |
| 局部 / 15×15km地形 | 200 / 200（区域地形199完整，1题含真实缺失掩膜） |
| GPU存储数值完整性检查 | 200题，0项错误 |

对已生成文字进一步筛查：160道题共1123个显示文本调整记录（66个针对实际选区的人工核对，其他是规则复述、语义冲突等保守筛查；统计为调整项，不代表准确率）。视觉参考候选中的225处检测/语义冲突经保守门控处理；所有实际测量的几何、技术参数和模型输出计数均与文字修订分离。**自动审核通过不等于模型识别准确率或定位准确率。** 最终展示文本的来源分别为：11,648 个模型草稿经保守筛查、1,350 个视觉证据整理项（227个缺失区域补写＋1,123条展示校订）、2,119 个确定性保守提示。没有足够独立证据触发专属地理标志奖励，故本版奖励核验记录为0。页面显式区分 VLM 生成、视觉证据整理和保守提示。未进行新权重训练，也不将人工补写冒充 GPU 推理。

## 模型复用

[完整 GPU 推理包、公开许可输入、参考图库及复现脚本（data/gpu-kit-v3 分支）](https://github.com/ForMallory/Geolens/tree/data/gpu-kit-v3/GeoLens-GPU)。[下载分支 ZIP](https://github.com/ForMallory/Geolens/archive/refs/heads/data/gpu-kit-v3.zip)。

**输入：** 具有来源与许可的 RGB 图片，及 manifest 中的图片尺寸、SHA256、题目/参考角色与用于复盘的公开地点标注。模型文件从上表固定版本单独获取，遵循各自许可；不重复分发权重。

**输出：** 实例掩膜、检测框、语义图/连通区域、OCR、区域特征与视觉候选、实际几何匹配、单图深度/GLB、公开 DSM 网格及带来源的提示与复盘 JSON。可用于图像分析教学、地理知识线索系统、视觉区域检索和离线游戏交互；不属于自动精确定位服务。

在独立 GPU 环境中下载该分支，进入 `GeoLens-GPU`。RTX 5090 / RTX PRO 6000 使用自带 PyTorch 2.8.0 + CUDA 12.8 或更新兼容镜像；已有正确 CUDA PyTorch 环境不要重复安装旧 CUDA 轮子。

```bash
python -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
HF_HUB_OFFLINE=0 bash run.sh pilot prepare
bash run.sh pilot vision
bash run.sh pilot references
bash run.sh pilot dem
bash run.sh pilot match
bash run.sh pilot text
bash run.sh pilot audit
```

先测少量真实图片与解析有效率，再使用 `all`，避免配置错误导致高额无效计算。原 GPU 包 README 提供实际依赖、缓存与分阶段命令；网页运行不需要执行这些 GPU 步骤。

## 项目结构

```text
frontend/              Vue 界面、地图、三维和交互测试
backend/app/           FastAPI 接口、题库、游戏状态与证据权限
backend/tests/         API、权限、计分与数据导入测试
datasets/v3/           真实题库包、242张参考照片与裁剪索引
datasets/demo/         独立教程与历史模拟演示（明确标注）
datasets/pilot/        25张历史真实试跑（保留回滚）
storage/maps/          地图资产与图源说明
scripts/               真实输出转换、题库验证与导入
docs/                  提示词、截图、架构、部署与测试
start.py               本地启动入口
```

## 限制与改进

- 视觉相似度不是地点概率；候选检测与掩膜存在语义冲突，无法保证覆盖照片中的所有实例。2个几何验证通过的匹配仍不能证明同一地点。
- 地理知识与物种识别依赖可见证据，普通物体或不清楚的选区返回低信息提示。公开图源地点不是现场实测真值；不声称专属特征识别准确率。
- 地图使用 [公开图源与授权说明](docs/MAP_SOURCES.md) 所列 EOX Sentinel-2 Cloudless 约10m影像和 Natural Earth 简化行政区划；仅作本地教育参考，不是官方审图认证，正式境内公开服务仍需依法合规。卫星影像由浏览器 MapLibre 直接请求图源，跨页面复用同一地图，公开本地地图资产设置24小时 HTTP缓存；玩家私有证据仍禁止公共缓存。远程瓦片缓存遵循提供者响应头，不能保证完全离线或永久缓存。
- 单目三维只能近似重建照片可见面，15km地形只展示真实有效掩膜，不提供精细建筑屋顶。未做生产服务器部署、并发负载和地理知识逐项人工准确率评估。

## 测试

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

[V3 最终验收](docs/v3/ACCEPTANCE.md) · [前期验收记录](docs/COMIC_ACCEPTANCE.md) · [地图图源](docs/MAP_SOURCES.md) · [部署指南](docs/DEPLOYMENT.md)
