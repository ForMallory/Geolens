# 部署与运行

本项目第一阶段离线读取模拟题库，没有 CUDA、PyTorch、大模型、在线推理、账户或充值服务。禁止将整个项目目录设为 Web 根目录。示例 Nginx/systemd 不会自动启动服务，也不会修改现有站点。地图为开发占位图层，未经中国主管部门审图；公开服务上线前必须补齐授权及适用审查，详细见下方。

## 本机开发（Windows PowerShell 或 Linux）
```text
git clone https://github.com/ForMallory/Geolens.git
cd Geolens
conda create -n geolens python=3.11 -y
conda activate geolens
conda install -n geolens -c conda-forge nodejs=22 -y
python -m pip install -r requirements.txt
python scripts/validate_dataset.py --source datasets/demo
python scripts/import_dataset.py --source datasets/demo --dry-run
python scripts/import_dataset.py --source datasets/demo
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
cd frontend
npm ci
npm run build
cd ..
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --limit-concurrency 30
```
访问 http://127.0.0.1:8000/，只挂载 frontend/dist，离线题库、真实答案、源代码不作为静态资源。

## Linux 2 核 2 GB 与已有站点共存
1. 建独立低权限账号/目录/Conda 环境，不动 base/其他环境。确认端口 8010、域名或子路径不冲突。
2. 在项目目录执行上面的导入与构建；把 .env.example 中需要的变量以环境变量设置；不要放密钥或实际题库到 public。
3. 将 deploy/geolens.service 按实际绝对路径、账号调整并审查。独立域名使用默认 root path；子路径要在 ExecStart 加 `--root-path /geolens`。Nginx 使用 deploy/geolens.nginx.conf 的对应配置，不开放 storage。
4. 管理员核验后再启用，示例命令 `sudo systemctl daemon-reload`、`sudo systemctl enable --now geolens`；`sudo nginx -t` 成功后方可 reload Nginx。
5. 检查 `systemctl status geolens`、`journalctl -u geolens -n 100 --no-pager` 和健康接口。更新代码后重新构建前端并在维护窗口重启；不改其他现有服务。

## 更新题库
备份 SQLite 与当前 storage/protected，先 dry-run/validate，再导入独立的新 question_id。导入失败不会覆盖已有题。更新真实题库请使用单独目录，保持 private；部署时只读取授权题库包，不能公开下载整个库。已有会话保留其题序；生产更新应在维护窗口备份并验证。

## 地图与合规
本版 Natural Earth 1:110m 边界与 1:10m 公共道路、NOAA ETOPO1 低采样高程是开发占位数据（无名称）；没有取得境内审图号，不宣称符合中国大陆法定地图边界。Natural Earth 默认视图可能与中国官方口径不同。本版保留替换接口 storage/maps/config.json 及地图 API；正式公开部署前，使用自然资源主管部门公布或依法授权、满足适用审图要求的图层，核验来源、用途、版权、展示/审图号等要求；不要自行重绘国际边界。中国标准地图服务： https://bzdt.ch.mnr.gov.cn/ 。开发地图生成脚本仅用于离线示例：`python scripts/build_demo_maps.py --download`，需网络；正常运行不下载外部图层。

## 资源策略
地图低精度，模式切换再加载；示例高程以二进制存放，不用 GPU 推理。单 Uvicorn worker，SQLite WAL/事务、请求频控，资源上限应在实际 2GB 服务端压测后调整；当前未部署到该服务器。
