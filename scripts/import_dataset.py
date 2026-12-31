#!/usr/bin/env python3
"""Validate then import one question directory or a batch of questions."""
import argparse
import sys
from pathlib import Path
from dataset_lib import DatasetError, import_dataset

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--storage",type=Path,default=Path(__file__).resolve().parents[1]/"storage")
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    try:
        items=import_dataset(args.source,args.storage,dry_run=args.dry_run)
    except (DatasetError,OSError,ValueError) as e:
        print(f"[ERROR] {e}",file=sys.stderr)
        return 1
    for m in items: print(f"[{'VALID' if args.dry_run else 'IMPORTED'}] {m['question_id']}")
    print(f"{len(items)} question(s); {'dry run, no data written' if args.dry_run else 'committed successfully'}")
    return 0
if __name__=="__main__": sys.exit(main())
