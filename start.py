"""Start the complete local-only website after installing requirements and Node.js.

First run validates/imports the bundled V3 data and builds the frontend. Subsequent
runs preserve the database and use the existing build unless --build.
"""
import argparse, json, os, shutil, sqlite3, subprocess, sys
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def call(args,cwd=ROOT):
    subprocess.run([str(x) for x in args],cwd=cwd,check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build',action='store_true',help='rebuild frontend using npm ci')
    p.add_argument('--prepare-only',action='store_true',help='validate/import data and build frontend without starting the server')
    p.add_argument('--port',type=int,default=8000)
    p.add_argument('--local-map-preview',action='store_true',help='optional unreviewed Natural Earth local test only; do not expose publicly')
    args=p.parse_args()
    os.chdir(ROOT)
    # The command binds localhost for personal test use. Public proxy hosts
    # still cannot retrieve local-only map sources.
    os.environ.setdefault("GEOLENS_MAP_PROFILE","local")
    storage=Path(os.environ.get('GEOLENS_STORAGE',str(ROOT/'storage'))).resolve()
    db=storage/'geolens.sqlite3'
    available=0
    if db.exists():
        with closing(sqlite3.connect(db)) as conn, conn:
            if conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='dataset_questions'").fetchone()[0]:
                available=conn.execute('SELECT count(*) FROM dataset_questions').fetchone()[0]
    if not available:
        print('[准备] 初始化基础题库',flush=True)
        call([sys.executable,'scripts/validate_dataset.py','--source','datasets/demo'])
        call([sys.executable,'scripts/import_dataset.py','--source','datasets/demo','--storage',storage])
    if (ROOT/"datasets/v3/bundle.json").is_file():
        print("[题库] 校验完整 V3 题包；首次导入需重建参考裁剪并写入数据库，请耐心等待。",flush=True)
        call([sys.executable,"scripts/install_v3.py","--source","datasets/v3","--storage",storage])
    elif (ROOT/"datasets/pilot").is_dir():
        call([sys.executable,"scripts/install_pilot.py","--source","datasets/pilot","--storage",storage])
    print("[题库] 导入 / 校验完成",flush=True)
    # A custom private storage location still requires public maps.
    if storage!=ROOT/'storage':
        dest=storage/'maps'
        dest.mkdir(parents=True,exist_ok=True)
        current=dest/'config.json'
        if current.is_file():
            try:
                old=json.loads(current.read_text(encoding='utf-8'))
                if old.get('status')=='development_placeholder' and old.get('layers',{}).get('boundary')=='/api/v1/maps/assets/world.geojson':
                    shutil.copyfile(current,dest/'config.pre_open_overlay.json')
                    shutil.copyfile(ROOT/'storage/maps/config.json',current)
            except (OSError,ValueError):
                pass # keep customized private config untouched
        for source in (ROOT/'storage'/'maps').iterdir():
            if source.is_file() and not source.name.startswith("dev_") and not (dest/source.name).exists():
                shutil.copyfile(source,dest/source.name)
    if args.local_map_preview:
        # No public mapping claim. Creates only ignored local development
        # resources, does not edit tracked config or reset the existing game.
        maps=storage/'maps'
        required=('dev_config.json','dev_world_borders.geojson.gz','dev_admin1.geojson.gz','dev_country_labels.geojson')
        if not all((maps/name).is_file() for name in required):
            call([sys.executable,'scripts/build_development_admin_overlay.py','--source',storage/'map-source',
                  '--output',maps,'--download','--local-only'])
        os.environ['GEOLENS_LOCAL_MAP_PREVIEW']='1'
        print('注意：仅本机、未审图的行政界线与国名交互预览，不得用于正式公开地图。',flush=True)
    if args.build or not (ROOT/'frontend/dist/index.html').is_file():
        npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
        if not npm: raise SystemExit('Node.js/npm not found. Install Node.js 22 LTS first.')
        print('[前端] npm ci 安装依赖（可能需要联网）',flush=True)
        call([npm,'ci'],ROOT/'frontend')
        print('[前端] 正在构建界面',flush=True)
        call([npm,'run','build'],ROOT/'frontend')
    else:
        print('[前端] 复用已构建界面',flush=True)
    if args.prepare_only:
        print('[准备] 题库、地图和前端准备完成；未启动 Web 服务。',flush=True)
        return
    print(f'GeoLens: http://127.0.0.1:{args.port}/',flush=True)
    call([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port',str(args.port),'--workers','1','--limit-concurrency','30'])
if __name__=='__main__':main()
