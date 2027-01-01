"""Start the complete local-only website after installing requirements and Node.js.

First run validates/imports the bundled demo and builds the frontend. Subsequent
runs preserve the SQLite sessions and use the existing build unless --build.
"""
import argparse, os, shutil, sqlite3, subprocess, sys
from contextlib import closing
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def call(args,cwd=ROOT):
    subprocess.run([str(x) for x in args],cwd=cwd,check=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--build',action='store_true',help='rebuild frontend using npm ci')
    p.add_argument('--port',type=int,default=8000)
    args=p.parse_args()
    os.chdir(ROOT)
    storage=Path(os.environ.get('GEOLENS_STORAGE',str(ROOT/'storage'))).resolve()
    db=storage/'geolens.sqlite3'
    available=0
    if db.exists():
        with closing(sqlite3.connect(db)) as conn, conn:
            if conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='dataset_questions'").fetchone()[0]:
                available=conn.execute('SELECT count(*) FROM dataset_questions').fetchone()[0]
    if not available:
        call([sys.executable,'scripts/validate_dataset.py','--source','datasets/demo'])
        call([sys.executable,'scripts/import_dataset.py','--source','datasets/demo','--storage',storage])
    # A custom private storage location still requires public maps.
    if storage!=ROOT/'storage' and not (storage/'maps'/'config.json').is_file():
        dest=storage/'maps'
        dest.mkdir(parents=True,exist_ok=True)
        for source in (ROOT/'storage'/'maps').iterdir():
            if source.is_file() and not (dest/source.name).exists():
                shutil.copyfile(source,dest/source.name)
    if args.build or not (ROOT/'frontend/dist/index.html').is_file():
        npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
        if not npm: raise SystemExit('Node.js/npm not found. Install Node.js 22 LTS first.')
        call([npm,'ci'],ROOT/'frontend')
        call([npm,'run','build'],ROOT/'frontend')
    print(f'GeoLens: http://127.0.0.1:{args.port}/',flush=True)
    call([sys.executable,'-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port',str(args.port),'--workers','1','--limit-concurrency','30'])
if __name__=='__main__':main()
