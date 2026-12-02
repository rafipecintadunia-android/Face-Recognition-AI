#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${HOME}/.config/gmail_desktop_integration/.env"
if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
fi

python3 "${HOME}/gmail_desktop_integration/hacking_gmail_suite.py" "$@"
