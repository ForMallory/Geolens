# REST API

基础路径 `/api/v1`，交互式 OpenAPI 浏览器 `/docs`，规范 `/openapi.json`。游戏接口使用 `Authorization: Bearer <token>`（由创建会话返回，仅持有者可访问）。

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | /tutorial | 免费完整指导样本 |
| POST | /sessions | 新一局（默认为5题，可配置） |
| GET | /sessions/{id} | 状态与余额 |
| GET | /sessions/{id}/question | 当前题：原图/尺寸/基础覆盖，不返回答案 |
| POST | /sessions/{id}/inspect | 鉴定，10 EP |
| POST | /sessions/{id}/match | 比较，25 EP |
| POST | /sessions/{id}/terrain | 三尺度高程，40 EP |
| GET | /sessions/{id}/unlocked | 已解锁内容、余额、工具记录 |
| POST | /sessions/{id}/submit | 提交定位及评分，幂等 |
| GET | /sessions/{id}/review | 提交后免费完整复盘 |
| POST | /sessions/{id}/next | 下一题或完局 |
| GET | /sessions/{id}/summary | 整局统计 |
| GET | /maps/config | 地图资源路径、默认公开领域行政图层、可选授权行政图层、卫星回退范围和独立DEM色标 |
| GET | /health | 服务及题库状态 |

工具请求 `{"question_id":"question_0001","target_id":"t01","request_id":"唯一请求ID"}`，地形无需 target_id；提交使用 `{"question_id":"…","latitude":0,"longitude":0,"request_id":"唯一请求ID"}`。同一 request_id 的重复请求返回第一次结果；同一知识或工具已解锁亦不重复扣费。响应 `charged_ep` 和 `remaining_ep` 由后端计算，客户端不得自增。照片、匹配、DEM 等从 API 返回的资源 URL 读取；游戏资产须发送 Bearer，未授权和锁定返回错误。历史题不能通过猜 URL 提前解锁。错误信息遵循 `{"detail":{"code":"…","message":"…"}}`。

正式测试时务必使用导入后的离线题库。详细字段以项目 OpenAPI JSON 为准。
