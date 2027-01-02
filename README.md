<div align="center">

# GeoLens

**观察真实照片，解锁视觉证据，推断地理位置。**

融合计算机视觉、多模态推理与全球地图的互动地理游戏。

200 道真实题目 · 242 张独立参考图 · 30 类气候 · 195 国定位练习

**[在线体验 GeoLens](https://mallory.com.cn/geolens/)**

[功能演示](#功能演示) · [快速开始](#快速开始) · [游戏玩法](#游戏玩法) · [技术实现](#技术实现) · [模型与数据](#模型与数据) · [数据来源与许可](#数据来源与许可)

</div>

GeoLens 将实例分割、语义分析、局部特征检索、单目深度及地理知识变成玩家可主动解锁的证据。网页直接读取离线生成的视觉证据库，无需运行 GPU 模型、调用付费大模型 API 或注册账号。

线上版已开放照片推理、卫星影像、国家边界叠加、全球气候图与环球寻踪。国家边界使用部署者确认许可的 cnmaps-data 社区矢量参考，详细图源、处理及许可说明见下文；不使用天地图审图号表述该社区数据。完整本机体验见快速开始。

## 功能演示

以下截图均来自真实 V3 题库与浏览器运行验收，不是设计稿。涉及历史国界图层的截图仅为本机教学预览。

| 首页 | 地理推理工作台 |
|---|---|
| ![当前首页（NASA 离线回退）](docs/screenshots/final/01-home.jpg) | ![真实游戏照片](docs/screenshots/v3/01-v3-original.jpg) |
| **点击推理 · 区域分割与地理线索** | **特征匹配 · 参考全图与局部特征** |
| ![点击推理](docs/screenshots/v3/03-v3-clue.jpg) | ![局部参考匹配](docs/screenshots/v3-polish/04-full-reference.jpg) |
| **单目照片三维** | **15×15 km 地形 · 指北针与增强起伏** |
| ![照片三维](docs/screenshots/v3/05-v3-photo-mesh.jpg) | ![可旋转地形](docs/screenshots/v3-polish/01-terrain-compass.jpg) |
| **全球气候图 · 30 类细分** | **环球寻踪 · 国家边界定位练习（本机）** |
| ![全球气候图](docs/screenshots/climate-detail/05-climate-globe.jpg) | ![环球寻踪](docs/screenshots/locate-boundary/02-mexico-correct.jpg) |
| **定位结果与技术复盘** | **五题结算** |
| ![定位复盘](docs/screenshots/v3-polish/03-combined-result.jpg) | ![五题结算](docs/screenshots/v3-polish/05-final-score.jpg) |
| **首页匿名排行榜** | **新手教程 · 真实几何匹配** |
| ![排行榜](docs/screenshots/v3-polish/06-lobby-ranked.jpg) | ![教程真实匹配](docs/screenshots/v3/13-v3-tutorial-match.jpg) |
| **移动端证据交互** | **移动端气候图** |
| ![移动端证据](docs/screenshots/v3/10-v3-mobile-semantic.jpg) | ![移动端气候](docs/screenshots/climate-detail/07-climate-mobile.jpg) |

更多运行截图：[最终首页与历史来源面板](docs/screenshots/final/) · [真实题库](docs/screenshots/v3/) · [游戏及计分](docs/screenshots/v3-polish/) · [气候图与教程](docs/screenshots/climate-detail/) · [环球寻踪](docs/screenshots/locate-boundary/)

## 快速开始

**环境：** Python 3.11、Node.js 22、Git；网站运行无需 GPU。首次启动导入约 200 MB 的题库并构建前端，建议预留至少 1 GB 空间。

```bash
git clone https://github.com/ForMallory/Geolens.git
cd Geolens
conda create -n geolens python=3.11 -y
conda activate geolens
conda install -c conda-forge nodejs=22 -y
python -m pip install -r requirements.txt
python start.py
```

打开 <http://127.0.0.1:8000/>。端口冲突时可使用 `python start.py --port 8001`。

### 更新已有项目

```bash
git pull --ff-only origin main
python start.py --build
```

### 国家级地图本机体验（可选）

在本机生成 cnmaps 候选国界，不需要地图 Key 或 GPU。PowerShell：

```powershell
python -m pip install cnmaps==2.1.0 cnmaps-data==1.1.2 pycountry
python scripts/prepare_cnmaps_preview.py
$env:GEOLENS_CNMAPS_PREVIEW_DIR = (Resolve-Path 'storage/maps/cnmaps_preview').Path
python start.py --build
```

详见 [本机国界配置](docs/CNMAPS_LOCAL_PREVIEW.md)。公开服务器默认使用独立正式地图配置；经部署者确认使用许可和适用审核后，可显式启用 cnmaps-data 社区矢量参考模式（不使用天地图审图号、无瓦片 API 请求）；未配置可用图层时禁用行政叠加及环球寻踪。不要将社区图层当作正式审定地图。[服务器部署指南](docs/DEPLOYMENT.md) · [正式地图配置](docs/OFFICIAL_MAP_DEPLOYMENT.md)

## 游戏玩法

### 地理推理

每轮五张真实照片，观察照片、选择证据、自由缩放地图、确认定位。返回首页重新计分。

| 工具 | EP 消耗 | 作用 |
|---|---:|---|
| 点击推理 | 10 | 选择实例或语义区域，读取地理线索及视觉技术参数 |
| 特征匹配 | 25 | 比较独立参考全图、实际匹配裁剪和相似度；可靠几何匹配才显示对应点 |
| 立体地形 | 40 | 旋转、缩放照片相对深度及局部、15×15 km DSM |
| 地图与确认 | 免费 | 循环切换卫星、行政（可用时）及气候图，同一地图视角保持不变 |

每题初始 100 EP，已经解锁的证据免费复看；无可靠参考时不强制扣费。满分 1000 分/题、5000 分/轮，以 Haversine 误差距离 `d`（km）为主，剩余 EP 为辅：

```text
f = exp(-d / 2000)
单题分数 = round(900 × f) + round(100 × f × 剩余EP / 100)
```

完整五题对局自动进入服务端匿名前十排行榜，并显示平均误差距离。新手教程、历史模拟题和提前退出不参与排行。独立新手教程使用真实山地题与实际特征匹配。

### 环球寻踪

195 个国家条目（193 个联合国会员国与两个观察员国），以公开首都或行政中心为参考。猜测时仅显示卫星图，确认后显示定位与边界结果：命中目标国境内为 0 km，否则显示到最近边界的误差。可无限重玩，不计分，不入榜。题目与国家名称限于该 195 国名单，不增加省级或地区名称。依赖实际可用的国家级边界配置。

[题库与规则](docs/CAPITAL_PRACTICE.md) · [全球气候分类与图例](docs/CLIMATE_MAP.md)

## 技术实现

| 模块 | 技术 |
|---|---|
| 前端 | Vue 3、TypeScript、Vite、Vue Router、Canvas / SVG |
| 地图与三维 | MapLibre GL JS、Three.js / WebGL、Copernicus DSM、Köppen–Geiger |
| 后端 | FastAPI、Pydantic、Uvicorn、SQLite |
| 计算机视觉 | SAM2.1、Grounding DINO、SegFormer、RapidOCR、DINOv2、SIFT / RANSAC、Depth Anything V2 |
| 多模态推理 | Qwen3-VL-4B-Instruct、40 类提示工程、视觉证据校订 |

```mermaid
flowchart TD
  A["200 张真实题图"] --> B["检测、实例 / 语义分割与 OCR"]
  R["242 张独立参考图"] --> C["DINOv2 局部特征检索"]
  B --> C
  C --> D["SIFT / RANSAC 几何核验"]
  A --> E["Depth Anything V2 / DSM 地形"]
  B --> F["Qwen3-VL + 40 类提示词"]
  D --> G["离线证据库"]
  E --> G
  F --> G
  G --> H["FastAPI + SQLite"]
  H --> I["Vue · MapLibre · Three.js"]
```

## 模型与数据

本项目复用多个固定版本的预训练模型进行离线推理，**没有从零训练或微调新的模型权重**。网页侧只读取结果。实际执行环境：RTX PRO 6000 Blackwell 96 GB、PyTorch 2.8.0 + CUDA 12.8。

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

### 地理提示词

[完整 V3.0 最终提示词（40 类）及输出契约](docs/GeoLens-V3.0.md)。

- 车牌不展示完整号码，只在证据充分时提示大洲范围；文字类解释语种、文字体系和含义，避免直接揭示答案。
- 植物说明可识别类群及自然分布；交通方向只给左侧或右侧；宗教建筑说明宗教类型。
- 特殊地貌说明类型及成因；普通建筑、电杆、消防栓不编造地域独有性。
- 专属地理标志仅在识别、独有性与地点均经独立验证时触发。提示不给操作建议，答案与复盘分离。

### 实际推理结果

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

最终展示文字分为 11,648 个保守筛查后的模型草稿、1,350 个视觉证据整理项（227 个缺失区域补写及 1,123 条校订）和 2,119 个确定性保守提示，共 15,117 个可选区域。8 道题未完成全部 VLM 草稿，以视觉整理与保守回退补足；未将补写冒充 GPU 推理。专属地理标志奖励核验为 0。结构完整性审核不是模型识别或定位准确率。

[真实题库、文字审校与验收详情](docs/v3/ACCEPTANCE.md) · [数据整理记录](docs/v3/editorial_summary.json)

### 开源复用与复现

[GPU 推理包（data/gpu-kit-v3）](https://github.com/ForMallory/Geolens/tree/data/gpu-kit-v3/GeoLens-GPU) · [下载 ZIP](https://github.com/ForMallory/Geolens/archive/refs/heads/data/gpu-kit-v3.zip)

- **输入：** 具有合法来源的 RGB 照片、尺寸、SHA256、题目或参考图角色及可选地点标注。
- **输出：** 实例掩膜、语义图、检测框、OCR、局部描述符、视觉与几何匹配、相对深度 GLB、DSM 地形、带来源的中文提示与复盘 JSON。
- **用途：** 图像区域分析、视觉检索、地理知识教学及离线互动游戏。模型权重按各自许可从固定版本下载，不在本仓库重新分发。

<details>
<summary>GPU 推理环境与分阶段命令</summary>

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

</details>

## 项目结构

```text
GeoLens/
├── frontend/            # Vue 交互、地图、三维与前端测试
├── backend/             # FastAPI、SQLite、证据与计分接口、测试
├── datasets/v3/         # 200 题发布包、242 张参考图、裁剪索引
├── storage/maps/        # 地图资产、来源与校验清单
├── scripts/             # 题库转换、核验、导入与地图准备
├── deploy/              # 服务部署配置
├── docs/                # 提示词、截图、数据、测试与部署
├── requirements.txt
├── environment.yml
└── start.py             # 一键启动入口
```

## 测试与限制

```bash
python -m unittest discover -s backend/tests -v
cd frontend
npm test
npm run build
```

[完整浏览器验收](docs/v3/ACCEPTANCE.md) · [计分与交互验收](docs/v3/PLAY_POLISH.md) · [气候图验收](docs/CLIMATE_MAP.md) · [本机国界核查](docs/CNMAPS_LOCAL_PREVIEW.md)

- 实例候选可能遗漏或重叠，视觉相似度不是地点概率；二维几何匹配也不必然证明同地点。
- 图源坐标来自公开元数据，并非现场测量；地理提示以可见证据为限，未进行逐项人工准确率评估。
- 单目三维只有相对深度和可见面，不是测量级建筑模型；地形源分辨率 30 m / 90 m。
- 在线卫星图依赖图源网络；离线仅提供低精度历史影像。公开服务器地图授权、审图和生产负载测试需独立确认。

## 数据来源与许可

GeoLens 代码、第三方模型、地图与图片的许可彼此独立。保留对应作者、来源和许可；图片裁剪、缩放、矢量化等派生资源遵循原许可（包括适用的署名、修改说明和相同方式共享）。本项目不替代地图提供者的授权或政府审图。

| 资源 | 来源 | 许可与说明 |
|---|---|---|
| 在线卫星影像 | [EOxCloudless](https://cloudless.eox.at/license-non-commercial)，Sentinel-2 2025 | CC BY-NC-SA 4.0；非商业使用，持续保留完整署名，不随仓库分发在线瓦片 |
| 离线影像 | [NASA Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/)、[NOAA ETOPO1](https://www.ncei.noaa.gov/products/etopo-global-relief-model) | 公开历史影像或高程回退，保留来源；[NASA 媒体使用规则](https://www.nasa.gov/nasa-brand-center/images-and-media/) |
| 全球气候 | [Beck et al., Scientific Data (2023)](https://doi.org/10.1038/s41597-023-02549-6) · [原数据](https://doi.org/10.6084/m9.figshare.21789074.v2) | CC BY 4.0；1991–2020，0.1° 源图，30 类矢量化及概览简化 |
| 国家边界与国名 | [cnmaps-data](https://github.com/cnmetlab/cnmaps-data)、[Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) | cnmaps-data 原仓库 MIT；底层数据源为高德及世界银行，[后者 CC BY 4.0](https://datacatalog.worldbank.org/search/dataset/0038272/world-bank-official-boundaries)。当前线上使用 cnmaps-data 1.1.2 的部署者确认许可模式；底层数据再分发和适用审图另行核实。Natural Earth 为公有领域历史教学数据，非当前线上国界图源 |
| 局部与区域三维地形 | [Copernicus DEM](https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model) | GLO-30 / GLO-90 公共数据，保留来源及派生说明 |
| 200 张真实题图 | [Wikimedia Commons](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia) | CC BY / CC BY-SA / CC0 / 公有领域，逐图遵循原许可 |
| 242 张独立参考图 | Wikimedia Commons（180）、[Mapillary](https://help.mapillary.com/hc/en-us/articles/115001770409-CC-BY-SA-license-for-open-data)（29）、[iNaturalist](https://help.inaturalist.org/en/support/solutions/articles/151000169918-can-i-use-the-photos-and-sounds-that-are-posted-on-inaturalist-)（19）、[Zenodo 欧盟车牌](https://zenodo.org/records/3967850) / [摩洛哥车牌](https://zenodo.org/records/17618637)（11）、[CCPD](https://github.com/detectRecog/CCPD)（3） | 按单图许可：CC BY / CC BY-SA / CC0 / 公有领域；CCPD 为 MIT 数据集（Xu et al., ECCV 2018） |

**完整图片署名与来源清单：** [200 张题图 manifest](https://github.com/ForMallory/Geolens/blob/data/gpu-kit-v3/GeoLens-GPU/data/manifest.jsonl) · [242 张参考图 manifest](datasets/v3/reference_sources/manifest.jsonl)。包含原作者、许可、原始页面、图片哈希及处理信息；原始图片和衍生图片不统一采用项目代码许可证。

**在线影像署名：** EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025).

### 三种地图图层：实际图源与处理

游戏共享一个 MapLibre GL JS 地图实例，切换图层时保留位置、缩放和方向。首页固定卫星图，来源在页面底部统一列出，游戏内仅保留当前地图必要的署名及图例。

#### 01 · 卫星影像

- **来源：** [EOxCloudless 2025](https://cloudless.eox.at/documentation/product-list)，由 EOX IT Services GmbH 提供的 Sentinel-2 RGB 无云合成影像，包含经修改的 2025 年 Copernicus Sentinel 数据。
- **技术：** Web Mercator WMTS，256 px 瓦片，原生约 10 m，图源至 Z14 / MapLibre 相机至 Z13；可辨城市街区与建筑群，不提供实时影像或屋顶级细节。按可见区域请求原始瓦片，不随仓库再分发。
- **许可及回退：** [CC BY-NC-SA 4.0 非商业许可](https://cloudless.eox.at/license-non-commercial)，保留原始署名；网络不可用时显示 [NASA Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/) 历史低精度影像，异常环境还可使用 NOAA ETOPO1 高程底图。

#### 02 · 国家边界与中文国名

- **当前来源：** [cnmaps-data v1.1.2](https://github.com/cnmetlab/cnmaps-data)，[上游来源说明](https://cnmaps.readthedocs.io/zh-cn/latest/content/data-sources.html) 标明中国数据由高德整理，其他国家由世界银行整理。海上参考独立包含 [中国政府 2024 年 11 月 10 日公布的黄岩岛领海基线](https://www.fmprc.gov.cn/zyxw/202411/t20241110_11524120.shtml)。
- **技术：** 部署时由 `scripts/prepare_cnmaps_preview.py` 生成 WGS84 GeoJSON/GZIP、国家名称及195个国家练习的陆域多边形，保留中国原始边界，其他国家显示线按概览简化。点位判定使用源陆域几何（无效拓扑修复），不把海域当作陆地；显示和判定数据分离。服务器按清单及 SHA-256 核验后提供文件，浏览器可缓存，不请求天地图瓦片。
- **许可与限制：** cnmaps-data 仓库标注 MIT，不等同底层地图数据拥有通用再分发授权，也不等同政府审图。当前模式由部署者确认所需权利后启用；生成边界文件在服务器本地保存，不随 GeoLens 代码仓库分发。上游已知差异和判定局限见 [CNMAPS_LOCAL_PREVIEW.md](docs/CNMAPS_LOCAL_PREVIEW.md)。有适用许可的天地图官方服务可选作为独立配置，其审图号仅对应实际使用的官方服务，不套用于社区矢量图。

#### 03 · 全球气候图

- **来源：** [Beck et al. (2023), Scientific Data 10, 724](https://doi.org/10.1038/s41597-023-02549-6)，[Köppen–Geiger 原数据（Figshare v2）](https://doi.org/10.6084/m9.figshare.21789074.v2)，1991–2020 气候常态，0.1° 分类源图，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
- **技术：** 五大类、30 个气候子类。GDAL 多边形化、Mapshaper 共边拓扑简化；低缩放使用同一矢量源生成的抗锯齿概览，放大使用矢量边界。图例按气候分类展示，并读取地图中心类别。不是实时天气图；概览、中文译名和矢量化均为派生处理，保留原数据出处。
- **复现：** [完整分类、处理参数和保真度核查](docs/CLIMATE_MAP.md)。

**数据细节：** [地图图源](docs/MAP_SOURCES.md) · [气候图来源](docs/CLIMATE_MAP.md) · [正式地图接入](docs/OFFICIAL_MAP_DEPLOYMENT.md) · [本机候选](docs/CNMAPS_LOCAL_PREVIEW.md)

<div align="center">

[GitHub · ForMallory/Geolens](https://github.com/ForMallory/Geolens)

</div>
