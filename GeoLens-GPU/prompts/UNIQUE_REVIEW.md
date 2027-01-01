# 专属标志审核（不需要再跑 GPU）
模型的 unique_candidate 只是编辑候选，严禁直接显示。运行 text 后查看
results/v3_all/qa/unique_candidates_review_only.json（仅内部审核）。
结合照片选区、真实答案来源、跨地区制度/分布情况，核实目标与地理专属性。
共享车牌规范、国际流派等不符合。只有独立可靠证据（例如主管机关公开规范）明确支持且排除共用时才批准。
把核验记录加入 verified_unique_markers.json 的 entries，字段如下（下面是结构示例，不是实际数据，不能复制为通过审核的事实）：

    group_id: 与候选一致
    image_sha256: 与候选一致
    target_id: 与候选一致
    prompt_version: 3.0
    prompt_sha256: 与候选一致
    review_status: verified
    target_identification_verified: true
    region_exclusive_verified: true
    answer_region_verified: true
    shared_system: false
    sources: [{url: 权威https来源, evidence: 核验依据}]
    review_note: 明确如何证明专属性、排除共用及核对答案

任何一项未核验一律不批准。审核结果可保守全为空；不强行添加奖励。
更新记录后在 v3 数据包根目录执行：

    .venv/bin/python scripts/apply_verified_markers.py

会就地更新已完成的 v3_all/explanations.json，仅重写奖励句，不进行模型推理。重新运行审计。
