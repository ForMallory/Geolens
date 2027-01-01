#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname "$0")"
mode="${1:-all}"
case "$mode" in pilot|all) ;; *) exit 2;; esac
D="results/v3_$mode"
[[ -f "$D/qa/v3_summary.json" ]] || { echo "Run audit first"; exit 1; }
.venv/bin/python - "$D/qa/v3_summary.json" <<'PY'
import json,sys
s=json.load(open(sys.argv[1]));print(s)
if s['complete_depth_text_questions']!=s['question_count'] or s['base_artifact_audit_status']!='automated_outputs_complete':raise SystemExit('Incomplete outputs: finish failed stages before packaging.')
PY
out="${2:-../GeoLens_v3_${mode}_results.tar.gz}"
tmp="${out}.part"
tar -czf "$tmp" "$D" results/v3_references data/manifest.jsonl data/reference_manifest.jsonl data/pilot25.jsonl data/ATTRIBUTIONS.md prompts logs
tar -tzf "$tmp" >/dev/null
mv "$tmp" "$out";sha256sum "$out";ls -lh "$out"
echo "Verified package. Stop GPU from AutoDL console when safe. Do not release disk until downloaded."
