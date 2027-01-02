"""Build a global Web Mercator categorical overview from the licensed KG GeoTIFF.

Run with the official Beck archive: python scripts/build_climate_map.py path/to/koppen_geiger_tif.zip
The app needs only the tiny derived PNG, not GDAL or the original archive.
"""
from pathlib import Path
import argparse, hashlib, io, json, re, zipfile
import numpy as np
from PIL import Image

FILE = '1991_2020/koppen_geiger_0p1.tif'
ARCHIVE_MD5 = '7fc2f5a15d4f5fe0ce59c9a9b502aa09'
SIZE = 2048
ASSET = 'climate_kg_1991_2020_v1.png'
BOUNDS = [[-180,85.05112878],[180,85.05112878],[180,-85.05112878],[-180,-85.05112878]]
CLASSES = [dict(code='A',label='热带',color='#299c77'),dict(code='B',label='干旱',color='#e1ad58'),dict(code='C',label='温带',color='#79c3da'),dict(code='D',label='寒冷 / 大陆性',color='#797bc7'),dict(code='E',label='极地',color='#e4e7ed')]

def build(archive: Path, out: Path):
    raw=archive.read_bytes()
    if hashlib.md5(raw).hexdigest()!=ARCHIVE_MD5: raise ValueError('unexpected official archive revision')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        tif=z.read(FILE);legend=z.read('legend.txt').decode('utf-8-sig')
    lut=np.zeros(256,dtype=np.uint8)
    for numeric,code in re.findall(r'^\s*(\d+):\s+([ABCDE])\w+',legend,re.M):lut[int(numeric)]=ord(code)-64
    if not np.all(lut[1:31]) or np.any(lut[31:]):raise ValueError('unexpected class legend')
    with Image.open(io.BytesIO(tif)) as im:
        if im.size!=(3600,1800) or im.tag_v2.get(33550)!=(0.1,0.1,0.0) or im.tag_v2.get(33922)!=(0.,0.,0.,-180.,90.,0.) or str(im.tag_v2.get(42113))!='0':raise ValueError('unexpected reference geotransform or nodata')
        if (2048,0,1,4326)!=tuple(im.tag_v2.get(34735)[12:16]):raise ValueError('unexpected CRS')
        source=np.asarray(im,dtype=np.uint8).copy()
    if int(source.max())>30:raise ValueError('unknown class')
    # Nearest category sampling: never average numeric class IDs. Pixel centers
    # are inverse-projected from EPSG:3857 into this regular EPSG:4326 grid.
    t=(np.arange(SIZE)+0.5)/SIZE
    latitude=np.degrees(np.arctan(np.sinh(np.pi*(1-2*t))))
    x=np.floor(t*3600).astype(int);y=np.clip(np.floor((90-latitude)/0.1).astype(int),0,1799)
    data=lut[source[np.ix_(y,x)]]
    if set(np.unique(data))!=set(range(6)):raise ValueError('missing class')
    out.mkdir(parents=True,exist_ok=True)
    png=Image.fromarray(data,mode='P');palette=[8,27,45]
    for c in CLASSES: palette.extend(bytes.fromhex(c['color'][1:]))
    png.putpalette(palette+[0]*(768-len(palette)));png.convert('RGB').save(out/ASSET,optimize=True)
    metadata={'name':'Beck et al. (2023), Köppen–Geiger 1991–2020 (V3 archive)','period':'1991–2020','source_url':'https://www.gloh2o.org/koppen/','dataset_doi':'https://doi.org/10.6084/m9.figshare.21789074.v2','paper_doi':'https://doi.org/10.1038/s41597-023-02549-6','license':'CC BY 4.0','license_url':'https://creativecommons.org/licenses/by/4.0/','archive_url':'https://ndownloader.figshare.com/files/61012822','archive_md5':ARCHIVE_MD5,'source_member':FILE,'source_sha256':hashlib.sha256(tif).hexdigest(),'original_resolution_degrees':0.1,'processing':'Mapped 30 source classes to A–E using bundled legend; nearest categorical pixel-center resampling in EPSG:3857; no-data 0 shown as dark ocean color (not a climate class); adapted display colors; no boundaries or hidden answer coordinates.','asset':ASSET,'width':SIZE,'height':SIZE,'bounds':BOUNDS,'classes':CLASSES,'pixel_counts':{str(i):int(n) for i,n in zip(*np.unique(data,return_counts=True))},'sha256':hashlib.sha256((out/ASSET).read_bytes()).hexdigest()}
    (out/'climate_kg_1991_2020.sources.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(metadata,ensure_ascii=False,indent=2))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('archive',type=Path);parser.add_argument('--output',type=Path,default=Path('storage/maps'));args=parser.parse_args();build(args.archive,args.output)
