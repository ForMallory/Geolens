# 官方地图接入与公开部署

## 当前状态

中国边界的旧 Natural Earth 教学数据已核查出岛屿与海域表达缺漏，不能作为官方国界。正式模式默认停用旧行政图层和环球寻踪国界判定。卫星、气候和照片推理游戏继续可用；这并不代表整个地图产品已经依法审图。

## 官方数据下载（无需 API Key）

- [国家基础地理信息中心全国 1:100 万公众版数据](https://www.webmap.cn/commres.do?method=result100W)：点击查询，注册登录，选择图幅并结算下载。目录实际列出 77 幅。需要境界与政区 BOUA、BOUL、BOUP 和地名注记，覆盖中国陆域及相关岛礁。
- [自然资源部标准地图服务系统](https://bzdt.ch.mnr.gov.cn/)：下载标准地图用于对照，不可把图片随意拉伸为互动国界。
- [公开地图内容表示规范](https://www.gov.cn/gongbao/content/2023/content_5752310.htm)。

**下载协议限制：** [国家基础地理信息资源目录服务系统下载协议](https://www.webmap.cn/public/html/downLoad/downLoadDeal.html) 第三条（2）至（5）限定会员数据使用权，未经主管机构许可不得转让、直接纳入对外分发的产品或服务，不得擅自向境外提供；成果公开前需按规定审查。请将原包保存在许可范围内，不要上传公共 GitHub、境外云服务或聊天附件，除非已取得适用许可。下载目录标示原始数据为 CGCS2000，不能仅修改 CRS 标签冒充 EPSG:4326；经授权后应检查坐标系统并做适当转换。

官方原始矢量不等于已审图的互联网地图；必须确认授权、坐标系、编制表达及审图要求。全国 77 幅只是中国数据，并不提供完整 195 国的判定几何。当前仓库没有已获授权的正式矢量文件或审图号，没有声称完成官方边界替换。

## 方案 A：天地图服务

[天地图开发者中心](https://cloudcenter.tianditu.gov.cn/center/development/myApp) 申请自有、域名受限的浏览器应用 Key。取得适用授权及实际审图号之后，在服务端运行环境（不是 GitHub）设置：

```bash
export GEOLENS_MAP_PROFILE=official
# GEOLENS_TIANDITU_BROWSER_KEY：自己的浏览器应用 Key
# GEOLENS_TIANDITU_REVIEW_NUMBER：所授权地图实际审图号
```

本应用直接在浏览器请求天地图 ibo_w 官方境界 WMTS 与 cia_w 影像地名注记 WMTS，不转发、修改或伪造地图瓦片。注记为官方完整地名，随缩放可出现城市等名称；与境界一起在行政图模式下加载。浏览器仅向跨域瓦片服务发送网站来源，以满足域名受限 Key 校验。请核对该服务的行政、海上、岛屿表示及与卫星底图组合的授权；实际瓦片服务需要有效 Key 才能验收。

为减少重复请求，行政模式首次启用才添加官方两个瓦片源；同一页面的地图实例跨游戏轮次复用。MapLibre 使用按屏幕大小限制的内存瓦片缓存（每源最多128张或256张，8或10个缩放层的动态上限），浏览器正常 HTTP 缓存仍遵从来源的 Cache-Control 和过期时间。不会批量预下载、持久强制缓存或跨用户代理转发天地图瓦片。

## 方案 B：无 Key，本地授权矢量

取得完整、允许使用且经过适用审核的地图数据后，转换为 EPSG:4326 并放在 `GEOLENS_OFFICIAL_OVERLAY_DIR`（默认 `storage/maps/official_overlay`）：

- boundary.geojson / admin1.geojson / maritime.geojson：非空 LineString 或 MultiLineString FeatureCollection；
- country_labels.geojson / island_labels.geojson：非空 Point FeatureCollection，地名属性按前端样式；
- manifest.json：source（真实官方 HTTPS 地址）、review_number（实际审图号）、authorization_reference（实际授权依据）、coordinate_system（EPSG:4326）、layers（以上五个不带扩展名的文件名到实际 SHA-256 的映射）。

环球寻踪还需独立的 `GEOLENS_OFFICIAL_PRACTICE_DIR`（默认 `storage/maps/official_practice`），包含 195 个国家 ISO2 命名的 GeoJSON 文件，每个为唯一 MultiPolygon FeatureCollection，properties.id 对应 ISO2；manifest.json 同样提供 source、review_number、authorization_reference、coordinate_system，并指定 geometry_scope=country_land、countries（全部 195 个 ID 到实际 SHA-256 的映射）。陆域命中不等同于海域权利认定。不应手绘、补点或缓冲扩大争议边界。

系统检查路径、图层类型、国家名单和文件哈希；来源授权和审图证明仍须由部署者提供，程序不替代法律审查。文件缺失或校验错误时拒绝启用。发布前应实际核对钓鱼岛、赤尾屿、藏南、阿克赛钦、南海岛礁和海上界线。

## 开发与部署区别

`python start.py` 默认仅在本机环回地址开放历史教学地图，用于本地验证；不得用本机预览模式对外发布。systemd 服务默认 official。正式模式没有有效配置时不提供历史行政边界 API，也不启用环球寻踪。公网站点必须按实际图源授权与公开地图规定另行审核。

### 可选：服务端共享 HTTP 缓存

只有在运营者已取得服务端 Key、确认服务授权允许此网站公开使用及共享缓存时，才设置服务端环境：

- `GEOLENS_TIANDITU_SERVER_KEY`：IP 白名单绑定的服务器端 Key，严禁提交仓库、返回给用户或写入访问日志。
- `GEOLENS_TIANDITU_SERVER_CACHE=1`：显式启用授权共享缓存。
- `GEOLENS_TIANDITU_REVIEW_NUMBER`：对应实际使用服务的审图号。

原始 ibo_w / cia_w PNG 瓦片通过固定同源 API 按需取得；重复请求复用磁盘上的新鲜响应，过期重新获取。缓存遵循上游 Cache-Control 和 Age，最长五天，不保存私有、不可缓存或错误响应，不做全量下载。缓存文件约 256 MiB 数据上限，按最近使用淘汰；上游新请求有并发、每分钟和北京时间每日合计 9,000 次保护阈值（独立于服务商额度）。缓存中的内容仍受原始服务许可约束。响应 X-GeoLens-Tile-Cache 显示 MISS 或 HIT；不包括服务端 Key。关闭开关即停用同源缓存 API。

为降低额度消耗，官方境界瓦片最高 Z5（地名注记 Z4，地图视角达到 zoom 5 后隐藏），服务端同步拒绝更高层级。行政图模式自动限制地图相机 zoom 4：如原视图更细则保持中心并缩小，退出行政图时恢复原本的最大缩放范围。卫星影像仍可按原上限 Z14 浏览。Z0–Z5 国界与 Z0–Z4 注记共1,706种可能瓦片（非实际下载数量，也不保证所有上游响应可缓存）。低缩放官方注记可能仍含其他地名，不过滤或改写原始瓦片。

即使部分注记请求因限流失败，已经成功加载的官方地名仍保留，页面显示不完整提示；只在用户主动切换图层后重试，不自动循环获取。服务端记录本地及上游限流类型（不记录 Key）。
