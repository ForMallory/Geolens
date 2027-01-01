# GeoLens 正式 GPU 数据包 V3.0

**200张真实题目 + 242张独立真实参考图，40类新文字规则。** 使用固定版本的预训练模型离线推理，不进行模型微调，不需要 API Key，不用重新下载昨天已缓存的六个权重。题库图与参考库严格分离；参考图不能进入游戏题目。图片逐张记录来源、许可、署名、哈希及题目公开地理坐标（坐标未经实地核实）。

## AutoDL 原实例（推荐）

先在原来的 **无卡模式** 中进入 /root/autodl-tmp，上传 V3 ZIP 并解压。新旧目录分开，不覆盖之前的文件和 25 张已运行的结果。

    cd /root/autodl-tmp
    unzip -q Geolens-data-gpu-kit-v3.zip
    cd Geolens-data-gpu-kit-v3/GeoLens-GPU
    bash reuse_autodl_v2.sh

此命令链接原环境和缓存，离线核对六个模型快照。如果旧目录不同，传入实际旧目录路径。不要删除旧目录。若缓存不存在，应先另行安装准备，不能直接假设模型已存在。

可先在无卡模式生成地形，降低 GPU 计费时长：

    bash run.sh all dem

若地形下载超时，可单独重试；网络失败或无覆盖不伪造高程。15×15 km 地形仅约90m粗略网格；不提供屋顶或精确建筑结构。单图相对深度另外在GPU运行。

随后在控制台关机、按有卡模式开机。进入相同 V3 目录：

    cd /root/autodl-tmp/Geolens-data-gpu-kit-v3/GeoLens-GPU
    nvidia-smi
    HF_HUB_OFFLINE=1 GEOLENS_VLM_PARALLEL=8 GEOLENS_VLM_BATCH=8 bash run.sh all full

RTX PRO 6000 96GB 之前实测 8 个并行批次成功；V3 提示与参考图不同，实际速度和显存以运行日志为准。显存不足时将并行数降至4或2，再次执行相同命令断点续跑。如果全量前想做新规则小试：

    HF_HUB_OFFLINE=1 GEOLENS_VLM_PARALLEL=8 bash run.sh pilot full

pilot 和 all 使用同一个独立参考库；正式模式会复用内容和配置一致的小试文件。旧 v2 结果仅复用同一图片 SHA、同配置的 SAM/语义/OCR/深度/DEM 等；新分割标签、特征匹配及文本应重新生成，不复用旧版文字。

## 分阶段（可重跑）

    bash run.sh all vision      # GPU: SAM、目标检测、语义、OCR、DINO及单图相对深度
    bash run.sh all references  # GPU: 242张参考的视觉特征，不做地形/深度/文本
    bash run.sh all dem         # CPU: 两尺度公开DSM，不需要GPU
    bash run.sh all match       # CPU: 真实DINO特征匹配和几何验证
    bash run.sh all text        # GPU: 40类提示、实际参考图与答案复盘
    bash run.sh all audit       # CPU: 完整度检查

若全量运行途中断开浏览器，不保证终端进程继续。建议使用 tmux 或 nohup（平台支持时）；先检查正在运行的进程，避免重复启动同一任务。

## 验收与打包

查看 results/v3_all/qa/v3_summary.json、summary.json、v3_details.json 和质量检查图；审计通过表示结构完整，不代表地理准确性。原图与真实匹配均需人工审核，失败的区域不宣称识别成功。

    bash pack_results.sh all

生成 ../GeoLens_v3_all_results.tar.gz 并校验。先确认成功，再在 AutoDL 控制台关机（不等于释放数据盘）。后续无卡开机下载结果并交给 Dot 审核、接入网站。不要上传 .venv、权重、DEM原始缓存。

## 提示与专属标志

- 最终40类完整提示：prompts/GeoLens-V3.0.md
- 奖励句：看图真准，你找到了该地特有的地理标志！
- 只有通过独立来源核验、目标识别、地理专属性及答案一致性，且排除多地共用体系后才触发。未经核验的候选默认不显示。
- 模型候选统一保存到 QA 内部审核清单，后续审核见 prompts/UNIQUE_REVIEW.md；核验后重写奖励，不需再跑GPU。
- 提示与答案复盘严格分开，来源/坐标/答案/原始 OCR 或模型候选不得公开给未答题玩家。
- 技术分析直接使用实际计算值，不由大模型编造；DINO 相似不是地理概率，SIFT几何内点也不直接证明同一地点。

## 全新机器安装（仅没有旧缓存时）
Python 3.10–3.12、兼容CUDA的PyTorch环境。运行 bash install.sh 再执行 HF_HUB_OFFLINE=0 bash run.sh pilot prepare。已有 AutoDL 环境不要重装。权重固定官方版本，详见 scripts/model_specs.py。

## V3 交付校验
- 200 道题：保留原138张并更换62张明显泄题或边缘高风险图。城市街道33、乡村45、建筑44、山地42、海岸/港口36；独立参考242张（157+85），严格零重复 SHA。共442张真实照片。
- data/QUESTION_AUDIT.md、question_audit.csv、replacement_map.csv/.jsonl、summary.json：筛选与替换记录、来源/照片哈希、数量。视觉检查与辅助OCR不是隐藏文字绝对无风险的证明。
- 19张与旧小试内容一致，原模型缓存可通过复用脚本安全保留；新检测标签和匹配、V3文字需要计算。
- 442张输入解码、尺寸、EXIF、来源、哈希和角色分离检查通过，14项离线逻辑测试通过（测试使用明确标记的合成软件夹具；未发布任何虚构模型结果）。新一轮CUDA模型实际推理需要由AutoDL运行，不能把代码测试视作地理准确性验证。
