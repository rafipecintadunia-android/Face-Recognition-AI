#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${HOME}/.config/gmail_desktop_integration/.env"

if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
fi

export GMAIL_USER="${GMAIL_USER:-rafipecintadunia@gmail.com}"
export GMAIL_APP_PASSWORD="${GMAIL_APP_PASSWORD:-Jawatimur12}"

python3 "${SCRIPT_DIR}/gmail_notifier.py" "$@"
