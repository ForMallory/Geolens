#!/usr/bin/env python3
"""Offline operator tool: select Commons photos through public MediaWiki API,
download, normalize and inspect thumbnails before committing a curated manifest.
Does not automatically approve photos or upload to the game.
Run: python datasets/phase2_raw/collect_candidates.py --search
     python datasets/phase2_raw/collect_candidates.py --download --limit-per-category 100
Cache is deliberately not a deliverable. Read API and Commons site policy.
"""
from __future__ import annotations
import argparse, hashlib, html, io, json, math, re, time
import concurrent.futures as cf
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from PIL import Image, ImageOps, ImageDraw, ImageFont
import numpy as np

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'.cache'
UA='GeoLens educational offline dataset/2.0 (https://github.com/ForMallory/Geolens); Commons file attribution retained'
API='https://commons.wikimedia.org/w/api.php'
QUERIES={
'urban':{
 'Japan':['Kyoto street','Tokyo street','Osaka street','Nagasaki street'],
 'South_Korea':['Seoul street','Busan street'],
 'China':['Shanghai street','Chengdu street','Guangzhou street','Hong Kong street'],
 'Taiwan':['Taipei street'],
 'Vietnam':['Hanoi street','Hoi An street'],
 'Thailand':['Bangkok street','Chiang Mai street'],
 'Malaysia':['Penang street','Kuala Lumpur street'],
 'India':['Delhi street','Jaipur street'],
 'Indonesia':['Yogyakarta street','Jakarta street'],
 'Europe':['London street','Lisbon street','Paris street','Warsaw street','Tallinn street','Budapest street','Copenhagen street','Prague street','Stockholm street','Reykjavik street','Edinburgh street','Barcelona street'],
 'Africa':['Nairobi street','Cape Town street','Accra street','Dakar street','Marrakesh street','Tunis street','Antananarivo street'],
 'Middle_East':['Amman street','Muscat street','Istanbul street','Tbilisi street'],
 'North_America':['Montreal street','Boston street','New Orleans street','Vancouver street','Mexico City street'],
 'Latin_America':['Buenos Aires street','Santiago street','Valparaiso street','Cusco street','Bogota street','Quito street','Cartagena street'],
 'Oceania':['Wellington street','Melbourne street','Sydney street','Auckland street']},
'rural':{
 'Europe':['France village street','England village street','Scotland village road','Ireland village road','Germany village street','Austria village street','Romania village street','Slovenia village road','Poland village road','Italy village street','Spain village street','Norway village road','Iceland village road','Finland village road','Switzerland village road','Greece village street'],
 'Asia':['Japan rural road','Japan village street','Vietnam village road','Laos village street','Nepal village street','Bhutan village road','India village road','Sri Lanka village road','Indonesia village road','China village road'],
 'Africa':['Madagascar village road','Morocco village street','Kenya rural road','Tanzania village road','Ethiopia village road','South Africa rural road'],
 'Americas':['Peru village street','Mexico village street','Guatemala village street','Canada rural road','Chile village street','Costa Rica road'],
 'Oceania':['New Zealand rural road','Australia rural road']},
'architecture':{
 'Europe':['Amsterdam canal houses','Ghent buildings','Bruges houses','Venice buildings','Porto buildings','Lisbon buildings','Tallinn houses','Riga buildings','Bremen buildings','Strasbourg houses','York buildings','Copenhagen buildings','Helsinki buildings','Santorini houses','Tbilisi architecture','Valletta buildings'],
 'Asia':['Kyoto machiya','Kyoto traditional','Korean hanok village','Seoul hanok','Hanoi buildings','Hoi An buildings','George Town Penang shophouses','Jaipur buildings','Bhaktapur buildings','Kathmandu architecture','Singapore shophouse','China traditional buildings'],
 'Africa':['Marrakesh architecture','Tunis medina buildings','Zanzibar Stone Town architecture','Egypt architecture'],
 'Americas':['Quebec city buildings','New Orleans architecture','Oaxaca buildings','Mexico colonial architecture','Cusco architecture','Cartagena colonial buildings','Buenos Aires architecture','Valparaiso houses'],
 'Oceania':['Melbourne heritage buildings','Dunedin buildings']},
'mountain':{
 'Europe':['Switzerland mountain road','Swiss alpine pass','Furkapass','Grimselpass','Stelvio Pass','Grossglockner road','Austria mountain road','Norway mountain road','Trollstigen','Iceland mountain road','Pyrenees road','Romania Transfagarasan','Georgia mountain road'],
 'Asia':['Nepal mountain road','Himalaya road','Ladakh road','Bhutan mountain road','Japan mountain road','Taiwan mountain road','Yunnan road','Sichuan mountain road','Vietnam mountain road','Kyrgyzstan mountain road'],
 'Africa':['Morocco mountain road','Atlas mountains road','Lesotho mountain road','Ethiopia mountain road','South Africa mountain pass'],
 'Americas':['Rocky Mountains road','Colorado mountain pass','Canada mountain road','Peru mountain road','Andes road','Chile mountain road','Argentina mountain road'],
 'Oceania':['New Zealand mountain road','New Zealand mountain pass']},
'coastal':{
 'Europe':['Norway coastal road','Iceland coastal road','Portugal coastal road','Amalfi Coast road','Spain coastal road','Cornwall coastal road','Scotland coastal road','Greece harbour','Croatia harbor','Lisbon waterfront','Bergen harbour','Helsinki harbour','Copenhagen harbor','Dubrovnik harbour'],
 'Asia':['Japan coastal road','Japan fishing harbor','Vietnam harbor','Hong Kong harbor','Taiwan coastal road','Busan harbor','Malaysia waterfront','Sri Lanka coastal road','Thailand fishing village'],
 'Africa':['Cape Town coastal road','Morocco coastal road','Dakar coast','Zanzibar harbour','Tunisia harbor'],
 'Americas':['California coastal road','Pacific Coast Highway','Canada coastal road','Vancouver harbor','Nova Scotia harbour','Chile coast road','Valparaiso harbor','Peru coast road','Brazil coast road','Mexico coastal road'],
 'Oceania':['Great Ocean Road','New Zealand coastal road','Wellington waterfront','Auckland harbor','Sydney harbour']}}
ALLOWED={
 'CC0': 'https://creativecommons.org/publicdomain/zero/1.0/',
 'CC0 1.0': 'https://creativecommons.org/publicdomain/zero/1.0/',
 'Public domain': 'https://commons.wikimedia.org/wiki/Commons:Public_domain',
}
for version in ('1.0','2.0','2.5','3.0','4.0'):
 for typ in ('BY','BY-SA'):
  ALLOWED[f'CC {typ} {version}']=f'https://creativecommons.org/licenses/{typ.lower()}/{version}/'

def clean(v):
 s=html.unescape(str(v or ''))
 s=re.sub(r'<script[^>]*>.*?</script>','',s,flags=re.S|re.I)
 s=re.sub(r'<[^>]+>',' ',s)
 return ' '.join(html.unescape(s).split())

def fetch(url,data=None,timeout=30,attempts=2):
 for i in range(attempts):
  try:
   req=Request(url,headers={'User-Agent':UA,'Accept':'application/json' if 'w/api.php' in url else 'image/*,*/*;q=0.5'})
   with urlopen(req,data=data,timeout=timeout) as r:
    data=r.read(32*1024*1024)
    return data
  except HTTPError as e:
   if e.code in (429,500,502,503,504) and i<attempts-1:
    time.sleep(2+3*i); continue
   raise
  except (TimeoutError,URLError):
   if i<attempts-1: time.sleep(1); continue
   raise

def search_one(task):
 category,region,q=task
 # 30 or fewer each query; stop on rate-limit. GPS metadata must be
 # explicitly present, not inferred from article/filename.
 params={'action':'query','format':'json','prop':'imageinfo|coordinates|categories','iiprop':'url|extmetadata|size|sha1|mime','iiurlwidth':960,'cllimit':12}
 if q.startswith('geo:'):
  _,coord,label=q.split(':',2)
  params.update(generator='geosearch',ggscoord=coord,ggsradius=10000,ggsnamespace=6,ggslimit=35)
 else:
  params.update(generator='search',gsrsearch='filetype:bitmap '+q,gsrnamespace=6,gsrlimit=35)
 try:
  raw=json.loads(fetch(API+'?'+urlencode(params),timeout=25))
  out=[]
  for p in raw.get('query',{}).get('pages',{}).values():
   if not p.get('imageinfo'):continue
   i=p['imageinfo'][0]; e={k:v.get('value','') for k,v in i.get('extmetadata',{}).items()}
   license_=e.get('LicenseShortName','');lu=e.get('LicenseUrl','')
   if license_ not in ALLOWED:continue
   # Explicit single appropriate license and a credited author. Public
   # domain designation must still have provenance/author field.
   artist=clean(e.get('Artist',''))
   if not artist or len(artist)>240 or '…' in artist or '...' in artist:continue
   if license_ != 'Public domain' and lu:
    if 'creativecommons.org/' not in lu.lower():continue
    lu=lu.replace('http://creativecommons.org/','https://creativecommons.org/')
   else:lu=ALLOWED[license_]
   try:lat=float(e['GPSLatitude']);lon=float(e['GPSLongitude'])
   except (KeyError,ValueError,TypeError):continue
   if not(math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):continue
   if abs(lat)<.001 and abs(lon)<.001:continue
   # coordinates result may explicitly state source. Conservatively describe
   # camera/object designation as Commons photo page metadata, unverified.
   desc=clean(e.get('ImageDescription',''))[:1000]
   title=p['title'].removeprefix('File:')
   if i.get('mime','') not in ('image/jpeg','image/png','image/webp'):continue
   if not i.get('thumburl'):continue
   if i.get('width',0)<950 or i.get('height',0)<600 or i['width']/i['height']>2.6 or i['height']/i['width']>1.25:continue
   # Reject non-photos, obvious diagrams, indoor proofs, artwork, plate
   # collections; human visual screening still required.
   combined=(title+' '+desc).lower()
   if re.search(r'(?i)\b(map|diagram|logo|screenshot|sketch|illustration|painting|portrait|drawing|plan of|passport|indoor|interior of|panorama from map|selfie|number plate|license plate|poster|stamp|flag of|aerial photo|aerial view|satellite image|rendering|drawing|coin|inscription|sculpture)\b',title):continue
   # No old phase-1 photo title, or author may share a named project.
   if title in EXCLUDES:continue
   out.append(dict(page_id=p['pageid'],file_title=title,source_page=i['descriptionurl'],original_image_url=i['url'].split('?')[0],
      thumb_url=i['thumburl'].split('?')[0],original_sha1_base36=i.get('sha1',''),original_width=i['width'],original_height=i['height'],
      author=artist,license=license_,license_url=lu,attribution_required=license_ not in ('CC0','CC0 1.0','Public domain'),
      latitude=lat,longitude=lon,coordinate_source_type='Wikimedia Commons file-page GPSLatitude/GPSLongitude',
      coordinate_source_url=i['descriptionurl'],coordinate_reliability='Public file-page geotag; no field verification; may be camera or object location; location precision not guaranteed.',
      source_description=desc,discovery_category=category,discovery_region=region,query=q,source_date=clean(e.get('DateTimeOriginal',''))[:100],
      commons_associated_coordinates=p.get('coordinates',[])))
  return task,out,None
 except Exception as e:return task,[],f'{type(e).__name__}: {e}'

EXCLUDES=set()
def exclusions():
 demo=ROOT.parent/'demo'
 for p in demo.glob('question_*/sources.json'):
  d=json.loads(p.read_text())
  for s in [d.get('image',{}),*d.get('references',[])]:
   if s.get('title'):EXCLUDES.add(s['title'].removeprefix('File:'))
   if s.get('source_url'):
    # extmetadata title uses exact spaces; url may use escaped variants.
    from urllib.parse import unquote
    f=unquote(s['source_url'].split('File:')[-1]).replace('_',' ')
    EXCLUDES.add(f)
exclusions()

GEOTASKS=[
 ('mountain','Europe','geo:46.53|10.45:Stelvio Pass Italy'),('mountain','Europe','geo:62.46|7.66:Trollstigen Norway'),('mountain','Europe','geo:45.60|24.62:Transfagarasan Romania'),('mountain','Europe','geo:47.08|12.84:Grossglockner Austria'),('mountain','Europe','geo:45.42|7.03:Col de l Iseran France'),('mountain','Africa','geo:31.29|-7.38:Tizi n Tichka Morocco'),('mountain','Africa','geo:-29.58|29.29:Sani Pass Lesotho'),('mountain','Oceania','geo:-44.98|168.94:Crown Range New Zealand'),('mountain','Americas','geo:39.66|-105.88:Loveland Pass USA'),('mountain','Asia','geo:34.28|77.60:Khardung La India'),('mountain','Asia','geo:24.14|121.27:Hehuanshan'),('mountain','Asia','geo:36.12|137.56:Norikura Japan'),
 ('coastal','Europe','geo:68.14|13.63:Lofoten Norway'),('coastal','Europe','geo:63.42|-19.0:Vik Iceland'),('coastal','Europe','geo:40.63|14.60:Amalfi Italy'),('coastal','Europe','geo:42.65|18.10:Dubrovnik Croatia'),('coastal','Europe','geo:39.60|-9.07:Nazare Portugal'),('coastal','Europe','geo:53.27|-9.05:Galway Ireland'),('coastal','Americas','geo:36.27|-121.80:Big Sur USA'),('coastal','Americas','geo:-33.04|-71.62:Valparaiso Chile'),('coastal','Americas','geo:44.38|-64.31:Lunenburg Canada'),('coastal','Oceania','geo:-38.71|143.96:Great Ocean Road Australia'),('coastal','Oceania','geo:-41.29|174.78:Wellington New Zealand'),('coastal','Africa','geo:-34.05|18.35:Hout Bay South Africa'),('coastal','Asia','geo:35.30|139.49:Kamakura Japan'),('coastal','Asia','geo:24.04|121.64:Hualien Coast'),
 ('rural','Europe','geo:44.60|2.40:Conques France'),('rural','Europe','geo:51.88|-1.75:Bourton-on-Water England'),('rural','Europe','geo:60.86|7.11:Flam Norway'),('rural','Europe','geo:46.05|25.09:Viscri Romania'),('rural','Europe','geo:47.56|13.65:Hallstatt Austria'),('rural','Asia','geo:36.26|136.90:Shirakawa Japan'),('rural','Asia','geo:21.15|105.47:Duong Lam Vietnam'),('rural','Asia','geo:27.94|84.40:Bandipur Nepal'),('rural','Asia','geo:33.59|51.59:Abyaneh Iran'),('rural','Africa','geo:31.05|-7.13:Ait Ben Haddou Morocco'),('rural','Americas','geo:-22.91|-68.20:San Pedro de Atacama Chile'),('rural','Americas','geo:-13.26|-72.26:Ollantaytambo Peru'),('rural','Oceania','geo:-44.94|168.83:Arrowtown New Zealand'),
 ('architecture','Europe','geo:51.05|3.72:Ghent Belgium'),('architecture','Europe','geo:48.58|7.75:Strasbourg France'),('architecture','Europe','geo:59.44|24.74:Tallinn Estonia'),('architecture','Europe','geo:55.95|-3.19:Edinburgh Scotland'),('architecture','Asia','geo:37.58|126.98:Bukchon Seoul'),('architecture','Asia','geo:15.88|108.33:Hoi An Vietnam'),('architecture','Asia','geo:5.42|100.34:George Town Malaysia'),('architecture','Asia','geo:27.67|85.43:Bhaktapur Nepal'),('architecture','Africa','geo:-6.16|39.19:Stone Town Tanzania'),('architecture','Africa','geo:31.63|-7.99:Medina Marrakech Morocco'),('architecture','Americas','geo:46.81|-71.21:Quebec Canada'),('architecture','Americas','geo:17.06|-96.72:Oaxaca Mexico'),('architecture','Americas','geo:10.42|-75.55:Cartagena Colombia'),('architecture','Oceania','geo:-37.81|144.96:Melbourne Australia')]
def all_searches(maxqueries,geo=False):
 tasks=[(cat,region,q) for cat,regions in QUERIES.items() for region,qs in regions.items() for q in qs]
 # Round robin across categories and regions to yield early worldwide results.
 tasks.sort(key=lambda t:(len(QUERIES[t[0]][t[1]]), hashlib.sha256('|'.join(t).encode()).hexdigest()))
 if geo: tasks=GEOTASKS
 if maxqueries: tasks=tasks[:maxqueries]
 out={}
 logfile=CACHE/('geo_search_log.jsonl' if geo else 'search_log.jsonl')
 # cache previous metadata and allow resumed searches without repetition
 if logfile.exists():
  for line in logfile.read_text().splitlines():
   try:
    v=json.loads(line);out[tuple(v['task'])]=v
   except Exception:pass
 pending=[t for t in tasks if t not in out or out[t]['error']]
 with logfile.open('a',encoding='utf-8',buffering=1) as log:
  with cf.ThreadPoolExecutor(max_workers=4) as pool:
   futures={pool.submit(search_one,t):t for t in pending}
   for fut in cf.as_completed(futures):
    task,result,error=fut.result()
    v=dict(task=task,results=result,error=error)
    out[tuple(task)]=v;log.write(json.dumps(v,ensure_ascii=False)+'\n')
    print('|'.join(task),len(result),error or '',flush=True)
 allc={}
 for v in out.values():
  for r in v['results']:
   k=str(r['page_id'])
   if k not in allc:allc[k]=r
   else:
    if 'other_queries' not in allc[k]:allc[k]['other_queries']=[]
    allc[k]['other_queries'].append({'query':r['query'],'category':r['discovery_category'],'region':r['discovery_region']})
 (CACHE/('geo_candidates.json' if geo else 'candidates.json')).write_text(json.dumps(list(allc.values()),ensure_ascii=False,indent=2))
 print('Unique metadata candidates:',len(allc),flush=True)

def photo_hash(im):
 # dHash 64 bit + pHash 63-bit DCT, supports near duplicates resized or
 # compressed; not immune to alternate viewpoints/crops.
 g=np.asarray(im.convert('L').resize((9,8),Image.Resampling.LANCZOS),dtype=np.int16)
 dh=sum(int(v)<<i for i,v in enumerate((g[:,1:]>g[:,:-1]).flatten()))
 a=np.asarray(im.convert('L').resize((32,32),Image.Resampling.LANCZOS),dtype=np.float64)-128
 n=32;x=np.arange(n); mat=np.cos(np.pi*(2*x[None,:]+1)*x[:,None]/(2*n));mat[0]/=np.sqrt(2)
 d=mat@a@mat.T; f=d[:8,:8].ravel()[1:]
 ph=sum(int(v)<<i for i,v in enumerate(f>np.median(f)))
 return f'{dh:016x}',f'{ph:016x}'

def normalize(meta):
 key=str(meta['page_id']); out=CACHE/'photos'/f'{key}.webp'; out.parent.mkdir(exist_ok=True)
 info=CACHE/'photos'/f'{key}.json'
 if out.exists() and info.exists():return json.loads(info.read_text())
 try:
  # Download permitted derivative from Wikimedia Commons thumbnail service.
  # Query uses 960px standard thumb; if thumbnail fetch fails on an individual
  # image, optionally request original only for modest file sizes.
  raw=fetch(meta['thumb_url'],timeout=24)
  p=ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
  if p.width<850 or p.height<500:raise ValueError('thumbnail too small')
  p.thumbnail((1000,900),Image.Resampling.LANCZOS)
  im=Image.new('RGB',p.size);im.paste(p)
  # Keep useful text/edge detail; default 80. Complex photos may exceed target.
  im.save(out,'WEBP',quality=80,method=4,exact=True)
  data=out.read_bytes(); d,p=photo_hash(im)
  # Recompute hashes on shipped WebP, not original thumbnail, for verifier.
  with Image.open(out) as check:
   w,h=check.size;d,p=photo_hash(check)
   if check.getexif() or any(k.lower().startswith(('exif','xmp','iptc')) for k in check.info):raise ValueError('retained metadata')
  r={**meta,'width':w,'height':h,'size_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'blake2b_256':hashlib.blake2b(data,digest_size=32).hexdigest(),'dhash64':d,'phash63':p}
  info.write_text(json.dumps(r,ensure_ascii=False,indent=2))
  return r
 except Exception as e:
  return {'page_id':meta['page_id'],'error':f'{type(e).__name__}: {str(e)[:150]}'}
def downloads(limit,categories=None,workers=6):
 candidates={}
 for fn in ('search_log.jsonl','geo_search_log.jsonl'):
  p=CACHE/fn
  if p.exists():
   for line in p.read_text().splitlines():
    try:
     for v in json.loads(line)['results']:candidates.setdefault(v['page_id'],v)
    except Exception:pass
 candidates=list(candidates.values())
 # Interleave regions, then query, with deterministic shuffle. Limit each
 # discovery category to avoid thousands of downloaded files.
 pools={}
 for x in candidates:pools.setdefault(x['discovery_category'],{}).setdefault(x['discovery_region'],[]).append(x)
 selected=[]
 for category,regions in pools.items():
  if categories and category not in categories:continue
  for reg,items in regions.items():
   items.sort(key=lambda x:hashlib.sha256(str(x['page_id']).encode()).hexdigest())
  chosen=[]
  while len(chosen)<limit and any(regions.values()):
   for reg in sorted(regions,key=lambda k:len(regions[k]),reverse=True):
    if regions[reg] and len(chosen)<limit:chosen.append(regions[reg].pop())
  selected.extend(chosen)
 print('Download selected',len(selected),flush=True)
 with cf.ThreadPoolExecutor(max_workers=workers) as pool:
  futures={pool.submit(normalize,m):m for m in selected}
  done=0;ok=0
  for f in cf.as_completed(futures):
   r=f.result();done+=1
   if 'error' in r:print('FAILED',r['page_id'],r['error'],flush=True)
   else:ok+=1
   if done%25==0:print('Download progress',done,'/',len(selected),'ok',ok,flush=True)
 print('Done',done,'ok',ok,flush=True)

def sheets(batch=36):
 files=list((CACHE/'photos').glob('*.json'))
 rows=[]
 for p in files:
  x=json.loads(p.read_text())
  if (CACHE/'photos'/f"{x['page_id']}.webp").exists():rows.append(x)
 # deterministic grouping, preserve image review order.
 rows.sort(key=lambda r:(r['discovery_category'],r['discovery_region'],r['query'],r['page_id']))
 d=CACHE/'sheets';d.mkdir(exist_ok=True)
 idx=[]
 font=ImageFont.load_default(14)
 for i in range(0,len(rows),batch):
  group=rows[i:i+batch];cols=6;cellw=220;cellh=168
  sheet=Image.new('RGB',(cols*cellw,math.ceil(len(group)/cols)*cellh),'#10151c');draw=ImageDraw.Draw(sheet)
  for j,r in enumerate(group):
   im=Image.open(CACHE/'photos'/f"{r['page_id']}.webp").convert('RGB');im.thumbnail((210,135),Image.Resampling.LANCZOS)
   x=(j%cols)*cellw;y=(j//cols)*cellh
   sheet.paste(im,(x+(cellw-im.width)//2,y+18))
   draw.text((x+4,y+1),f"{i+j+1:03d} {r['discovery_category'][:4]} • {r['discovery_region'][:12]}",fill='white',font=font)
  path=d/f"sheet_{i//batch+1:02d}.jpg";sheet.save(path,quality=86)
  idx.extend({'screen_index':i+j+1,**r} for j,r in enumerate(group))
 (CACHE/'screen_index.json').write_text(json.dumps(idx,ensure_ascii=False,indent=2))
 print(len(rows),'photos',len(list(d.glob('sheet_*.jpg'))),'sheets')
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--search',action='store_true');p.add_argument('--geo',action='store_true');p.add_argument('--download',action='store_true');p.add_argument('--sheets',action='store_true');p.add_argument('--limit-per-category',type=int,default=100);p.add_argument('--categories',nargs='+');p.add_argument('--workers',type=int,default=6);p.add_argument('--max-queries',type=int)
 args=p.parse_args(); CACHE.mkdir(exist_ok=True)
 if args.search:all_searches(args.max_queries,args.geo)
 if args.download:downloads(args.limit_per_category,args.categories,args.workers)
 if args.sheets:sheets()
if __name__=='__main__':main()
