# GeoLens 地图技术调研与接入边界（2027-01-01）

> **现行线上配置（2027-01-03）**：卫星 EOxCloudless 2025（NASA Blue Marble 离线回退）、cnmaps-data 1.1.2 社区矢量国家边界（部署者确认许可后启用）、Beck et al. Köppen–Geiger 1991–2020 气候图。首页底部列出三类来源；详细实际技术、图源链接与许可见 [README 数据来源与许可](../README.md#数据来源与许可)。社区图层并非天地图审图成果；此前 Natural Earth 与天地图相关说明为历史调研及可选配置，不代表现行线上图层。

> **第二次界面调整：** 用户确认仅作个人/非商业游戏用途，不要求官方行政数据。默认改用 Natural Earth 公开领域 1:10m China POV 源数据，经 0.04° 简化，含481国界线、9836一级区划线要素、200国名点，三个独立图层一键叠加，并附源档案及哈希（`storage/maps/open_admin_overlay.sources.json`）。这些是公开领域教学参考，不保证官方完全一致或全球完整；没有审图号，不作导航。EOX 10m及署名不变。以下前次调研的官方接入限制保留作为历史和正式公开发布参考。

**最新要求：建筑群可辨，不需单栋建筑屋顶细节。** 选用 EOX Sentinel-2 Cloudless 2025 约10m RGB合成图作为非商业教育版在线底图，离线使用 NASA 历史低分辨率影像。没有购买地图服务、申请密钥、部署公开网站，也没有提交商业地图瓦片或新的未经审图行政数据。现有六道题库的视觉分析仍明示为模拟。

## 建筑群级影像核验和最小授权方案

实际 HTTP 请求及解码目视验证：EOX 2025 Web Mercator 14级的北京普通城区及旧金山普通城区图像均可辨建筑群、街区及路网轮廓，不具有亚米级屋顶细节。两张均为真实原始256×256瓦片，HTTP 200，JPEG；北京16,834 bytes、旧金山22,287 bytes，实际跨域响应返回测试 Origin（http://127.0.0.1:8765 及 https://example.org）。没有人为提升分辨率，也不将重采样当成原生分辨率。

- EOX 官方 [WMTS capabilities](https://tiles.maps.eox.at/wmts/1.0.0/WMTSCapabilities.xml) 表明2025 RGB Web Mercator图源存在。测试模板：`https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2025_3857/default/GoogleMapsCompatible/{z}/{y}/{x}.jpg`，行y在列x之前。
- [产品参数](https://cloudless.eox.at/documentation/product-list)：Viewing Basic RGB 8bit、EPSG:3857、0–14级；Sentinel-2 可见光约10m原生像素，数据并非实时监控，部分海岛/无数据区及地区细节存在差异。图源 tileSize=256、maxzoom=14，MapLibre camera maxZoom=13（512px内部标尺），不请求更高分辨率或更高级别瓦片。
- [EOxCloudless 非商业许可与署名](https://cloudless.eox.at/license-non-commercial)：2018–2025 WM(T)S 为 CC BY-NC-SA 4.0；[定价页](https://cloudless.eox.at/pricing) 明示允许非商业应用直接使用公开接口。无需密钥、无承诺服务可用率或无限制额度，不批量下载/缓存瓦片。正式商业运营须另行获得许可。
- 署名在地图在线可见时持续显示完整文字和链接：EOxCloudless https://cloudless.eox.at by EOX IT Services GmbH (Contains modified Copernicus Sentinel data 2025)。不提交这些在线瓦片到仓库。验证截图如果需要转发，应符合该非商业共享与署名许可。

### 候选服务对比（2027-01-01 核验）

| 服务 | 覆盖/原生分辨率与级别 | 接入、费用和限制 |
|---|---|---|
| **[EOX Sentinel-2 Cloudless 2025](https://cloudless.eox.at/documentation/product-list)** | 全球陆地约10m，Web Mercator 0–14级，两处城区真实瓦片通过/CORS成功 | 非商业个人/教育可直接使用，不需付费/key；CC BY-NC-SA 4.0 和完整动态署名，地图审图仍需另外处理 |
| [NASA Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/) | 全球约500m，历史 MODIS 合成；GIBS公开服务 | 不需key、教育信息用途可使用。16张z2实际下载并拼接用于离线回退，单栋及建筑群细节有限；[NASA使用说明](https://www.nasa.gov/nasa-brand-center/images-and-media/) |
| [天地图](https://www.cgs.gov.cn/tzgg/tzgg/202504/t20250424_805126.html) | 官方全球影像、境界与行政区划API；10m级产品及全球一级区划具体字段未核实 | [开发指南](https://tianjin.tianditu.gov.cn/static/help/note.html)：注册实名认证、tk、域名白名单及配额，授权后核验CORS与可用图层；优先中国大陆正式合规接入 |
| [Esri](https://developers.arcgis.com/rest/basemap-styles/arcgis-imagery-standard-style-get/) / [Mapbox](https://docs.mapbox.com/data/tilesets/reference/mapbox-satellite/) / [MapTiler](https://docs.maptiler.com/schema-raster/satellite/) | 可提供更高精度影像，但超出用户本次用途，**不采用** | 均需自行授权/密钥，受署名、收费及缓存/再发布条款约束；收费额度见各官方定价（[Esri](https://developers.arcgis.com/pricing/)、[Mapbox](https://www.mapbox.com/pricing/)、[MapTiler](https://www.maptiler.com/cloud/pricing/)）。未接入、未保存或发布高分辨率影像。 |

自然资源部《公开地图内容表示规范》第二十二条对表现地为我国境内公开遥感影像规定地面分辨率不得优于0.5米，且不得标注涉密和敏感信息。依据：[自然资源部门官网全文](https://zrzyt.hunan.gov.cn/zrzyt/chglln/202302/t20230214_29246255.html)、[国务院公报](https://www.gov.cn/gongbao/content/2023/content_5752310.htm)。本次10m图源满足该**分辨率条件**，并不自动证明地图整体符合境内公开发布要求；不得声明“绝无涉密风险”或仅靠限制zoom替代依法审核。用户未要求部署生产，正式公开网站前应核实坐标系统、行政边界、图源和审图号、服务条款。

## 行政区划

- [自然资源部标准地图服务](https://bzdt.ch.mnr.gov.cn/) 是官方地图参考渠道；[天地图标准地图](https://beijing.tianditu.gov.cn/bzdt/) 的直接使用须保留审图号，编辑后公开使用前需依法审核。标准下载图片不是自动可切瓦片、可筛选或可再发布的全球矢量 GIS 数据。
- 自然资源部官方解读确认天地图影像、全球境界和行政区划 API。申请时应逐项确认全球国家、一级行政区完整覆盖、可分别筛选国名/线宽、Web Mercator 与 CGCS2000 等坐标转换、审图号保留、配额、在线游戏用途和编辑再发布授权。不同坐标系／偏移数据不可直接叠加。
- 当前默认关闭叠加；点击图层只改变行政线/名称的 layout visibility，不重建地图或更改中心、zoom、bearing、pin。原有 Natural Earth 国界开发占位仍在默认仓库；没有取得中国主管部门审图号，明确显示“一级区划、国家名待授权接入”。无道路请求、无其他底图模式入口。
- 本地测试另使用 Natural Earth 1:10m 真实公开领域原数据：[China POV countries](https://www.naturalearthdata.com/blog/admin-0-countries-point-of-views/)，[admin1 lines](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-1-states-provinces/)，[许可](https://www.naturalearthdata.com/about/terms-of-use/)。按原始 FCLASS_CN 选择国界和一级区划，不手工修改边界，国家标签只用源种类及名称字段，排除港澳台单独国家标签。源数据并非中国政府发布、完整性及官方合规未核实。为验证渲染机制生成的额外矢量数据仅留在隔离本地测试目录，**未提交到公开仓库**。
- 若确需私有本机测试（不是用于正式地图），最简命令为 `python start.py --local-map-preview`，需网络，生成未审图、忽略于Git的本地测试矢量和dev_config.json，保持原有会话与受版本管理的 config.json 不变。也可手动：`python scripts/build_development_admin_overlay.py --source storage/map-source --output /独立测试storage/maps --download --local-only`，该目录先复制原 `storage/maps/config.json` 和底图；运行时显式 `GEOLENS_LOCAL_MAP_PREVIEW=1` 加 `GEOLENS_STORAGE` 指向独立测试目录，且仅绑定127.0.0.1。默认不开启，即使存在 dev 文件，API 不会发送它们。不要把生成的行政数据、配置和未审图截图发布到公开网站；不能称作正式合规结果。

## 可配置部署（获得授权后）

在 `frontend/.env.local` 写入权利人批准的 HTTPS、XYZ Web Mercator URL 模板、真实可用图层最大 zoom 和必须保留的署名。仅使用公开受域名限制的前端 token，绝不写入 GitHub/私有密钥；商业条款可能还要求提供 provider logo、动态署名或官方 SDK，需接入时明确增加，未满足不得使用。MapLibre 读取：

```dotenv
VITE_SATELLITE_XYZ=https://approved-provider.example/{z}/{x}/{y}.jpg
VITE_SATELLITE_MAX_ZOOM=14
VITE_SATELLITE_NATIVE_RESOLUTION_METERS=10
VITE_SATELLITE_ATTRIBUTION=依法授权图源及完整署名
VITE_ADMIN_OVERLAY_XYZ=https://approved-provider.example/{z}/{x}/{y}.png
VITE_ADMIN_OVERLAY_MAX_ZOOM=14
VITE_ADMIN_OVERLAY_ATTRIBUTION=图源与审图号
```

上述为配置格式示例，非真实服务地址。自定义影像必须明确原生分辨率不优于10m、瓦片级不高于14，且有完整署名；更高分辨率或配置不完整时拒绝该源并使用EOX。如需正式中国大陆公开地图，仍必须完成相应合规确认。需要经审核的透明行政图层，已只包含国界、一级区划与国家名。只有能够依法提供三类独立授权矢量时，才可在私有 `storage/maps/config.json` 将 status 设为 `authorized`，声明 `attribution`、`layers.boundary`、`layers.admin1`、`layers.country_labels`，名称点属性 `level=country`, `code=ISO-style code`, `name`, `rank`（排名用于降低碰撞）；适用时提供授权 glyphs 地址。前端用国界粗线、一级线随 zoom 渐显、国名避碰；不使用其他地区名字，也不会把 HKG/MAC/TWN 当国家。该配置状态仅是管理员的显式授权声明，不是系统自动完成法律审查。授权文件可以从实际合法服务读取，或在私有 storage/maps 使用 world.geojson/admin1.geojson/country_labels.geojson。切换模式无需重新构建地图。更新前端配置后执行 `python start.py --build` 重建。

## 离线回退

仓库只新增 NASA GIBS Blue Marble 2004 年8月影像16张 z2 瓦片拼接的1024×1024 JPEG，原始瓦片 SHA-256 与出处列于 `storage/maps/satellite_fallback.sources.json`。可由 `python scripts/build_satellite_fallback.py` 重建。属真实历史影像，不是人工插值假装高清。网络失败时画面继续可旋转及定位，标示“离线低精度影像 / 10m网络图源未连接”；不切换到道路或其他地图菜单。旧版私有存储如果没有新资产则仅显示已标明的 NOAA 低精度地形占位。3D 题库证据保持独立局部 DEM，未改变。

## 游戏全球气候底图

独立的 Köppen–Geiger 1991–2020 历史气候地图来自 Beck et al. (2023)，CC BY 4.0，使用30种细分类、拓扑简化矢量边界与球形地图专用同源概览；详细数据来源、署名、派生方法、哈希见 [全球气候地图](CLIMATE_MAP.md)。与卫星、行政图层互斥切换，不改变相机或推理题库。气候图本身不包含行政边界，不能据此替代公示地图的独立合规要求。
