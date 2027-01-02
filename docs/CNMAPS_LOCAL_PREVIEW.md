# 国家级地图候选：cnmaps 本地验证

这是科研社区维护的候选数据，不是自然资源主管部门审定的公开地图产品。
未经核实授权和所需审图，不应把生成的地图数据上传公开 GitHub、转发或公开部署。默认正式模式继续拒绝本机候选地图 API。另有部署者显式确认权利后才启用的独立社区地图模式（见下文）。

## 来源

- [cnmaps-data 1.1.2](https://pypi.org/project/cnmaps-data/1.1.2/)（实际下载 wheel 77,217,678 字节，SHA-256 `db9f0f6b80ea81819d1c65fbc038753845925a375fe9986dbe626236f7d0d273`）。
- [上游数据来源与已知边界差异](https://cnmaps.readthedocs.io/zh-cn/latest/content/data-sources.html)：中国以高德数据整理，外国以世界银行数据整理；部分邻界经派生处理，已知中塔未定国界存在空隙。
- 包本身标注 MIT，仍须核实底层来源的再分发权和最终地图审查。不得将项目所谓“官方数据包”等同政府审图。

## 本机准备

在独立 Python 环境（无需 GPU）运行：

```bash
python -m pip install cnmaps==2.1.0 cnmaps-data==1.1.2 pycountry
python scripts/prepare_cnmaps_preview.py
```

仅本机环回访问的 GeoLens 可以选用生成的国界数据。Windows PowerShell（在正常的 geolens 网站环境）：

```powershell
$env:GEOLENS_CNMAPS_PREVIEW_DIR = (Resolve-Path 'storage/maps/cnmaps_preview').Path
python start.py --build
```

Linux/macOS：

```bash
export GEOLENS_CNMAPS_PREVIEW_DIR="$PWD/storage/maps/cnmaps_preview"
python start.py --build
```

数据目录已加入 .gitignore；准备脚本不下载或上传文件（依赖安装来自 PyPI）。仅输出国家界线、195 个题目对应多边形、国家名称和源数据提供的海上界线；不再要求省级界线。显示路径为低层级概览，经过简化以降低浏览器负担（不宣称与 10m 卫星影像精确配准）；判定使用完整的源多边形（仅修复无效拓扑），不自行填补争议地带。默认正式模式不会读取这个目录。

## 已验证与仍需核查

实际读取上游数据中共 257 条国家/地区及海上界线记录，195 个题目国家均有对应几何；上游文档的 WGS84 接口可输出坐标。195 国中有 20 个原始多边形拓扑无效，需要明确区分修复和真实地图正确性。7 个首都参考点未命中对应陆域（微型岛屿/国家或其边缘），不能将这些坐标作为确认国家边界的权威依据。钓鱼岛、藏南、阿克赛钦等代表点可命中中国几何，但最初粗略抽测的赤尾屿、黄岩岛代表点没有命中。进一步核对见下节；这不表明其主权归属，也不能证明数据已完整表达中国版图。地图显示海域线与陆域判定分离，不擅自新增、缓冲或扩展边界。

### 中国岛礁进一步核查（2027-01-02）

- [外交部赤尾屿资料](https://www.mfa.gov.cn/diaoyudao/chn/dydjj/201509/t20150910_8520974.htm)给出的正式代表点为北纬 25°55.3′、东经 124°33.5′。按上游 WGS84 输出实测，该点命中中国源陆域多边形。此前粗略样点位于源面外约 158.4 m，是取样问题，不能判作岛屿遗漏。
- [自然资源部等部门的黄岩岛保护区办法](https://www.forestry.gov.cn/c/www/gsgg/682994.jhtml)所描述的范围内，源多边形与其外接经纬范围有交集；其中包含环礁相关几何。环礁、潟湖、海域不等同于陆地，不能依据一个环礁内部点的多边形测试否定岛礁的表达或主权，也不能把领海基线圈内全部解释为陆域。
- 中国境界的本地显示直接保留上游 WGS84 原始边界，不再采用其他国家的概览线简化；中国判定面保持原样，不凭空补几何。
- 根据[中国政府 2024 年 11 月 10 日公布的黄岩岛领海基线声明](https://www.fmprc.gov.cn/zyxw/202411/t20241110_11524120.shtml)，独立绘制公布坐标间的基线参考折线。图例明确其为中国政府公布的海上参考，不加入国界陆域面、不改变国家题库，也不代表完整组合地图已经审图。

已生成旧版候选数据的用户只需从项目根路径执行：

```powershell
python scripts/prepare_cnmaps_preview.py --refresh-china
python start.py --build
```

如尚未生成候选数据，则执行原本的完整准备命令即可。旧数据文件及校验清单需与当前目录对应。默认正式模式仍不会加载任何未审图本机候选地图。

## 经部署者确认使用许可后的独立矢量模式

部署者确认有本网站公开使用、再分发及适用地图审核所需权利后，可在自己的服务器独立准备数据。不要提交生成的地图文件到 GeoLens 公共仓库；数据按其原始许可及来源使用。

```bash
python -m pip install cnmaps==2.1.0 cnmaps-data==1.1.2 pycountry
python scripts/prepare_cnmaps_preview.py --out /opt/geolens/storage/maps/cnmaps_preview
```

在 GeoLens 服务端环境显式设置 `GEOLENS_CNMAPS_PREVIEW_DIR=/opt/geolens/storage/maps/cnmaps_preview` 和 `GEOLENS_CNMAPS_PUBLIC_AUTHORIZED=1`。该模式优先于天地图，不请求天地图瓦片；可随时去掉开关恢复默认官方图层。运营者授权声明不等同政府审图认证。页面标注实际 cnmaps-data / 高德 / 世界银行来源，不引用天地图审图号。环球寻踪依据195国陆域候选几何计算误差，结果仅作游戏参考，不作为法定疆界判断。既有本机候选接口仍不开放给公网。
