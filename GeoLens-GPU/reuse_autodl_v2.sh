#!/usr/bin/env bash
# Link cached environment/models/results on the same AutoDL persistent disk.
# Never remove or overwrite an existing destination or source.
set -Eeuo pipefail
cd "$(dirname "$0")"
OLD="$(realpath "${1:-/root/autodl-tmp/Geolens-data-gpu-kit-v2/GeoLens-GPU}")"
[[ -x "$OLD/.venv/bin/python" && -d "$OLD/model_cache/hub" ]] || { echo "Existing v2 environment or cache not found: $OLD" >&2; exit 2; }
link(){ if [[ ! -e "$2" && ! -L "$2" ]]; then ln -s "$1" "$2"; else echo "Keep existing $2";fi; }
link "$OLD/.venv" .venv
link "$OLD/model_cache" model_cache
[[ ! -d "$OLD/dem_cache" ]] || link "$OLD/dem_cache" dem_cache
mkdir -p results
[[ ! -d "$OLD/results/pilot" ]] || link "$OLD/results/pilot" results/prior_pilot
.venv/bin/python -c 'import torch,transformers,cv2,rasterio;print("Environment OK",torch.__version__,transformers.__version__)'
HF_HOME="$PWD/model_cache" HF_HUB_OFFLINE=1 .venv/bin/python scripts/download_models.py --stage all
echo "Reused environment and all pinned cached models. No new downloads."
