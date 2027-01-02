"""Build a topology-preserving cartographic global Köppen–Geiger GeoJSON.
Usage: /usr/bin/python3 scripts/build_climate_vector.py official.zip --mapshaper /path/to/mapshaper
Requires NumPy, GDAL Python bindings, and Mapshaper CLI. Dataset CC BY 4.0.
"""
import argparse, gzip, hashlib, json, re, subprocess, tempfile, zipfile
from pathlib import Path
import numpy as np
from osgeo import gdal, ogr, osr

ASSET = 'climate_kg_1991_2020_v2.geojson.gz'
SOURCE_FILE = '1991_2020/koppen_geiger_0p1.tif'
SOURCE_HASH = '7fc2f5a15d4f5fe0ce59c9a9b502aa09'
LABELS = [
'热带雨林气候','热带季风气候','热带草原气候',
'热沙漠气候','冷沙漠气候','热半干旱草原气候','冷半干旱草原气候',
'地中海气候（炎夏）','地中海气候（暖夏）','地中海气候（凉夏）',
'亚热带冬干气候（炎夏，常见季风型）','温带冬干气候（暖夏）','温带冬干气候（凉夏）',
'湿润亚热带气候（全年湿润、炎夏）','温带海洋性气候（暖夏）','亚极地海洋性气候（凉夏）',
'大陆性夏干气候（炎夏）','大陆性夏干气候（暖夏）','大陆性夏干气候（凉夏）','大陆性夏干气候（严寒冬季）',
'大陆性冬干气候（炎夏）','大陆性冬干气候（暖夏）','大陆性冬干气候（凉夏）','大陆性冬干气候（严寒冬季）',
'温带大陆性气候（全年湿润、炎夏）','温带大陆性气候（全年湿润、暖夏）','亚寒带气候（全年湿润、凉夏）','亚寒带气候（全年湿润、严寒冬季）',
'苔原气候','冰原气候']
GROUPS = {'A':'热带','B':'干旱带','C':'温带及亚热带','D':'大陆性及寒冷带','E':'极地'}

def build(archive, output, mapshaper, retain):
    assert hashlib.md5(archive.read_bytes()).hexdigest() == SOURCE_HASH, 'unexpected archive revision'
    with zipfile.ZipFile(archive) as z:
        tif=z.read(SOURCE_FILE)
        legend=z.read('legend.txt').decode('utf-8-sig')
    codes = {}
    classes = []
    for num,code,r,g,b in re.findall(r'^\s*(\d+):\s+(\S+)\s+.*?\[(\d+) (\d+) (\d+)\]', legend, re.M):
        num=int(num)
        codes[num]=code
        classes.append(dict(id=num,code=code,label=LABELS[num-1],color='#%02x%02x%02x'%(int(r),int(g),int(b)),group=code[0]))
    assert len(classes)==30
    gdal.UseExceptions()
    ogr.UseExceptions()
    gdal.FileFromMemBuffer('/vsimem/kg.tif',tif)
    src=gdal.Open('/vsimem/kg.tif');band=src.GetRasterBand(1)
    assert src.RasterXSize==3600 and src.RasterYSize==1800
    assert src.GetGeoTransform()==(-180.0,0.1,0.0,90.0,0.0,-0.1)
    assert src.GetSpatialRef().GetAuthorityCode(None)=='4326' and band.GetNoDataValue()==0
    original=band.ReadAsArray()
    assert set(np.unique(original))==set(range(31))
    with tempfile.TemporaryDirectory(prefix='kg-vector-') as tmp:
        tmp=Path(tmp)
        work=gdal.GetDriverByName('MEM').Create('',3600,1800,1,gdal.GDT_Byte)
        work.SetGeoTransform(src.GetGeoTransform());work.SetProjection(src.GetProjection())
        work.GetRasterBand(1).WriteArray((original>0).astype(np.uint8))
        # Four-neighbour raster polygonization preserves holes and class IDs.
        raw=tmp/'raw.geojson'
        ds=ogr.GetDriverByName('GeoJSON').CreateDataSource(str(raw))
        lyr=ds.CreateLayer('climate',src.GetSpatialRef(),ogr.wkbPolygon)
        lyr.CreateField(ogr.FieldDefn('id',ogr.OFTInteger))
        gdal.Polygonize(band,work.GetRasterBand(1),lyr,0,[],callback=None)
        n_original=lyr.GetFeatureCount()
        ds=None
        # Mapshaper builds shared arcs, repairs intersections, then simplifies
        # those arcs once for adjacent zones. Weighted Visvalingam retains
        # shape corners while suppressing short stair-steps; classes never
        # interpolated numerically. Keep-shapes retains small isolated regions.
        result=tmp/'simplified.geojson'
        mapshaper_version=subprocess.check_output([mapshaper,'-v'],text=True).strip()
        subprocess.run([mapshaper,str(raw),'-clean','gap-width=0m','-simplify',f'{retain}%','weighted','keep-shapes','min-vertices=5','-o',str(result),'format=geojson','precision=0.001'],check=True)
        data=json.loads(result.read_text())
        for f in data['features']:
            f['properties']={'code':codes[int(f['properties']['id'])]}
        counts={k:0 for k in codes.values()}
        for f in data['features']:counts[f['properties']['code']]+=1
        assert all(counts.values()), 'one or more classes missing'
        # Validate approximate agreement at original source pixel centers.
        clean=tmp/'checked.geojson'
        clean.write_text(json.dumps(data,separators=(',',':')))
        vec=ogr.Open(str(clean)); layer=vec.GetLayer()
        check=gdal.GetDriverByName('MEM').Create('',3600,1800,1,gdal.GDT_Byte)
        check.SetGeoTransform(src.GetGeoTransform());check.SetProjection(src.GetProjection())
        code_ids={v:k for k,v in codes.items()}
        # Use in-memory copy for integer rasterization field.
        mem=ogr.GetDriverByName('Memory').CreateDataSource('')
        audit=mem.CopyLayer(layer,'audit')
        audit.CreateField(ogr.FieldDefn('class_id',ogr.OFTInteger))
        invalid=0
        for f in audit:
            f.SetField('class_id',code_ids[f.GetField('code')]);audit.SetFeature(f)
            if not f.GetGeometryRef().IsValid():invalid+=1
        audit.ResetReading()
        gdal.RasterizeLayer(check,[1],audit,options=['ATTRIBUTE=class_id'])
        recovered=check.ReadAsArray()
        mask=original>0
        agreement=float(np.mean(recovered[mask]==original[mask]))
        assert invalid == 0 and agreement >= 0.95, 'geometry or categorical agreement check failed'
        perclass={codes[i]:float(np.mean(recovered[original==i]==i)) for i in codes}
        output.mkdir(parents=True,exist_ok=True)
        zipped=gzip.compress(clean.read_bytes(),compresslevel=9,mtime=0)
        (output/ASSET).write_bytes(zipped)
        metadata=dict(name='Beck et al. (2023), Köppen–Geiger 1991–2020 (V3 archive)',period='1991–2020',
          source_url='https://www.gloh2o.org/koppen/',dataset_doi='https://doi.org/10.6084/m9.figshare.21789074.v2',paper_doi='https://doi.org/10.1038/s41597-023-02549-6',
          license='CC BY 4.0',license_url='https://creativecommons.org/licenses/by/4.0/',
          archive_url='https://ndownloader.figshare.com/files/61012822',archive_md5=SOURCE_HASH,source_member=SOURCE_FILE,source_sha256=hashlib.sha256(tif).hexdigest(),
          original_resolution_degrees=0.1,asset=ASSET,sha256=hashlib.sha256(zipped).hexdigest(),
          feature_count=len(data['features']),classes=classes,groups=GROUPS,feature_counts=counts,
          processing=f'Authentic 30-category 0.1° raster, four-neighbour GDAL polygonization (no numeric interpolation), Mapshaper shared-arc weighted Visvalingam {retain}% retention with keep-shapes and at least five ring vertices; no gap filling. Cartographically generalized boundaries; not survey-grade. Original RGB palette and adapted Chinese names; not a one-to-one match for Chinese school climate typology.',
          mapshaper_version=mapshaper_version,
          validation={'source_polygon_count':n_original,'source_land_pixel_count':int(mask.sum()),'source_pixel_counts':{codes[i]:int((original==i).sum()) for i in codes},'invalid_geometry_count':invalid,'land_pixel_agreement':agreement,'perclass_pixel_agreement':perclass})
        (output/'climate_kg_1991_2020_v2.sources.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
        print(f'{len(zipped):,} bytes, classes {len(classes)}, polygons {len(data["features"])}, land pixel agreement {agreement:.4%}, invalid geometries {invalid}')
        print(perclass)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('--output',type=Path,default=Path('storage/maps'));p.add_argument('--mapshaper',default='mapshaper');p.add_argument('--retain',type=float,default=25)
    a=p.parse_args();build(a.archive,a.output,a.mapshaper,a.retain)
