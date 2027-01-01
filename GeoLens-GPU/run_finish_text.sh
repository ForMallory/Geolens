#!/usr/bin/env bash
# GeoLens V3: preserve the existing 200+242 visual outputs and resume only missing text.
set -Eeuo pipefail
cd "$(dirname "$(realpath "$0")")"
[[ -f data/manifest.jsonl && -x .venv/bin/python && -f scripts/audit_raw_v3.py ]]
BASE=/root/autodl-tmp
LOG="$BASE/geolens_v3_resume_text.log"
MINUTES="${GEOLENS_RESUME_MINUTES:-15}"
[[ "$MINUTES" =~ ^[0-9]+$ ]] && ((MINUTES>=1 && MINUTES<=30)) || { echo "Budget must be 1-30 minutes"; exit 2; }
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
# The prior real run passed a 32/32 live smoke test and processed thousands of features.
# Resume remaining workload only; no requirement for another untouched question.
set +e
timeout --signal=TERM --kill-after=30s "${MINUTES}m" bash -c '
 set -e
 echo "FINAL TEXT RESUME START $(date -Is)"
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
