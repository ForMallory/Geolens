"""Download exact official model revisions; no inference."""
import argparse
from huggingface_hub import snapshot_download
from model_specs import SPECS
FILES=['*.json','*.safetensors','*.txt']
parser=argparse.ArgumentParser()
parser.add_argument('--stage',choices=['all','vision','depth','text'],default='all')
args=parser.parse_args()
keys={'vision':['sam','det','semantic','features'],'depth':['depth'],'text':['vlm'],'all':list(SPECS)}[args.stage]
for key in keys:
 repo,revision=SPECS[key]
 print('Downloading',repo,revision,flush=True)
 print(snapshot_download(repo_id=repo,revision=revision,allow_patterns=FILES,max_workers=2),flush=True)
