# 部署与运行

本项目 V3 运行时离线读取 200 道真实题目与 242 张独立参考照片，无需 CUDA、PyTorch、大模型在线推理、账户或充值服务。禁止将整个项目目录设为 Web 根目录。示例 Nginx/systemd 不会自动启动服务，也不会修改现有站点。地图为开发占位图层，未经中国主管部门审图；公开服务上线前必须补齐授权及适用审查，详细见下方。

## 本机开发（Windows PowerShell 或 Linux）
```text
git clone https://github.com/ForMallory/Geolens.git
cd Geolens
conda create -n geolens python=3.11 -y
conda activate geolens
conda install -n geolens -c conda-forge nodejs=22 -y
python -m pip install -r requirements.txt
python start.py --prepare-only
cd frontend
npm ci
npm run dev
```
另一个终端回到项目根目录，激活同一环境：
```text
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
访问 http://127.0.0.1:5173/，Swagger http://127.0.0.1:8000/docs，健康检查 http://127.0.0.1:8000/api/v1/health。

## 构建与单服务启动
```text
python start.py --build
```
访问 http://127.0.0.1:8000/，只挂载 frontend/dist，离线题库、真实答案、源代码不作为静态资源。

## Linux 2 核 2 GB 与已有站点共存
1. 建独立低权限账号/目录/Conda 环境，不动 base/其他环境。确认端口 8010、域名或子路径不冲突。
2. 使用服务运行账号和独立环境，在项目根目录设置与 systemd 同一个绝对 `GEOLENS_STORAGE` 路径，再执行 `python start.py --prepare-only --build`（首次导入较慢；应看到 200 道 V3 完整题目及 242 张参考图的校验回执）。此命令会预备地图、题库及前端，不启动 HTTP。部署时保留仓库的 `datasets/v3/reference_sources`，全图对比使用原始参考图。不要将 storage 或数据根目录暴露为 Web 静态目录。把 .env.example 中需要的变量以环境变量设置。
3. 将 deploy/geolens.service 按实际绝对路径、账号调整并审查。独立域名使用默认 root path；子路径要在 ExecStart 加 `--root-path /geolens`。Nginx 使用 deploy/geolens.nginx.conf 的对应配置，不开放 storage。
4. 管理员核验后再启用，示例命令 `sudo systemctl daemon-reload`、`sudo systemctl enable --now geolens`；`sudo nginx -t` 成功后方可 reload Nginx。
5. 检查 `systemctl status geolens`、`journalctl -u geolens -n 100 --no-pager` 和健康接口；再实际开启新游戏确认题号为 V3、教程为真实题，以及匿名排行榜接口可用。排行榜与题库会话同存 SQLite，部署重启及更新时务必保留同一 storage。更新代码后执行 `python start.py --prepare-only --build` 并在维护窗口重启；不改其他现有服务。

## 更新题库
备份 SQLite 与当前 storage/protected，先 dry-run/validate，再导入独立的新 question_id。导入失败不会覆盖已有题。更新真实题库请使用单独目录，保持 private；部署时只读取授权题库包，不能公开下载整个库。已有会话保留其题序；生产更新应在维护窗口备份并验证。

## 地图与合规
地图全站共享一个 MapLibre 实例，EOX Sentinel-2 Cloudless 2025 约10m真实卫星合成影像（非商业教育许可） + 单一行政边界叠加，网络不通时使用公开 NASA Blue Marble 低分辨率影像回退。限制源瓦片z14、地图zoom13。道路资产只为既有版本兼容而保留，前端本版不请求。只展示建筑群级纹理，不追求屋顶识别。默认加载 Natural Earth 公开领域 China POV 粗略国界、一级区划和国名（可在本地非商业游戏使用，无需服务密钥）；它并非中国政府官方审图数据，不能用作正式公开地图或导航。

详见 [图源调研](MAP_SOURCES.md)，包括北京和旧金山约10m实际瓦片及跨域技术核验、分辨率限制、费用、CORS、地图授权、国家与一级行政区及国名配置。通过授权后才可以配置 `frontend/.env.local`，更新后 `python start.py --build`；只允许公开限制域名的前端 token，严禁把密钥提交。未经审图的额外本机开发预览不得作为正式图层或公开发布。

## 资源策略
地图按需加载行政叠加，示例高程以二进制存放，不用 GPU 推理。单 Uvicorn worker，SQLite WAL/事务、请求频控，资源上限应在实际 2GB 服务端压测后调整；当前未部署到该服务器。
