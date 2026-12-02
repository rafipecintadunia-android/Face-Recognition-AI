#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${HOME}/.config/gmail_desktop_integration/.env"
if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
fi

: "${GMAIL_USER:?Set GMAIL_USER di .env}"
: "${GMAIL_APP_PASSWORD:?Set GMAIL_APP_PASSWORD di .env}"

python3 "${HOME}/gmail_desktop_integration/integrate_existing_mail.py" "$@"
