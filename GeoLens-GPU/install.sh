#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python -c 'import sys; assert (3,10)<=sys.version_info[:2]<=(3,12), "Use Python 3.10–3.12"'
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch==2.7.1 torchvision==0.22.1 --index-url "${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cu126}"
python -m pip install -r requirements.txt
python -m pip check
if [[ "${SKIP_CUDA_CHECK:-0}" != 1 ]]; then
 python -c 'import torch,torchvision,cv2,rasterio; print(torch.__version__,torchvision.__version__,torch.version.cuda); assert torch.cuda.is_available(),"CUDA unavailable"; print(torch.cuda.get_device_name(0),torch.cuda.get_device_properties(0).total_memory/2**30,"GiB")'
else
 echo "Dependencies installed; CUDA will be checked after GPU startup."
fi
