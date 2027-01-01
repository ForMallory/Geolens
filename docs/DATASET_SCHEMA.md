# 离线题库契约 v1.0

**游戏不进行在线模型推理。** `datasets/demo/` 内为公开教学样本（答案及来源故意随仓库交付、方便本地检验），不是隐藏测试集。线上只允许原图、悬停几何和后端已授权资源。正式第二阶段题库放在非公开位置，通过运维导入，不提交到公开 Git 仓库。

## 一个题目，一个目录

```text
question_0001/
  manifest.json
  image.webp
  annotations/
    detection.json
    instances.json
    semantic.png
    semantic_classes.json
    semantic_overlay.png       # 可选的展示缓存
    ocr.json
    classification.json
  masks/                      # 实例 PNG；也可直接使用多边形
  knowledge/clues.json
  matching/
    matches.json
    references/reference_0001.webp
  terrain/
    scales.json
    local/elevation.u16
    regional/elevation.u16
    macro/elevation.u16
  answer.json
  sources.json
```

清单必须含 `schema_version: "1.0"`、`question_id`（与目录名一致）、`is_tutorial`、`question_type`、`data_type`/`data_mode`（demo、model_inference 或 human_verified）、`image: {path,width,height}`、`image_credit: {author,license,license_url}`、`interactive_targets`、`terrain_available`、`files`（检测、实例、语义索引图、语义类别表、OCR、分类、知识、匹配、地形、答案、来源的相对路径）。实际 JSON Schema 见 [schemas/question-v1.schema.json](../schemas/question-v1.schema.json)，包括各关联模型定义；Python CLI 执行额外文件及跨记录一致性检查。

### 坐标与图像资源

统一按经过 EXIF 方向校正、去元数据、保存后的图像像素坐标，左上为原点，X 右、Y 下。bbox 为 `[xmin,ymin,xmax,ymax]`：左上包含、右下排除，`0≤xmin<xmax≤width`，`0≤ymin<ymax≤height`。点坐标范围 `0..width-1 / 0..height-1`。多边形不得退化，关键点为二维像素数组。Canvas/SVG 的缩放、平移与交互命中从同一图像坐标转换。图片均可用 WebP、PNG 或 JPEG，建议 WebP 压缩；路径使用无地名短 ID，禁止绝对路径、上级路径、符号链接及隐藏地理元数据。真实阶段需遵循图片许可，照片及参考图统一移除 EXIF/XMP/IPTC，不把地址或地名放进公开文件名。

| 模型 | 文件和关联字段 |
|---|---|
| Question / ImageAsset | 清单唯一 question_id、图像资源、目标及各文件索引 |
| InteractiveTarget | target_id、geometry_type=bbox/polygon、bbox、可选 polygon、inspect_available、match_available、knowledge_id、match_id、priority。较小具体重叠目标优先，priority 作辅助。 |
| Detection | detection_id、target_id、class_id/class_name、bbox、score/score_type、model_name/version、interactive、knowledge_id、feature_match_id |
| InstanceMask | instance_id、target_id、class_name、bbox、mask、mask_format=polygon/png、image_width/image_height、score、model_name/version。多边形直接使用顶点数组；PNG 使用同尺寸 L/1 无损单通道，背景 0、前景非零。RLE 需在离线适配器转换，当前不直接接收。 |
| SemanticMask | segmentation_id、mask（L 或 P indexed PNG 无损图）、mask_format=indexed_png、image_width/height、classes=[{class_id,class_name,color}]，类别编号 0 为未标注；interactive_regions、model_name/version；可选 overlay_path 是同尺寸 RGBA 展示缓存，非权威类别数据。 |
| OCRResult | ocr_id、target_id、polygon、recognized_text、language、translation、detection_score、recognition_score、language_score、model_name/version。隐藏街名、地址和直指地点的 OCR 文本；保留可推理词形。 |
| ClassificationResult | classification_id、target_id、category、predicted_label、candidate_labels、score/score_type、model_name/version |
| KnowledgeClue | knowledge_id、category、title/label、description、professional_attributes、uncertainty、methods/related_methods、knowledge_source、review_status、score/score_type。同 knowledge_id 去重。 |
| FeatureMatch / ReferenceImage | match_id、source_target_id、reference_image_id、reference_image={path,width,height,image_credit}、source_target_geometry、reference_target_geometry、source_keypoints、reference_keypoints、matches（零起始索引对，仅列有效内点）、similarity_score、similarity_metric、local_match_count（候选）、inlier_count、inlier_ratio、geometric_verification、matching_method、model_name/version。一个目标只返回一张整图；没有可靠几何对应则 matches=[]，不得为视觉相似强画线。 |
| TerrainData | terrain_id、scale_id、width/height、extent_width_m/height_m、resolution_m、elevation_min/max、elevation_unit=m、heightmap_resource、heightmap_format=uint16_le、nodata_value=65535、mesh_parameters、color_mapping、vertical_exaggeration、local_coordinate_system=local_xyz。见下。 |
| GroundTruth | answer.json：latitude、longitude、label、explanation、location_provenance。提交前绝不通过普通题目响应返回。 |
| DataProvenance | sources.json：data_provenance、image、references、dem、maps、models、review_status。图像/参考记录含 source_url,author,license,license_url,processing；模型记录版本、推理时间（模拟为 null）、生成方式及审核状态。 |
| GameSession / ToolUsage / ScoreResult | 由后端数据库维护，非离线包字段，不允许由题库导入器提供或修改。 |

### 地形矩阵

三个 `scale_id` 为 `local`、`regional`、`macro`，演示范围为 10/50/200 km，96×96 样点；采样间距 = 范围/(样点数-1)。二进制为小端无符号 16 位整数米（`Uint16Array`/DataView littleEndian），长度严格等于 width×height×2。65535 作 NoData；现有 DEM 均为非负陆地高程，真实数据如含负高程需额外支持带偏移/有符号版本，不能直接截断作为真实数据。二维色标、三角网格共用与全球地形一致的绝对米值色标；不得每个题各自归一化。仅局部 XYZ，北方为 -Z，不含地理配准或观测点位置。

当前 DEM 是基于固定种子的程序高程场，不是照片的单目重建，也不是拍摄地的实测 DEM。多尺度共享局部坐标函数，分辨率变化只用于演示视觉层；无需任何 GPU/CUDA。

### 演示数据与真实数据区别

本阶段有 1 道教学示例与 5 道正式演示题（城市、乡村、建筑、山地、沿海）。所有主图及参考图为 Commons 授权实际照片；坐标来自源页面公开 camera location 元数据，精度未经现场核验。手工示例几何依据照片中局部对象描画，非算法精度验证；示例分数、特征相似度、候选数、分割结果、地形均明确为 demo。部分同一建筑/招牌参考图的对应点经人工选取用于可视化，RANSAC 内点数为流程演示；非实际匹配性能。山地题中的回头弯比较使用跨国的沿海道路参考图，但没有局部几何连线；公开出处与说明仅复盘可见。真实数据必须替换为实际模型输出，保留不确定性、审核及版本，不能把分数当作地理预测概率。

主/参考图的一般作者、许可证可在游戏前显示，精确题目来源标题及原始来源 URL 因可能泄题仅在复盘公开。每张图的原作者、出处、许可、处理说明也在离线包来源记录和 [示例题库版权说明](../datasets/README.md) 中。许可证为素材对应的 CC BY/CC BY-SA 或公有领域，并非代码许可证。

### 导入、安全、校验

```bash
python scripts/validate_dataset.py --source datasets/demo
python scripts/import_dataset.py --source datasets/demo --dry-run
python scripts/import_dataset.py --source datasets/demo
python -m unittest discover -s scripts/tests -v
```

导入器可接收单题文件夹或包含题目目录的批量文件夹，`--storage` 指定隔离存储。校验全批、复制至目标同文件系统暂存目录、重新校验副本、SQLite BEGIN IMMEDIATE 检查冲突/插入记录、原子移动题目目录，最后 COMMIT；异常 rollback 并删除本次临时目录和本次移动文件，不删除已有库。重复题目 ID、相同图像 SHA256、第二份教学题、未支持 schema、无有效文件、非法几何/索引、非法 mask/DEM 编码和地理元数据均拒绝。正常异常回滚有测试；操作系统掉电/kill -9 可能留下孤立受保护目录，需运维核对 SQLite 行后处理（拒绝自动覆盖）。


### 真实试跑扩展（向后兼容演示包）

真实预览支持 bbox 局部行优先 RLE（`mask_runs` 为 start,length 对），用于精确点选和相同像素上重叠实例切换；`polygons` 仅为可视化简化轮廓。高置信天空与目标框冲突时显示保守线索，不篡改原始检测输出。不具备独立置信度的语义备选区不填写虚假 score。点选资源在提交前仅提供无地名 ID 与几何。

真实 15km DSM 使用小端 float32 米值，NaN 为 NoData，保留负高程及缺失掩膜；前端不绘制缺失三角面。相对深度 GLB 只允许授权解锁后读取，不代表完整三维测量。试玩包用 `datasets/pilot/pilot_*.zip` 保存，每题主图只存一次；安装器按参考 ID 恢复同批真实参考图，再走原有校验和事务式导入。用户已有 demo 库和会话不会覆盖。
