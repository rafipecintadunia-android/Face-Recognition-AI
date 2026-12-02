#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
import imaplib
import json
import os
from pathlib import Path


THEMES = {
    "dark-focus": {
        "bg": "#0f172a",
        "surface": "#1e293b",
        "text": "#f8fafc",
        "accent": "#38bdf8",
        "alert": "#f87171",
    },
    "high-contrast": {
        "bg": "#000000",
        "surface": "#121212",
        "text": "#ffffff",
        "accent": "#facc15",
        "alert": "#ff4d4f",
    },
    "compact-inbox": {
        "bg": "#f8fafc",
        "surface": "#ffffff",
        "text": "#0f172a",
        "accent": "#0284c7",
        "alert": "#dc2626",
    },
}


def decode_mime_words(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for part, enc in parts:
        if isinstance(part, bytes):
            charset = enc or "utf-8"
            try:
                decoded.append(part.decode(charset, errors="replace"))
            except LookupError:
                decoded.append(part.decode("utf-8", errors="replace"))
        else:
            decoded.append(str(part))
    return "".join(decoded).strip()


def classify_badge(sender: str, subject: str) -> str:
    combined = f"{sender} {subject}".lower()
    if any(k in combined for k in ("fail", "failed", "error", "alert", "security")):
        return "ALERT"
    if any(k in combined for k in ("github", "actions", "build", "workflow")):
        return "DEV"
    return "MAIL"


def generate_css(theme_name: str, out_css: Path) -> None:
    palette = THEMES[theme_name]
    css = f"""/* Skinning Gmail - Theme: {theme_name} */
:root {{
  --gm-bg: {palette["bg"]};
  --gm-surface: {palette["surface"]};
  --gm-text: {palette["text"]};
  --gm-accent: {palette["accent"]};
  --gm-alert: {palette["alert"]};
}}

body, [role="main"] {{
  background-color: var(--gm-bg) !important;
  color: var(--gm-text) !important;
}}

[role="listitem"], .zA {{
  background-color: var(--gm-surface) !important;
  border-left: 3px solid var(--gm-accent) !important;
  padding-top: 4px !important;
  padding-bottom: 4px !important;
}}
"""
    out_css.parent.mkdir(parents=True, exist_ok=True)
    out_css.write_text(css, encoding="utf-8")


def fetch_skinned_messages(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
) -> list[dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    items: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return items

        msg_ids = data[0].split()
        selected = msg_ids[-limit:] if limit > 0 else msg_ids
        for num in reversed(selected):
            status, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            if status != "OK" or not msg_data:
                continue
            raw_header = b""
            for entry in msg_data:
                if isinstance(entry, tuple) and entry[1]:
                    raw_header = entry[1]
                    break
            msg = email.message_from_bytes(raw_header)
            sender = decode_mime_words(msg.get("From"))
            subject = decode_mime_words(msg.get("Subject"))
            date_str = decode_mime_words(msg.get("Date"))
            items.append(
                {
                    "id": num.decode("utf-8", errors="ignore"),
                    "badge": classify_badge(sender, subject),
                    "from": sender,
                    "subject": subject,
                    "date": date_str,
                }
            )
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return items


def print_skinned_view(items: list[dict], theme_name: str) -> None:
    print(f"=== GMAIL SKIN VIEW [{theme_name}] ({len(items)} pesan) ===")
    for it in items:
        badge = it["badge"]
        if badge == "ALERT":
            prefix = "\033[1;31m[ALERT]\033[0m"
        elif badge == "DEV":
            prefix = "\033[1;36m[DEV]\033[0m"
        else:
            prefix = "\033[1;32m[MAIL]\033[0m"
        print(f"{prefix} #{it['id']} | {it['subject']} — {it['from']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Skinning Gmail CLI & Theme Generator")
    parser.add_argument("--theme", choices=list(THEMES.keys()), default="dark-focus")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument(
        "--css-out",
        default=str(Path.home() / "gmail_desktop_integration" / "gmail_skin.css"),
    )
    parser.add_argument(
        "--json-out",
        default=str(Path.home() / "gmail_desktop_integration" / "skinned_inbox.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    css_path = Path(args.css_out)
    generate_css(args.theme, css_path)

    items = fetch_skinned_messages(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        limit=args.limit,
    )
    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")

    print_skinned_view(items, args.theme)
    print(f"CSS tersimpan di : {css_path}")
    print(f"JSON tersimpan di: {json_path}")


if __name__ == "__main__":
    main()
