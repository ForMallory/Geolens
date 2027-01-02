# 国家级地图候选：cnmaps 本地验证

这是科研社区维护的候选数据，不是自然资源主管部门审定的公开地图产品。
未经核实授权和所需审图，不应把生成的地图数据上传公开 GitHub、转发或公开部署。正式模式继续拒绝本机候选地图 API。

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

数据目录已加入 .gitignore；准备脚本不下载或上传文件（依赖安装来自 PyPI）。仅输出国家界线、195 个题目对应多边形、国家名称和源数据提供的海上界线；不再要求省级界线。显示路径为低层级概览，经过简化以降低浏览器负担（不宣称与 10m 卫星影像精确配准）；判定使用完整的源多边形（仅修复无效拓扑），不自行填补争议地带。正式模式不会读取这个目录。

## 已验证与仍需核查

实际读取上游数据中共 257 条国家/地区及海上界线记录，195 个题目国家均有对应几何；上游文档的 WGS84 接口可输出坐标。195 国中有 20 个原始多边形拓扑无效，需要明确区分修复和真实地图正确性。7 个首都参考点未命中对应陆域（微型岛屿/国家或其边缘），不能将这些坐标作为确认国家边界的权威依据。钓鱼岛、藏南、阿克赛钦等代表点可命中中国几何，但赤尾屿、黄岩岛代表点没有命中；这不表明其主权归属，也不能证明数据已完整表达中国版图。地图显示海域线与陆域判定分离，不擅自新增、缓冲或扩展边界。
