# GeoLens GPU 运行包 V2（357张照片）

**替换上一版 ZIP。无需训练模型，不需要 API Key。** 完整真实输入、离线视觉推理、相对深度3D、多档真实地形、可编辑多版本中文文字和质量检查脚本。用户租GPU自行执行，未在 Dot 云端运行 V2 模型。

## 1. 数据
- 200张题目候选 + 157张额外参考候选 = 357张独立真实照片。逐张附来源、作者、许可和公开地点标注；坐标不是地面核验值。见 data/manifest.jsonl 与 data/ATTRIBUTIONS.md。
- 25张小试数据已预处理真实3×3km局部地形（山区5×5km）与15×15km粗地形。15km为167×167网格，约90m采样；24张有效覆盖100%，1张约92.2%（缺失处保留无效掩码）。没有模拟地形。
- 全量357张用于分割与特征匹配；只给200张题目候选生成照片3D、地形和文字，参考池不必重复生成。25张小试相互匹配，全量重新匹配到157张独立参考池。
- Natural Earth 1:10m Map Units 统计326张点落入46个地图单元，31张边界/海岸点未严格匹配。按10km距离聚类357张得151簇（200题目照片94簇）；不代表357独立地点或已核验答案。素材偏向亚洲等地区。
- 游戏作答前不得显示原文件名、真实坐标、答案复盘、确切地址或参考图地理标注。不要公开原始 manifest 作为在线题库答案。CC BY-SA衍生素材遵原许可，保留署名。

## 2. 租GPU
1. AutoDL：https://www.autodl.com/ → 控制台 → 租用实例 → 4090/4090D 24GB ×1，按量，约8核CPU、32GB内存，建议100GB以上可用持久磁盘，选PyTorch CUDA镜像和Python 3.10–3.12。详见 https://www.autodl.com/docs/quick_start/ 。
2. 阿里云官方 ECS 规格表没有列RTX 4090：可选 PAI DSW 全卡A10 24GB或L20 48GB（库存、价格以控制台为准）。https://help.aliyun.com/zh/pai/create-and-manage-dsw-instances 。
3. 选择CUDA 12.6兼容驱动，短期按量，不需要多卡或部署网站。先备份结果再停止/释放；关闭浏览器不等于关机。
4. AutoDL可在**无卡模式**上传、安装、预下载权重（低配小额按量费用，实时以控制台为准），下载后关机并正常GPU开机。https://docs.autodl.com/best_practices/parallel/save_money 。无卡模式不保证重新获卡；若安装内存不足，正常GPU开机安装。
5. AutoDL数据盘通常为 /root/autodl-tmp，建议在持久数据盘解压运行，防止系统盘不足；其它平台选自己的持久盘。

## 3. 安装并提前下载权重
JupyterLab左侧上传 GeoLens_GPU_357_v2.zip，Terminal进入ZIP目录：

    unzip GeoLens_GPU_357_v2.zip
    cd GeoLens-GPU
    python --version
    bash install.sh

无卡开机时用 SKIP_CUDA_CHECK=1 bash install.sh 替代最后一行；有GPU后用 nvidia-smi 确认。脚本创建.venv，安装官方 PyTorch 2.7.1/torchvision 0.22.1 cu126 及 Transformers 4.57.3 等。PyTorch下载另外占几GB：https://pytorch.org/get-started/previous-versions/ 。

提前下载约9.93GB官方模型权重：

    bash run.sh pilot prepare

缓存默认 model_cache/，不要删除。脚本固定实际官方revision，不需要API Key：
- SAM2.1 Tiny (156MB): https://huggingface.co/facebook/sam2.1-hiera-tiny
- Grounding DINO Tiny (689MB): https://huggingface.co/IDEA-Research/grounding-dino-tiny
- SegFormer B0 (15MB): https://huggingface.co/nvidia/segformer-b0-finetuned-ade-512-512
- DINOv2 Small (88MB): https://huggingface.co/facebook/dinov2-small
- Depth Anything V2 Small (99MB): https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf
- Qwen3-VL-4B-Instruct (BF16约8.88GB): https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct
- RapidOCR CPU 随pip包安装，默认偏中英；OpenCV SIFT/RANSAC随pip安装。
- Copernicus DSM: https://registry.opendata.aws/copernicus-dem/ ，25张小试两档高程已做好，其余题目获取真实公开瓦片。覆盖不足保留掩码/失败，不伪造。

如果模型下载失败请检查网络；不要换不可信权重来源。

## 4. 先跑25张
开启GPU后，进入GeoLens-GPU：

    nvidia-smi
    bash run.sh pilot full

25张先看 results/pilot/qa/v2_summary.json。不要套之前仅视觉模型的耗时估计：本版增加Qwen逐批生成，可能几十分钟至数小时，取决于提案数量和生成速度；按实际日志决定全量时长。少量运行确认效果后再全量。
如果显存不足，SAM_BATCH=8 bash run.sh pilot vision；VLM显存不足，GEOLENS_VLM_BATCH=4 bash run.sh pilot text。默认所有SAM2提案和面积≥0.2%的语义备选区域生成独立VLM文字；更小语义碎片使用真实数据模板，不伪称实例。只想做快速文字小试可运行：

    GEOLENS_VLM_MAX_FEATURES=12 bash run.sh pilot text

即每图最多12个显著特征用VLM，其余仍有模板解释。回复普通文本不可视作最终事实，需人工审核。模型解析失败保留原文与模板，重跑text阶段只重试缺失/无效批次。仅修改展示文案不必重复模型。

## 5. 全量
确认25张后，在同目录运行：

    bash run.sh all full

同配置小试结果（视觉、深度、VLM原始批次）自动复用。不同参考池重新计算匹配和技术统计。断点继续同命令。不要改 SAM_GRID 或阈值后混用旧结果；特意修改参数时先单独备份旧结果并清洗输出目录。GPU/CPU可拆阶段：

    bash run.sh all vision   # GPU识别、分割、特征、照片3D；OCR CPU
    bash run.sh all dem      # CPU两档地形
    bash run.sh all match    # CPU匹配
    bash run.sh all text     # GPU逐特征文字
    bash run.sh all audit    # CPU质量检查

全量地形下载需数GB原始瓦片，DEM、匹配和审计可以在独立非GPU环境运行以节省费用，但必须保存完整目录和Python环境；AutoDL无卡仅低配，可能不能胜任全量匹配。

## 6. 每个题目的实际输出
results/<pilot|all>/<raw_id>/:
- sam_masks.npz、sam_instances.json、semantic.png/json、semantic_fallback.png/json：真实实例候选和可选语义备选区域、覆盖、像素数、预测分数。
- detections.json、ocr.json、features.npz/json、matching.json：真实检测、OCR、特征、余弦相似度和几何内点。相似度不是同地概率。
- photo_depth.npz / photo_depth.json / photo_scene.glb：单目相对深度、可见面RGB彩色网格，支持浏览器小角度旋转缩放（比如±15°）。隐藏背面没有重建，尺寸不是测量值。
- terrain_local.npz/json、terrain_15km.npz/json：真实signed float32米高程，显式有效掩码。15km仅约90m采样，无精确建筑结构。游戏禁止提前展示经纬度、地名或源URL。
- explanations.json：每个特征的2种提示、2种推理、局限、实际技术参数、来源与审核状态。文本可以自由修改，参数不能由VLM编造。
- answer_review.json：出答案后才可用，来源信息及两套复盘草稿、真实证据计数。严禁宣称未证实的地区独特性。
- vlm_batches/*.json、answer_review_vlm_raw.json：真实生成原文，便于修改和重新解析；不公开。
- qa/v2_summary.json / v2_details.json / summary.json / metrics.json / review sheets：结构检查、真实耗时与问题，不代表实际模型准确率或地理事实核验。

完成后打包，在JupyterLab下载安装包：

    tar -czf GeoLens_results_v2.tar.gz results logs data/manifest.jsonl data/pilot25.jsonl data/ATTRIBUTIONS.md
    ls -lh GeoLens_results_v2.tar.gz

确认下载成功再停止或释放实例。把结果包发给dot进行人工质检和网站接入。不需要上传权重、venv、DEM原始缓存到2核2GB网站服务器。

## 7. 验证状态
357张文件校验、25张两个尺度的真高程校验、GLB导出及文本JSON解析/真实参数模板3个离线逻辑测试通过。确认Transformers 4.57.3可导入所需模型类；已查官方权重和固定revision。没有重新运行GPU或CPU视觉模型，CUDA端到端仍需租卡实测。现有网站没有改动，输出尚未导入网站结构。建筑3D是可见面相对重建，不能当作实测建筑背面或完整结构。所有地理推理文案必须经人工复核。
