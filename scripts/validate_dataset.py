#!/usr/bin/env python3
"""Validate GeoLens v1 offline question packages without writing anything."""
import argparse
import sys
from pathlib import Path
from dataset_lib import DatasetError, validate_source

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    args=parser.parse_args()
    try: items=validate_source(args.source)
    except (DatasetError,OSError,ValueError) as e:
        print(f"[ERROR] {e}",file=sys.stderr);return 1
    for _,m,sha in items: print(f"[VALID] {m['question_id']} {sha[:12]}")
    print(f"{len(items)} question(s) passed")
    return 0
if __name__=="__main__": sys.exit(main())
