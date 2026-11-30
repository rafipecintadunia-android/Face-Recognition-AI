#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="default"
MODULE_FILTER="all"
ONLY_TARGET="all"
OUT_DIR="$ROOT_DIR/build/verify"
mkdir -p "$OUT_DIR"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --quick)
      MODE="quick"
      shift
      ;;
    --full)
      MODE="full"
      shift
      ;;
    --module)
      MODULE_FILTER="${2:-all}"
      shift 2
      ;;
    --only)
      ONLY_TARGET="${2:-all}"
      shift 2
      ;;
    *)
      shift
      ;;
  esac
done

TS="$(date +%Y%m%d-%H%M%S)"
LOG_FILE="$OUT_DIR/${MODE}-${TS}.log"
SUMMARY_MD="$OUT_DIR/summary.md"
SUMMARY_JSON="$OUT_DIR/summary.json"

{
  echo "Verify mode: $MODE | module: $MODULE_FILTER | target: $ONLY_TARGET"
  echo "Root: $ROOT_DIR"
  for f in index.html package.json settings.gradle.kts gradle.properties build.gradle.kts LICENSE CONTRIBUTING.md; do
    if [ -e "$ROOT_DIR/$f" ]; then
      echo "[OK] $f exists"
    else
      echo "[MISS] $f missing"
    fi
  done
} | tee "$LOG_FILE"

STATUS="GREEN"
if [ ! -f "$ROOT_DIR/index.html" ] || [ ! -f "$ROOT_DIR/package.json" ]; then
  STATUS="RED"
fi

cat << EOF > "$SUMMARY_MD"
# Verification Summary: $STATUS

* **Mode:** $MODE
* **Module:** $MODULE_FILTER
* **Target:** $ONLY_TARGET
* **Log:** $LOG_FILE
EOF

cat << EOF > "$SUMMARY_JSON"
{
  "status": "$STATUS",
  "mode": "$MODE",
  "module": "$MODULE_FILTER",
  "target": "$ONLY_TARGET",
  "log": "$LOG_FILE"
}
EOF

echo "Summary: $STATUS ($SUMMARY_MD)"
[ "$STATUS" = "GREEN" ]
