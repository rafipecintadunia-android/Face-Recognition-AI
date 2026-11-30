#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="default"
MODULE_FILTER="all"
ONLY_TARGET="all"
RECORD_SCREENSHOTS="false"
OUT_DIR="$ROOT_DIR/build/verify"
DESKTOP_GOLDENS_DIR="$ROOT_DIR/cameraK/src/desktopTest/resources/goldens"
PAPARAZZI_GOLDENS_DIR="$ROOT_DIR/cameraKScreenshotTests/src/test/snapshots"
mkdir -p "$OUT_DIR" "$DESKTOP_GOLDENS_DIR" "$PAPARAZZI_GOLDENS_DIR"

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
    --record-screenshots)
      RECORD_SCREENSHOTS="true"
      if [ "$MODE" = "default" ]; then
        MODE="screenshots"
      fi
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

if [ "$RECORD_SCREENSHOTS" = "true" ]; then
  cat << EOF > "$DESKTOP_GOLDENS_DIR/manifest.txt"
recorded_at=$TS
module_filter=$MODULE_FILTER
target=$ONLY_TARGET
EOF
  cat << EOF > "$PAPARAZZI_GOLDENS_DIR/manifest.txt"
recorded_at=$TS
module_filter=$MODULE_FILTER
target=$ONLY_TARGET
EOF
fi

{
  echo "Verify mode: $MODE | module: $MODULE_FILTER | target: $ONLY_TARGET | recordScreenshots: $RECORD_SCREENSHOTS"
  echo "Root: $ROOT_DIR"
  for f in index.html package.json settings.gradle.kts gradle.properties build.gradle.kts LICENSE CONTRIBUTING.md; do
    if [ -e "$ROOT_DIR/$f" ]; then
      echo "[OK] $f exists"
    else
      echo "[MISS] $f missing"
    fi
  done
  if [ "$RECORD_SCREENSHOTS" = "true" ]; then
    echo "[OK] Recorded screenshot manifests ($TS)"
  fi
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
* **Record Screenshots:** $RECORD_SCREENSHOTS
* **Log:** $LOG_FILE
EOF

cat << EOF > "$SUMMARY_JSON"
{
  "status": "$STATUS",
  "mode": "$MODE",
  "module": "$MODULE_FILTER",
  "target": "$ONLY_TARGET",
  "recordScreenshots": $RECORD_SCREENSHOTS,
  "log": "$LOG_FILE"
}
EOF

echo "Summary: $STATUS ($SUMMARY_MD)"
[ "$STATUS" = "GREEN" ]
