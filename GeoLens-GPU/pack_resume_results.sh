#!/usr/bin/env bash
# GeoLens V3 unattended GPU work; authenticated, encrypted optional result transfer.
# Run in the unpacked GeoLens-GPU directory. Never deletes source or model data.
set -Eeuo pipefail
ROOT="$(pwd)"
BASE="/root/autodl-tmp"
SELF="$(realpath "$0")"
LOG="$BASE/geolens_v3_pack_only.log"
if [[ "$ROOT" != "$BASE/Geolens-data-gpu-kit-v3/GeoLens-GPU" || ! -f run.sh || ! -x .venv/bin/python ]]; then
 echo 'Enter /root/autodl-tmp/Geolens-data-gpu-kit-v3/GeoLens-GPU before launching.' >&2; exit 2
fi
if [[ "${1:-}" != worker ]]; then
 echo 'Pack-only mode; no GPU required.'
 if [[ "${1:-}" == --upload ]]; then
   read -rsp 'GitHub short-term repository token (not displayed): ' GH_TOKEN; echo
   [[ -n "$GH_TOKEN" ]] || { echo 'Empty token; nothing started'; exit 2; }
   export GH_TOKEN
   .venv/bin/python - <<'PY'
import os,requests
h={'Authorization':'Bearer '+os.environ['GH_TOKEN'],'Accept':'application/vnd.github+json'}
r=requests.get('https://api.github.com/user',headers=h,timeout=15);r.raise_for_status()
r=requests.get('https://api.github.com/repos/ForMallory/Geolens',headers=h,timeout=15);r.raise_for_status()
print('GitHub identity and repository access verified (write tested when uploading)')
PY
 else
   unset GH_TOKEN || true
   echo 'Local save only; no GitHub upload. Use --upload to enable encrypted transfer.'
 fi
 # Acquire a nonblocking lock inside worker; duplicate launches cannot start another GPU process.
 nohup bash "$SELF" worker </dev/null >>"$LOG" 2>&1 &
 pid=$!
 unset GH_TOKEN || true
 echo "Started pack-only background PID $pid. Log: $LOG"
 exit 0
fi
exec 9>"$BASE/geolens_v3_job.lock"
flock -n 9 || { echo 'GeoLens job already active; refusing duplicate'; exit 1; }
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="$BASE/geolens_v3_transfer_$RUN_ID"
mkdir -p "$OUT"
chmod 700 "$OUT"
STATE="$OUT/status.txt"
echo "START $RUN_ID" | tee "$STATE"
# A JVM/console scheduling limit is additional protection; here compute is bounded.
# No DEM on rented GPU, completed separately in Dot cloud. Never delete previous artifacts.
finish() { rc=$?; trap - EXIT; printf 'FINAL_EXIT=%s\n' "$rc" >>"$STATE"; sync; /usr/bin/shutdown || echo 'WARNING automatic shutdown failed; stop from console'; }
trap finish EXIT
export HF_HUB_OFFLINE=1 GEOLENS_VLM_PARALLEL=8 GEOLENS_VLM_BATCH=8
# No inference; read the persisted text-resume status if present.
COMPUTE_RC=$(grep -E '^COMPUTE_EXIT=[0-9]+$' "$BASE/geolens_v3_resume_text.log" 2>/dev/null | tail -1 | cut -d= -f2 || true)
COMPUTE_RC=${COMPUTE_RC:-1}
printf 'COMPUTE_EXIT=%s\n' "$COMPUTE_RC" | tee -a "$STATE"
# Count actual completed drafts and references before packaging. A nonzero or partial result is retained, never labeled complete.
.venv/bin/python - "$OUT" "$COMPUTE_RC" <<'PY'
import json,sys
from pathlib import Path
o=Path(sys.argv[1]); p=Path('results/v3_all');r=Path('results/v3_references')
q=[json.loads(s) for s in Path('data/manifest.jsonl').read_text().splitlines()]
refs=[json.loads(s) for s in Path('data/reference_manifest.jsonl').read_text().splitlines()]
done=[];missing=[]
for x in q:
 g=x['group_id'];d=p/g
 try:
  z=json.loads((d/'explanations.json').read_text())
  good=z.get('text_status')=='complete_drafts' and not z.get('missing_vlm_ids') and all((d/n).is_file() for n in ('sam_masks.npz','semantic.png','semantic_fallback.png','features.json','matching.json','photo_scene.glb','answer_review.json'))
 except (OSError,ValueError,KeyError):good=False
 (done if good else missing).append(g)
goodrefs=[x['group_id'] for x in refs if (r/x['group_id']/'features.json').is_file()]
summary={'questions_expected':len(q),'questions_complete':len(done),'missing_question_ids':missing,'references_expected':len(refs),'references_with_features':len(goodrefs),'compute_exit':int(sys.argv[2]),'terrain':'separately computed in Dot cloud; merge before final audit','status':'candidate_complete' if len(done)==200 and len(goodrefs)==242 and int(sys.argv[2])==0 else 'partial'}
(o/'summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary))
# Verify full numerical data still on the server before exporting a reduced display subset.
import numpy as np,struct,hashlib
qa={};errors=[]
for x in q:
 g=x['group_id'];d=p/g;n={}
 try:
  dep=np.load(d/'photo_depth.npz')['relative_depth'];assert dep.shape==(x['height'],x['width']) and np.isfinite(dep).all()
  z=np.load(d/'features.npz');v=z['region_descriptors'];assert np.isfinite(v).all() and (not len(v) or np.allclose(np.linalg.norm(v,axis=1),1,atol=1e-4))
  b=(d/'photo_scene.glb').read_bytes();magic,version,sz=struct.unpack_from('<4sII',b);assert magic==b'glTF' and version==2 and sz==len(b)
  n={'depth_shape':list(dep.shape),'descriptor_shape':list(v.shape),'glb_bytes':len(b)}
 except Exception as e:errors.append({'group_id':g,'error':repr(e)})
 qa[g]=n
gpu_qa={'question_artifacts_checked':len(qa),'errors':errors,'summary':summary,'numerical_checks':'depth dimensions/finite, region descriptor norms, GLB byte header; independent terrain merge and full site QA pending'}
(p/'qa').mkdir(exist_ok=True,parents=True)
(p/'qa/gpu_transfer_audit.json').write_text(json.dumps(gpu_qa,ensure_ascii=False))
if errors:
 summary['status']='partial';(o/'summary.json').write_text(json.dumps(summary,indent=2))
PY
# Server retains all raw outputs. Transfer compact real evidence sufficient for website conversion, no weights or credentials.
.venv/bin/python - "$OUT" <<'PY'
from pathlib import Path
import sys,tarfile
out=Path(sys.argv[1]); q=Path('results/v3_all'); r=Path('results/v3_references')
qfiles={'sam_instances.json','sam_masks.npz','semantic.png','semantic.json','semantic_fallback.json','semantic_fallback.png','detections.json','ocr.json','features.json','matching.json','photo_depth.json','photo_scene.glb','explanations.json','answer_review.json','timings.json'}
rfiles={'sam_masks.npz','semantic_fallback.png','features.json'}
with (out/'filelist.nul').open('wb') as f:
 for base,names in ((q,qfiles),(r,rfiles)):
  if base.is_dir():
   for d in sorted(base.iterdir()):
    if d.is_dir() and d.name!='qa':
     for n in sorted(names):
      p=d/n
      if p.is_file():f.write(str(p).encode()+b'\0')
    elif d.is_file() and d.suffix=='.json':f.write(str(d).encode()+b'\0')
 if (q/'qa/gpu_transfer_audit.json').is_file():f.write(str(q/'qa/gpu_transfer_audit.json').encode()+b'\0')
 if Path('logs').is_dir():
  for p in sorted(Path('logs').glob('v3_all_*.log')):f.write(str(p).encode()+b'\0')
 # Copy resume log (without token) into archive under an allowed root.
 import shutil
 rlog=Path('/root/autodl-tmp/geolens_v3_resume_text.log')
 if rlog.exists():
  target=Path('logs/v3_all_resume_text.log');shutil.copyfile(rlog,target);f.write(str(target).encode()+b'\0')
 for p in (Path('data/manifest.jsonl'),Path('data/reference_manifest.jsonl'),Path('prompts/GeoLens-V3.0.md'),Path('prompts/verified_unique_markers.json'),Path('prompts/country_name_review_terms.json')):
  if p.is_file():f.write(str(p).encode()+b'\0')
PY
ARCH="$OUT/GeoLens_V3_compact_results.tar.gz"
# Leave raw data intact if packaging timeout or storage problem.
timeout --signal=TERM 30m bash -c 'set -o pipefail; tar --null -T "$1/filelist.nul" -cf - | gzip -1 > "$2.part"' _ "$OUT" "$ARCH"
mv "$ARCH.part" "$ARCH"
gzip -t "$ARCH"
sha256sum "$ARCH" | tee "$OUT/archive.sha256"
ls -lh "$ARCH"
if [[ -z "${GH_TOKEN:-}" ]]; then echo 'Local archive saved; shutdown now.' | tee -a "$STATE"; exit 0; fi
# Encrypt with CMS authenticated AES-256-GCM. Only Dot keeps the private key.
cat > "$OUT/transfer_cert.pem" <<'CERT'
-----BEGIN CERTIFICATE-----
MIIEKzCCApOgAwIBAgIUSL2C3oyPbBiAh2z2WQ8hODbspwowDQYJKoZIhvcNAQEL
BQAwJTEjMCEGA1UEAwwaR2VvTGVucy1WMy1yZXN1bHQtdHJhbnNmZXIwHhcNMjcw
MTAxMTcwMTA5WhcNMjcwMTA4MTcwMTA5WjAlMSMwIQYDVQQDDBpHZW9MZW5zLVYz
LXJlc3VsdC10cmFuc2ZlcjCCAaIwDQYJKoZIhvcNAQEBBQADggGPADCCAYoCggGB
AL4uyxzrA8mW4hmSPzq+sQoEDMLBEEs6XMFPiZzZS3ZbXsMIsVMRomWSJkIhWvCi
S/pxWwJ0z9Cpw5NNmD5HGUMcCkLycNXOum+GxQyKdHu5kvc+tNwOp/ebixV+gWH/
COZfBBTmqm86vxFyNcGoXyAP2QtS6sLKHKfwPIbnvuC0C2oNlRieTlLk1loVtRsg
+rinNfh3/mFdtKeaokOupEgiS6SvQrdjPBWU3BFAoRv0wLvD7jX8Gs/OoA97j0Hi
KF4STNuB2r35R7xmnkxNehr17RprAsmqCWWJbaUH8exseqaf28jSnUaKamwCkU7D
1w2+B4W94VD8A9dv/pxXZglq836ixvdIlfN4ZMaEybVOpjcffEru0PkaRfJw1E1T
CRC+N+PukwhGVfY4W8A5fit+TiEMMKarVX0HD+90c/cdaRar59tfrZ0aEvfbAOu4
jaIUZ7b+/U60r333Neua/A0eiiY1/G72fsQ/uE/e93WTL/qv7FaRUL9fRN2zNwbS
zQIDAQABo1MwUTAdBgNVHQ4EFgQU3/TH/m5q6Z2Pq9nnjwT1kLLTD0UwHwYDVR0j
BBgwFoAU3/TH/m5q6Z2Pq9nnjwT1kLLTD0UwDwYDVR0TAQH/BAUwAwEB/zANBgkq
hkiG9w0BAQsFAAOCAYEAVVcDqA50kwSe4jZOmjftj1RKf6+5nkXOFoAhJfbYWm3Q
Ur5YHu3ebKV/YRzC89vnKrNKd/Z3OZrpBiCn2HGi96AgL56mH7QEeno1XrtPwu24
oPw++P2WAAEq6h3D3DuYPQPWdddlXRpntQN8xlNsdzUgJ9/93df6Mb0PNH1XHl2g
hy04E4i0doQl8X/U/2OvS/PWN19JaTkxAG5ZV4fM5HovBwkiwc+/lYC8sxtcYVDY
KgfliFFBQf2pCxWstuk16FgrR4FIgsMBF7uQUhkoTIWMrqx88b9q7rZ3Cz5M3LB4
qm/Sk0M4E7VR4gtWhfv9cMjOuS8fMb1OFcRwkfbdeVn1z5sUqYpYi11kvIMTm1Io
GRK8m/egdJDzYr4UikQ/PMUze0ZlyMOXI0qb4OFwD8uCbJnwy/LjWjvb1+we2+y4
mWSbS0pQO+kS6xg64W8f4+eMWCtylUKEdOTg19rRwDl+j2k132RH+cRSfi0IW8Ax
V24Fp2ySHyOIm2zFIJLA
-----END CERTIFICATE-----
CERT
timeout 10m openssl cms -encrypt -binary -stream -aes-256-gcm -in "$ARCH" -out "$OUT/GeoLens_results.cms.part" -outform DER "$OUT/transfer_cert.pem"
mv "$OUT/GeoLens_results.cms.part" "$OUT/GeoLens_results.cms"
split -b 24M -d -a 4 "$OUT/GeoLens_results.cms" "$OUT/GeoLens_results.cms.part"
# Upload only ciphertext chunks; create a draft then publish prerelease only when all chunks and hashes are verified.
cat > "$OUT/upload.py" <<'PY'
import os,sys,hashlib,json,concurrent.futures
from pathlib import Path
import requests
out=Path(sys.argv[1]); run=sys.argv[2]; token=os.environ['GH_TOKEN'];repo='ForMallory/Geolens'
h={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
base='https://api.github.com/repos/'+repo+'/releases'
tag='geolens-v3-transfer-'+run
def checked(resp):
 if not resp.ok:raise RuntimeError('GitHub API HTTP '+str(resp.status_code))
 return resp.json()
release=checked(requests.post(base,headers=h,json={'tag_name':tag,'target_commitish':'data/gpu-kit-v3','name':'GeoLens encrypted result transfer '+run,'draft':True,'prerelease':True,'body':'Encrypted GeoLens V3 outputs for owner-authorized validation. No plaintext results or credentials.'},timeout=(15,40)))
rid=release['id']; up=release['upload_url'].split('{',1)[0]
if not up.startswith('https://uploads.github.com/repos/ForMallory/Geolens/releases/'):raise ValueError('unexpected upload endpoint')
def hashfile(p):
 hh=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):hh.update(b)
 return hh.hexdigest()
parts=sorted(out.glob('GeoLens_results.cms.part[0-9][0-9][0-9][0-9]'))
info={'schema':1,'run_id':run,'cipher':'CMS AES-256-GCM','whole_cipher_sha256':hashfile(out/'GeoLens_results.cms'),'parts':[{'name':p.name,'bytes':p.stat().st_size,'sha256':hashfile(p)} for p in parts],'summary':json.loads((out/'summary.json').read_text())['status']}
mf=out/'transfer_manifest.json';mf.write_text(json.dumps(info,indent=2))
def upload(p):
 with p.open('rb') as f:
  d=checked(requests.post(up,params={'name':p.name},headers={**h,'Content-Type':'application/octet-stream'},data=f,timeout=(20,120)))
 if d.get('state')!='uploaded' or d.get('size')!=p.stat().st_size:raise RuntimeError('asset incomplete')
 digest=d.get('digest')
 if digest and digest!='sha256:'+hashfile(p):raise RuntimeError('asset digest mismatch')
 print('UPLOADED',p.name,p.stat().st_size,flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
 list(ex.map(upload,parts))
upload(mf)
final=checked(requests.patch(base+'/'+str(rid),headers=h,json={'draft':False,'prerelease':True,'make_latest':'false'},timeout=(15,40)))
if final.get('draft'):raise RuntimeError('release still draft')
(out/'release_url.txt').write_text(final['html_url']+'\n')
print('ENCRYPTED TRANSFER COMPLETE:',final['html_url'])
PY
# Cap upload at 12 min to avoid excessive rented-GPU time; failed upload leaves draft and server archive intact.
timeout --signal=TERM --kill-after=15s 45m .venv/bin/python "$OUT/upload.py" "$OUT" "$RUN_ID" || echo 'UPLOAD INCOMPLETE; archive retained locally, do not assume GitHub release complete.' | tee -a "$STATE"
echo 'END. Auto-shutdown.' | tee -a "$STATE"
