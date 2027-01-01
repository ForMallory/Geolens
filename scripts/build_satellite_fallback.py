"""Build the small, offline NASA GIBS Blue Marble fallback from exact level-2 tiles.
This is historical, low-resolution MODIS imagery with shaded relief/bathymetry,
not an offline cache of a third-party commercial basemap. No game coordinate
data is used, and the server does not download imagery at startup.
NASA source and usage: docs/MAP_SOURCES.md.
"""
import concurrent.futures
import hashlib
import io
import json
import urllib.request
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief_Bathymetry/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg"
Z = 2
SIZE = 256

def fetch(coord):
    x, y = coord
    url = SOURCE.format(z=Z, x=x, y=y)
    with urllib.request.urlopen(url, timeout=30) as response:
        content = response.read()
        if response.status != 200 or not response.headers.get("Content-Type","").startswith("image/"):
            raise ValueError(f"Not an image: {url}")
    image = Image.open(io.BytesIO(content))
    image.load()
    if image.size != (SIZE, SIZE):
        raise ValueError(f"Unexpected tile dimensions: {url}")
    return x,y,image.convert("RGB"),{"url":url,"sha256":hashlib.sha256(content).hexdigest()}

def main():
    n=2**Z
    output=ROOT/"storage/maps"
    image=Image.new("RGB",(n*SIZE,n*SIZE))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        results=list(executor.map(fetch, [(x,y) for y in range(n) for x in range(n)]))
    for x,y,tile,_ in results:
        image.paste(tile,(x*SIZE,y*SIZE))
    path=output/"satellite_fallback.jpg"
    image.save(path,quality=92,optimize=True)
    metadata={"provider":"NASA Earthdata GIBS / MODIS / Earth Observatory",
              "imagery":"Blue Marble (August 2004, Shaded Relief and Bathymetry)",
              "tile_level":Z,"coordinate_reference_system":"EPSG:3857","width":image.width,"height":image.height,
              "sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
              "source_tiles":[result[3] for result in results]}
    (output/"satellite_fallback.sources.json").write_text(json.dumps(metadata,indent=2)+"\n",encoding="utf-8")
    print(path, metadata["width"], metadata["height"], metadata["sha256"])
if __name__=="__main__":main()
