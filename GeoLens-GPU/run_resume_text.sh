#!/usr/bin/env bash
# GeoLens V3: preserve the existing 200+242 visual outputs and resume only missing text.
set -Eeuo pipefail
cd "$(dirname "$(realpath "$0")")"
[[ -f data/manifest.jsonl && -x .venv/bin/python && -f scripts/audit_raw_v3.py ]]
BASE=/root/autodl-tmp
LOG="$BASE/geolens_v3_resume_text.log"
MINUTES="${GEOLENS_RESUME_MINUTES:-103}"
[[ "$MINUTES" =~ ^[0-9]+$ ]] && ((MINUTES>=1 && MINUTES<=103)) || { echo "Budget must be 1-103 minutes"; exit 2; }
if [[ "${1:-}" != worker ]]; then
  .venv/bin/python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))'
  nohup bash "$0" worker </dev/null >>"$LOG" 2>&1 &
  echo "Started text-only PID $!; log $LOG"
  exit 0
fi
exec 9>"$BASE/geolens_v3_job.lock"
flock -n 9 || { echo 'Existing job active, refusing duplicate'; exit 1; }
finish(){ rc=$?; trap - EXIT; echo "RESUME_EXIT=$rc"; sync; /usr/bin/shutdown || echo 'WARNING shutdown failed; use console'; }
trap finish EXIT
export HF_HOME="$PWD/model_cache" HF_HUB_OFFLINE=1 GEOLENS_VLM_PARALLEL=8 GEOLENS_VLM_BATCH=8 \
  GEOLENS_MANIFEST=manifest.jsonl GEOLENS_OUTPUT=results/v3_all GEOLENS_REFERENCE_MANIFEST=reference_manifest.jsonl \
  GEOLENS_REFERENCE_OUTPUT=results/v3_references TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 GEOLENS_DEVICE=cuda
echo "RESUME_START=$(date -Is) BUDGET_MINUTES=$MINUTES"
.venv/bin/python scripts/audit_raw_v3.py
# Pick a genuinely new moderate-size question; do not smoke-test already cached content.
SMOKE=$(.venv/bin/python - <<'PY'
import json,sys
from pathlib import Path
sys.path.insert(0,'scripts')
from explanation_logic import build_evidence
rows=[json.loads(s) for s in Path('data/manifest.jsonl').read_text().splitlines()]
options=[]
for r in rows:
 d=Path('results/v3_all')/r['group_id']
 if any((d/'vlm_batches_v3').glob('*.json')):continue
 a=build_evidence(d)
 n=sum(bool(x['type']=='instance_proposal' or x.get('area_fraction',0)>=.002 or x.get('reference_group_id')) for x in a)
 if n>0:options.append((abs(n-32),r['group_id']))
if not options:raise SystemExit('No untouched question for smoke test')
print(min(options)[1])
PY
)
export SMOKE
echo "SMOKE_GROUP=$SMOKE"
# Timeout includes the live smoke test and remaining work.
set +e
timeout --signal=TERM --kill-after=30s "${MINUTES}m" bash -c '
 set -e
 GEOLENS_VLM_GROUP_ID="$SMOKE" .venv/bin/python -u scripts/explain_pilot.py
 .venv/bin/python - "$SMOKE" <<PY
import json,sys
from pathlib import Path
d=Path("results/v3_all")/sys.argv[1]
a=json.loads((d/"explanations.json").read_text());c=a["counts"]
assert c["vlm_expected"]>0 and c["vlm_expected"]==c["vlm_valid"] and not a["missing_vlm_ids"],c
print("SMOKE PASSED",sys.argv[1],c["vlm_valid"],"/",c["vlm_expected"],flush=True)
PY
 echo "FULL TEXT RESUME START $(date -Is)"
 .venv/bin/python -u scripts/explain_pilot.py
 .venv/bin/python scripts/apply_verified_markers.py
'
rc=$?
set -e
echo "COMPUTE_EXIT=$rc"
# Cache files are atomic and kept; packing/upload follows on cheap CPU/no-card instance.
.venv/bin/python scripts/audit_raw_v3.py || true
echo "RESUME_END=$(date -Is); preserve results/v3_all and results/v3_references; shutdown."
exit "$rc"
