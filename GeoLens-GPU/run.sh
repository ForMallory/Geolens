#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
mode="${1:-pilot}"
case "$mode" in
 pilot) export GEOLENS_MANIFEST=pilot25.jsonl GEOLENS_OUTPUT=results/v3_pilot;;
 all) export GEOLENS_MANIFEST=manifest.jsonl GEOLENS_OUTPUT=results/v3_all;;
 *) echo "Usage: bash run.sh pilot|all [prepare|vision|references|dem|match|text|audit|full]" >&2; exit 2;;
esac
export GEOLENS_REFERENCE_MANIFEST=reference_manifest.jsonl GEOLENS_REFERENCE_OUTPUT=results/v3_references
stage="${2:-full}"
case "$stage" in prepare|vision|references|dem|match|text|audit|full) ;; *) echo "Unknown stage" >&2; exit 2;; esac
source .venv/bin/activate
export HF_HOME="${HF_HOME:-$PWD/model_cache}" TOKENIZERS_PARALLELISM=false OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 GEOLENS_DEVICE=cuda HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
mkdir -p "$GEOLENS_OUTPUT" "$GEOLENS_REFERENCE_OUTPUT" logs
exec > >(tee -a "logs/v3_${mode}_${stage}.log") 2>&1
python scripts/check_inputs.py
if [[ "$mode" == all || "$mode" == pilot ]]; then python scripts/reuse_pilot.py; fi
if [[ "$stage" == prepare ]]; then python scripts/download_models.py --stage all; exit; fi
gpu_check(){ nvidia-smi; python -c 'import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))'; }
if [[ "$stage" == full || "$stage" == vision ]]; then
 gpu_check
 python scripts/download_models.py --stage vision
 python scripts/download_models.py --stage depth
 for phase in sam det semantic ocr; do python -u scripts/vision_pilot.py --scope questions --phase "$phase"; done
 python -u scripts/selectable_regions.py
 python -u scripts/vision_pilot.py --scope questions --phase features
 python -u scripts/depth_pilot.py
fi
if [[ "$stage" == full || "$stage" == references ]]; then
 gpu_check
 python scripts/download_models.py --stage vision
 for phase in sam det semantic features; do python -u scripts/vision_pilot.py --scope references --phase "$phase"; done
 python scripts/audit_references.py
fi
if [[ "$stage" == full || "$stage" == dem ]]; then
 python -u scripts/dem_pilot.py || echo 'Local DSM incomplete; check logs'
 python -u scripts/dem_regional.py || echo '15 km DSM incomplete; check logs'
fi
if [[ "$stage" == full || "$stage" == match ]]; then python -u scripts/match_pilot.py; fi
if [[ "$stage" == full || "$stage" == text ]]; then
 gpu_check
 python scripts/download_models.py --stage text
 python -u scripts/explain_pilot.py || echo 'Some VLM drafts failed validation; cached raw outputs and templates retained. Repeat text only to retry.'
 python -u scripts/apply_verified_markers.py
fi
if [[ "$stage" == full || "$stage" == audit ]]; then
 python scripts/audit_references.py
 python -u scripts/audit_pilot.py || true
 python -u scripts/audit_v2.py
fi
echo "Stage finished: $mode $stage (read QA before publishing)"
