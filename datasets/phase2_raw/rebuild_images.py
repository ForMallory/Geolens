#!/usr/bin/env python3
"""Re-download source thumbnails into a separate folder and verify released SHA256.

Does not change the released dataset. Matching bytes require the original
source thumbnail and compatible Pillow/libwebp; a mismatch is reported, never
silently accepted. Use --limit to test a sample; network access is required.
"""
from pathlib import Path
import argparse, hashlib, json, io
from PIL import Image, ImageOps
from collect_candidates import ROOT, fetch
from urllib.parse import urlsplit

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--limit',type=int,default=5,help='number of rows to rebuild (0 = all)')
    p.add_argument('--output',type=Path,default=ROOT/'.cache'/'rebuild')
    p.add_argument('--start',type=int,default=1)
    args=p.parse_args()
    if args.limit<0 or args.start<1: p.error('invalid range')
    output=args.output.resolve()
    if output==ROOT.resolve() or output==ROOT.joinpath('images').resolve() or ROOT.joinpath('images').resolve() in output.parents:
        p.error('output must not overwrite the distributed images')
    output.mkdir(parents=True,exist_ok=True)
    rows=[json.loads(line) for line in (ROOT/'manifest.jsonl').read_text().splitlines()]
    rows=rows[args.start-1:]
    if args.limit: rows=rows[:args.limit]
    if not rows: p.error('empty selection')
    failures=0
    for row in rows:
        name=row['group_id']+'.webp'
        try:
            if urlsplit(row['thumb_url']).hostname not in ('thumb.wikimedia.org','upload.wikimedia.org'):
                raise ValueError('unexpected source host')
            source=fetch(row['thumb_url'],timeout=30)
            im=ImageOps.exif_transpose(Image.open(io.BytesIO(source))).convert('RGB')
            im.thumbnail((1000,900),Image.Resampling.LANCZOS)
            clean=Image.new('RGB',im.size);clean.paste(im)
            target=output/name
            # Save atomically and only into the separate output directory.
            buf=io.BytesIO()
            clean.save(buf,'WEBP',quality=80,method=4,exact=True)
            data=buf.getvalue()
            if target.exists():
                raise FileExistsError(f'{target} already exists; choose a fresh output')
            target.write_bytes(data)
            actual=hashlib.sha256(data).hexdigest()
            if actual!=row['sha256']:
                raise ValueError('hash differs; source or codec version may have changed')
            print('[PASS]',name,actual)
        except Exception as e:
            failures+=1;print('[FAIL]',name,type(e).__name__,str(e))
    print(f'{len(rows)-failures}/{len(rows)} match released SHA256')
    raise SystemExit(bool(failures))
if __name__=='__main__':main()
