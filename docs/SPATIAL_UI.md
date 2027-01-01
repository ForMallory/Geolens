# GeoLens 空间界面

首页提供开始游戏与新手教程。拖动地球或滚轮缩放，进入游戏后点击照片上的图钉按钮收起照片。移动地图使目标对准图钉尖端，再确认定位。点击图钉恢复照片。点击照片选择目标，分析菜单提供点击推理、特征比较和立体地形。右键或点证据打开总览，Esc 关闭。正式游戏可在消耗确认框选择今后不再提示，浏览器本地保存偏好。

## 运行

在已安装 Node.js 22 和 Python 3.11 的 geolens 环境运行以下命令。已有依赖时可直接执行构建。

```powershell
conda activate geolens
python -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python start.py
```

访问 http://127.0.0.1:8000/ 。另一个终端可执行 npm.cmd --prefix frontend test 和 python -m pytest backend/tests scripts/tests。安装 Python Playwright 与 Chromium 后，用 python frontend/tests/browser_e2e.py http://127.0.0.1:8000 检查默认五题题库。

## 实现与数据限制

App.vue 持有一个 WorldMap 实例。投影在 zoom 2.35 至 4.2 之间插值，移动时用 unproject 计算画布中心坐标。红色图钉为独立屏幕按钮。提交后才绘制地理标记和连线。照片通过 v-show 保持缩放与平移，证据总览使用原生 dialog。工具仍调用原有会话接口，服务端负责幂等和扣费。

- 默认尝试 NASA GIBS Blue Marble 全球影像合成图，非实时街区级影像。请求失败时使用本地 NOAA ETOPO1 高程图。外部瓦片请求会向提供方发送浏览区域对应的瓦片索引。详见 https://nasa-gibs.github.io/gibs-api-docs/ 。
- 国界示例为 Natural Earth 低精度数据，不带国名属性，未经审图。示例道路和 1° 高程采样限制见 storage/maps/config.json。不可据此宣称符合公开地图发布要求。
- 可在 frontend/.env.local 配置 VITE_COUNTRY_XYZ（已获授权、仅含国家级名称与标准国界的完整栅格底图）和 VITE_SATELLITE_XYZ（授权卫星影像）。使用支持 CORS 的 Web Mercator XYZ 模板，包含 {z}/{x}/{y}，重新构建后生效。VITE 变量会公开到浏览器，不能放私密凭据。使用方需核实许可、标注与审图要求，费用依供应商而定。
- 题库只提供部分目标的模拟分析。未标注区域允许手动点选，缺资料时不发起扣费。尚未集成全图实例分割模型。
