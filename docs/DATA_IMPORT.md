# 导入题库

从仓库根目录执行：
```text
python scripts/validate_dataset.py --source datasets/demo
python scripts/import_dataset.py --source datasets/demo --dry-run
python scripts/import_dataset.py --source datasets/demo
```
也可以指向独立题目目录。通过 --storage 指定另一个隔离目标（需同 GEOLENS_STORAGE 指向匹配）。数据在验证成功前不会写入目标数据表；冲突或非法文件应返回非零状态并保留已有数据。部署时仅保存有授权的题目，禁止直接公开 storage 和真实来源（包括地理 EXIF、源 URL 及真实坐标）。

第二阶段由独立 GPU 工作流生成真实输出，固定版本及模型分数类型。保留原始照片/参考照片许可证及出处；模型输出经校验、必要时人工审核；没有精确匹配时保持空匹配索引且说明信心来源，不伪造识别结果。演示数据与真实数据结构相同。详细字段见 DATASET_SCHEMA.md 与 schemas/。
