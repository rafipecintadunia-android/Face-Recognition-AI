#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
import imaplib
import json
import os
from pathlib import Path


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


def fetch_existing_mail(
    email_user: str,
    app_password: str,
    mailbox: str = "INBOX",
    limit: int = 20,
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
        selected_ids = msg_ids[-limit:] if limit > 0 else msg_ids

        for num in reversed(selected_ids):
            status, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE MESSAGE-ID)])")
            if status != "OK" or not msg_data:
                continue
            raw_header = b""
            for entry in msg_data:
                if isinstance(entry, tuple) and entry[1]:
                    raw_header = entry[1]
                    break
            msg = email.message_from_bytes(raw_header)
            items.append(
                {
                    "id": num.decode("utf-8", errors="ignore"),
                    "from": decode_mime_words(msg.get("From")),
                    "to": decode_mime_words(msg.get("To")),
                    "subject": decode_mime_words(msg.get("Subject")),
                    "date": decode_mime_words(msg.get("Date")),
                    "message_id": decode_mime_words(msg.get("Message-ID")),
                }
            )
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return items


def main() -> None:
    parser = argparse.ArgumentParser(description="Integrate Existing Mail via IMAP")
    parser.add_argument("--mailbox", default="INBOX", help="Nama folder IMAP (default: INBOX)")
    parser.add_argument("--limit", type=int, default=20, help="Jumlah pesan terbaru yang diambil (default: 20)")
    parser.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "existing_mail_export.json"),
        help="Path file output JSON",
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    messages = fetch_existing_mail(email_user, app_password, mailbox=args.mailbox, limit=args.limit)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(messages, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Berhasil mengintegrasikan {len(messages)} pesan dari '{args.mailbox}' ke {out_path}")


if __name__ == "__main__":
    main()
