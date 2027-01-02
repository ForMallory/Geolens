"""Create the low-zoom globe texture from the final vector climate polygons.

Run after build_climate_vector.py:
  /usr/bin/python3 scripts/build_climate_overview.py
Requires GDAL Python bindings, NumPy, Pillow.
"""
import argparse, gzip, hashlib, json, tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from osgeo import gdal, ogr, osr

ASSET = 'climate_kg_1991_2020_v2_overview.png'
META = 'climate_kg_1991_2020_v2.sources.json'
SUPER_SAMPLE = 4096
SIZE = 2048
DEGREES = .025
OCEAN = '#081b2d'

def build(output):
    gdal.UseExceptions()
    ogr.UseExceptions()
    metadata = json.loads((output / META).read_text(encoding='utf-8'))
    vector = (output / metadata['asset']).read_bytes()
    assert hashlib.sha256(vector).hexdigest() == metadata['sha256']
    with tempfile.TemporaryDirectory(prefix='kg-overview-') as tmp:
        source = Path(tmp)/'vector.geojson'
        source.write_bytes(gzip.decompress(vector))
        vec = ogr.Open(str(source))
        memory = ogr.GetDriverByName('Memory').CreateDataSource('')
        layer = memory.CopyLayer(vec.GetLayer(), 'classified')
        layer.CreateField(ogr.FieldDefn('class_id', ogr.OFTInteger))
        classes = {entry['code']:entry['id'] for entry in metadata['classes']}
        for feature in layer:
            feature.SetField('class_id', classes[feature.GetField('code')])
            layer.SetFeature(feature)
        layer.ResetReading()
        ncols, nrows = round(360/DEGREES), round(180/DEGREES)
        grid = gdal.GetDriverByName('MEM').Create('', ncols, nrows, 1, gdal.GDT_Byte)
        grid.SetGeoTransform((-180, DEGREES, 0, 90, 0, -DEGREES))
        crs = osr.SpatialReference(); crs.ImportFromEPSG(4326)
        crs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        grid.SetProjection(crs.ExportToWkt())
        gdal.RasterizeLayer(grid, [1], layer, options=['ATTRIBUTE=class_id'])
        categories = grid.GetRasterBand(1).ReadAsArray()
    assert set(np.unique(categories)) == set(range(31))
    # Inverse EPSG:3857, nearest category per sampled center: labels are never
    # averaged. The final antialias averages only RGB display colors.
    t = (np.arange(SUPER_SAMPLE) + .5) / SUPER_SAMPLE
    latitude = np.degrees(np.arctan(np.sinh(np.pi*(1-2*t))))
    x = np.floor(t*ncols).astype(int)
    y = np.clip(np.floor((90-latitude)/DEGREES).astype(int), 0, nrows-1)
    sampled = categories[np.ix_(y,x)]
    palette=np.zeros((31,3),dtype=np.uint8)
    palette[0]=np.frombuffer(bytes.fromhex(OCEAN[1:]),dtype=np.uint8)
    for c in metadata['classes']:
        palette[c['id']]=np.frombuffer(bytes.fromhex(c['color'][1:]),dtype=np.uint8)
    rgb = Image.fromarray(palette[sampled], mode='RGB').resize((SIZE,SIZE), Image.Resampling.BOX)
    rgb.save(output/ASSET, optimize=True)
    pixel_counts = {c['code']:int(np.sum(sampled==c['id'])) for c in metadata['classes']}
    metadata.update(
        overview_asset=ASSET,
        overview_sha256=hashlib.sha256((output/ASSET).read_bytes()).hexdigest(),
        overview_width=SIZE,
        overview_height=SIZE,
        overview_bounds=[[-180,85.05112878],[180,85.05112878],[180,-85.05112878],[-180,-85.05112878]],
        overview_processing='Low-zoom globe display only, derived from the generalized 30-class v2 vector polygons, GDAL nearest cell-center categorical rasterization at 0.025° EPSG:4326 followed by inverse EPSG:3857 sampling at 4096×4096. Final 2048×2048 RGB visual antialias via 2×2 box filter only; numeric classes are never averaged. Dark navy marks no-data ocean.',
        overview_supersample_category_counts=pixel_counts,
    )
    (output/META).write_text(json.dumps(metadata,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"{ASSET}: {SIZE}×{SIZE}, {(output/ASSET).stat().st_size:,} bytes, {sum(v>0 for v in pixel_counts.values())} classes represented, SHA256 {metadata['overview_sha256']}")

if __name__ == '__main__':
    p=argparse.ArgumentParser(); p.add_argument('--output',type=Path,default=Path('storage/maps'))
    build(p.parse_args().output)
