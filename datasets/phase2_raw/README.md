# GeoLens 第二阶段 · 200 组真实地理图像素材

本目录是供**后续题库标注、模型推理和人工复核**使用的真实照片原始素材集，并不是可直接导入 GeoLens 的完整题包。200 组均包含一张独立主图、公开来源坐标、作者与许可、一个同类参考候选 ID。没有生成任何目标检测、实例分割、语义分割、OCR、分类、DINO 特征匹配或 DEM 结果。

> **答案隔离：** 清单包含真实位置和文件原始标题，禁止把整个目录作为网站静态文件公开，禁止自动导入游戏题库。玩家端仅应获取经完整题包审核后允许公开的资源。GitHub 仓库资料不等同于游戏 API 的公开资源。

## 数量和质量

| 场景 | 数量 |
|---|---:|
| 城市街道 | 39 |
| 乡村与聚落道路 | 43 |
| 建筑外观 | 42 |
| 山地道路及聚落 | 42 |
| 海岸道路与港口 | 34 |
| **合计** | **200** |

- 1961 项不同文件的合规元数据候选，经关键词与地理范围检索发现；454 张实际下载缩略图经过接触表逐张目视筛选，226 张通过两轮视觉筛查，最终挑选 200 张。对近似重复图、集中坐标和存在省略作者名的记录进行后续过滤。
- 200 张主图大小合计 **29.87 MB（28.48 MiB）**；RGB WebP，宽度 850–1000、高度 500–900 像素；去除 EXIF、XMP、IPTC 和 ICC 元数据。照片按原比例缩放，无裁切，无生成式修改。
- 69 个不同发现查询。按发现查询分组：亚洲（含西亚）77、欧洲31、非洲30、大洋洲31、美洲31。此为搜索范围分布，不是行政区反向地理编码统计，不代表均匀抽样。
- 200 个同类参考 ID 均不同于主图，且优先来自不同发现地区；是供后续检索的粗粒度候选，并不说明参考图与主图一定有相似局部结构，也不构成同地点或同国家证据。
- 许可证逐图保留，合计 CC BY-SA 113、CC BY 63、CC0 20、公共领域 4。

## 文件结构

```
phase2_raw/
├── images/                 # raw_0001.webp – raw_0200.webp，中性文件名
├── manifest.jsonl          # 每行一组，完整机器可读元数据
├── manifest.csv            # Excel/LibreOffice/经纬度分析使用，UTF-8 BOM
├── ATTRIBUTIONS.md         # 逐图作者、来源文件页及许可证链接
├── visual_review.csv       # 实际筛查记录、最终入选 ID 和原因
├── summary.json            # 统计
├── collect_candidates.py   # Commons 检索、候选下载、归一化、接触表
├── finalize_collection.py  # 根据视觉筛查决策进行挑选和写清单
├── rebuild_images.py       # 使用已发布清单原链接独立重建并比对 SHA256
└── validate_assets.py      # 离线一致性与内容完整性校验
```

## 清单关键字段

| 字段 | 含义 |
|---|---|
| `group_id`, `image_path` | 唯一中性 ID 和相对图片路径 |
| `category`, `category_cn` | 目视粗粒度场景（并非模型分类结果） |
| `latitude`, `longitude`, `coordinate_source_type`, `coordinate_source_url` | 取自 Commons 文件页公开 GPSLatitude/GPSLongitude 元数据 |
| `coordinate_reliability`, `commons_associated_coordinates` | 坐标限制声明及可用的公开页面附带坐标 |
| `author`, `license`, `license_url`, `source_page`, `original_image_url`, `thumb_url` | 原图出处、作者、许可与核验网址 |
| `commons_original_sha1` | Commons API 返回的原图 SHA1 字符串，原样保留，不转码；本批均为 40 字符十六进制 |
| `width`, `height`, `sha256`, `blake2b_256`, `dhash64`, `phash63` | 实际发放文件尺寸及精确/感知哈希 |
| `reference_candidate_id`, `reference_relationship` | 同类参考素材候选 ID 及限制说明 |
| `provenance`, `data_mode`, `user_model_status`, `dem_status`, `annotation_status`, `import_status` | 核心状态，未执行视觉模型、未生成地形/标注、不完整题包 |

坐标不是虚构，也没有用地点名称猜测坐标，但照片文件页提供的地理标签可能描述摄影点或目标物位置；没有重做现场测绘或验证摄影方向。后续用于评分前应核实照片拍摄点的精度。原始文件页日期是提供者记录，可能是上传日期而非拍摄日期。

目视筛选优先户外人类活动线索、道路、建筑和地形，也保留部分具有地貌线索的环境场景；尽量剔除室内、动物、截图、地图、近景隐私主体、明显车牌/地址和重复角度。虽对多处同一建筑的重复视角进行了二次剔除，素材中仍可能存在相邻地点或同一场景的不同视角；若用于训练与评估，应按地点聚类后分割，避免同一地点跨集合。接触表尺度有限，不能保证原尺寸小字无地址等线索，也不保证所有跨角度近似图都被感知哈希捕捉；该阶段的筛选不替代正式题包审核。

## 验证与重建

项目既有 Python 环境可用；素材处理仅依赖 Python 3.11+、Pillow（实际执行 13.0.0）、NumPy（实际执行 2.4.6），不需要 GPU、模型或密钥。

从仓库根目录执行：

```bash
python datasets/phase2_raw/validate_assets.py
```

实际校验通过 200 组：文件名、图片解码、真实尺寸、SHA256/BLAKE2b、感知哈希、EXIF/XMP/IPTC/ICC 清理、元数据许可/作者/坐标范围、主图与一期演示图的近重复检查、参考候选关联、清单/统计/筛选记录一致性；坐标与许可的外部最新状态仍应通过原始文件页独立核验。

可以按已发布记录重建少量图片或全部图片，输出至独立目录并验证原发布 SHA256，**不覆盖发放文件**：

```bash
python datasets/phase2_raw/rebuild_images.py --limit 3
python datasets/phase2_raw/rebuild_images.py --limit 0 --output /tmp/geolens-rebuilt
```

重建需要网络；外部图片或缩略图编码版本可能变化，字节哈希不匹配会明确报错。若要扩大搜索，可用 `collect_candidates.py --search`、`--search --geo`、`--download --limit-per-category 100` 和 `--sheets`；新候选必须重新人工筛查，不能自动入选。开发缓存不随仓库发布。最终清单已包含固定来源，可以直接使用现成图片，完全不依赖重建。

## 授权与来源

全部来源为 [Wikimedia Commons](https://commons.wikimedia.org/)，具体许可见 [ATTRIBUTIONS.md](ATTRIBUTIONS.md) 和逐图清单。图片保留原许可及作者署名；CC BY-SA 图片转换后的衍生版本仍按对应 CC BY-SA 同版本分发。项目代码许可证不覆盖这些第三方照片，公共领域资料亦保留来源；其他权利仍应按原文件页说明复查。脚本没有抓取非公开素材或未经许可的商业图库。

## 空间近邻分组（独立审核）

新增 `spatial_clusters.csv`，使用清单公开坐标的 Haversine 距离构建相邻阈值连通分量。200 张主图在 1 km 阈值下形成 126 个坐标簇，在 10 km 阈值下形成 94 个坐标簇。它们是坐标聚类，不是独立场景或精确摄影地点认证；同簇、同建筑和关联参考应在后续划分训练/评估集合时整体考虑，不用于虚增样本量。

用 `python datasets/phase2_raw/cluster_locations.py` 可从已保存元数据重算空间分组。无第三方模型或在线查询。

### 来源抽样复核

固定随机种子 20270101，从最终 200 组独立抽取十条：raw_0138、0064、0168、0125、0172、0194、0002、0060、0091、0159。通过 Wikimedia Commons 文件页 API 重新读取公开的地理元数据、源图 SHA1、许可证，**10/10 三项均一致**。这是抽样核验而非对每一照片许可证作法律保证；正式发布题库仍须按各文件页独立复查。
