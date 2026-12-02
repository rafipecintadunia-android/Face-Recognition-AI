#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import email
from email.header import decode_header
import html
import imaplib
import json
import os
from pathlib import Path
import re


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    chunks: list[str] = []
    for part, enc in parts:
        if isinstance(part, bytes):
            charset = enc or "utf-8"
            try:
                chunks.append(part.decode(charset, errors="replace"))
            except LookupError:
                chunks.append(part.decode("utf-8", errors="replace"))
        else:
            chunks.append(str(part))
    return "".join(chunks).strip()


def clean_preview(msg: email.message.Message, max_len: int = 160) -> str:
    raw_text = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                decoded = payload.decode(charset, errors="replace")
            except LookupError:
                decoded = payload.decode("utf-8", errors="replace")
            if ctype == "text/plain":
                raw_text = decoded
                break
            if ctype == "text/html" and not raw_text:
                stripped = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", decoded)
                stripped = re.sub(r"(?s)<[^>]+>", " ", stripped)
                raw_text = html.unescape(stripped)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            try:
                raw_text = payload.decode(charset, errors="replace")
            except LookupError:
                raw_text = payload.decode("utf-8", errors="replace")

    compact = re.sub(r"\s+", " ", raw_text).strip()
    if len(compact) > max_len:
        return compact[:max_len].rstrip() + "..."
    return compact


def fetch_api_messages(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
    msg_id: str | None = None,
) -> list[dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    items: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        if msg_id:
            target_ids = [msg_id.strip().encode("utf-8")]
        else:
            st, data = mail.search(None, "ALL")
            if st != "OK" or not data or not data[0]:
                return items
            all_ids = data[0].split()
            target_ids = list(reversed(all_ids[-limit:] if limit > 0 else all_ids))

        for num in target_ids:
            fst, msg_data = mail.fetch(num, "(BODY.PEEK[])")
            if fst != "OK" or not msg_data:
                continue
            raw_bytes = b""
            for entry in msg_data:
                if isinstance(entry, tuple) and entry[1]:
                    raw_bytes = entry[1]
                    break
            if not raw_bytes:
                continue
            msg = email.message_from_bytes(raw_bytes)
            mid_str = num.decode("utf-8", errors="ignore")
            items.append(
                {
                    "id": mid_str,
                    "from": decode_mime_header(msg.get("From")),
                    "to": decode_mime_header(msg.get("To")),
                    "subject": decode_mime_header(msg.get("Subject")) or "(Tanpa Subjek)",
                    "date": decode_mime_header(msg.get("Date")),
                    "preview": clean_preview(msg),
                }
            )
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return items


def render_html_only_view(mailbox: str, messages: list[dict], generated_at: str) -> str:
    rows_html: list[str] = []
    for m in messages:
        rows_html.append(
            "<tr>"
            f"<td>{html.escape(m['id'])}</td>"
            f"<td>{html.escape(m['from'])}</td>"
            f"<td><b>{html.escape(m['subject'])}</b> - {html.escape(m['preview'])}</td>"
            f"<td>{html.escape(m['date'])}</td>"
            "</tr>"
        )
    body_rows = "\n".join(rows_html) if rows_html else '<tr><td colspan="4">Tidak ada pesan.</td></tr>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>HTML-Only Gmail API View - {html.escape(mailbox)}</title>
</head>
<body>
<h1>HTML-Only Gmail View ({html.escape(mailbox)})</h1>
<p>Generated: {html.escape(generated_at)} | Count: {len(messages)}</p>
<table border="1" cellpadding="6" cellspacing="0">
<thead>
<tr><th>ID</th><th>From</th><th>Subject &amp; Snippet</th><th>Date</th></tr>
</thead>
<tbody>
{body_rows}
</tbody>
</table>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Building an API from HTML-Only Gmail View")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--id", dest="msg_id", default=None, help="Ambil 1 pesan spesifik berdasarkan ID IMAP")
    parser.add_argument(
        "--json-out",
        default=str(Path.home() / "gmail_desktop_integration" / "html_api_response.json"),
    )
    parser.add_argument(
        "--html-out",
        default=str(Path.home() / "gmail_desktop_integration" / "html_inbox_snapshot.html"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    messages = fetch_api_messages(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        limit=args.limit,
        msg_id=args.msg_id,
    )

    endpoint = f"/api/v1/messages/{args.msg_id}" if args.msg_id else "/api/v1/messages"
    api_payload = {
        "api_version": "v1",
        "source_mode": "html-only-structured",
        "endpoint": endpoint,
        "generated_at_utc": now_utc,
        "mailbox": args.mailbox,
        "count": len(messages),
        "messages": messages,
    }

    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(api_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    html_path = Path(args.html_out)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(render_html_only_view(args.mailbox, messages, now_utc), encoding="utf-8")

    print(f"Endpoint  : {endpoint} ({len(messages)} pesan)")
    print(f"JSON API  : {json_path}")
    print(f"HTML View : {html_path}")
    for m in messages:
        print(f"  [{m['id']}] {m['subject']} — {m['from']}")


if __name__ == "__main__":
    main()
