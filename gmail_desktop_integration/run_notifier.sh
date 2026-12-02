#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${GMAIL_USER:?Set GMAIL_USER dulu}"
: "${GMAIL_APP_PASSWORD:?Set GMAIL_APP_PASSWORD dulu}"

python3 "${SCRIPT_DIR}/gmail_notifier.py" "$@"
