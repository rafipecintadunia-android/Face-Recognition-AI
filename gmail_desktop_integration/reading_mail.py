#!/usr/bin/env python3
import argparse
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


def html_to_text(raw_html: str) -> str:
    cleaned = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html)
    cleaned = re.sub(r"(?i)<br\s*/?>", "\n", cleaned)
    cleaned = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>", "\n", cleaned)
    cleaned = re.sub(r"(?s)<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in cleaned.splitlines()]
    compact: list[str] = []
    prev_empty = False
    for ln in lines:
        if not ln:
            if not prev_empty:
                compact.append("")
            prev_empty = True
        else:
            compact.append(ln)
            prev_empty = False
    return "\n".join(compact).strip()


def extract_content(msg: email.message.Message) -> dict:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[dict] = []

    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "").lower()
            filename = decode_mime_header(part.get_filename())
            payload = part.get_payload(decode=True)
            if payload is None:
                continue

            if "attachment" in disp or filename:
                attachments.append(
                    {
                        "filename": filename or "unnamed_attachment",
                        "content_type": ctype,
                        "size_bytes": len(payload),
                    }
                )
                continue

            charset = part.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except LookupError:
                text = payload.decode("utf-8", errors="replace")

            if ctype == "text/plain":
                plain_parts.append(text)
            elif ctype == "text/html":
                html_parts.append(text)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except LookupError:
                text = payload.decode("utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                html_parts.append(text)
            else:
                plain_parts.append(text)

    if plain_parts:
        body_text = "\n\n".join(p.strip() for p in plain_parts if p.strip())
        source_type = "text/plain"
    elif html_parts:
        body_text = html_to_text("\n\n".join(html_parts))
        source_type = "text/html->text"
    else:
        body_text = ""
        source_type = "empty"

    return {
        "source_type": source_type,
        "body_text": body_text,
        "attachments": attachments,
    }


def read_message(
    email_user: str,
    app_password: str,
    mailbox: str,
    msg_id: str | None,
) -> dict:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        if msg_id:
            target_num = msg_id.strip().encode("utf-8")
        else:
            st, data = mail.search(None, "ALL")
            if st != "OK" or not data or not data[0]:
                raise RuntimeError(f"Tidak ada pesan di mailbox '{mailbox}'")
            target_num = data[0].split()[-1]

        st, msg_data = mail.fetch(target_num, "(RFC822)")
        if st != "OK" or not msg_data:
            raise RuntimeError(f"Pesan ID {target_num.decode(errors='ignore')} tidak ditemukan.")

        raw_bytes = b""
        for entry in msg_data:
            if isinstance(entry, tuple) and entry[1]:
                raw_bytes = entry[1]
                break
        if not raw_bytes:
            raise RuntimeError("Konten mentah pesan kosong.")

        msg = email.message_from_bytes(raw_bytes)
        content = extract_content(msg)
        return {
            "id": target_num.decode("utf-8", errors="ignore"),
            "mailbox": mailbox,
            "from": decode_mime_header(msg.get("From")),
            "to": decode_mime_header(msg.get("To")),
            "subject": decode_mime_header(msg.get("Subject")),
            "date": decode_mime_header(msg.get("Date")),
            "content_source": content["source_type"],
            "attachments": content["attachments"],
            "body": content["body_text"],
        }
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Reading Mail Reader & Body Extractor (IMAP)")
    parser.add_argument("--id", dest="msg_id", default=None, help="Nomor ID pesan IMAP (default: pesan terbaru)")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--max-chars", type=int, default=1800, help="Batas karakter body (0 = tanpa batas)")
    parser.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "read_mail_latest.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    data = read_message(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        msg_id=args.msg_id,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    body = data["body"]
    if args.max_chars > 0 and len(body) > args.max_chars:
        body = body[: args.max_chars] + "\n... [terpotong]"

    print(f"ID       : #{data['id']} ({data['mailbox']})")
    print(f"From     : {data['from']}")
    print(f"To       : {data['to']}")
    print(f"Date     : {data['date']}")
    print(f"Subject  : {data['subject']}")
    print(f"Format   : {data['content_source']} | Lampiran: {len(data['attachments'])}")
    for att in data["attachments"]:
        print(f"  - {att['filename']} ({att['content_type']}, {att['size_bytes']}B)")
    print("-" * 50)
    print(body or "(Tidak ada isi teks)")
    print("-" * 50)
    print(f"Tersimpan ke: {out_path}")


if __name__ == "__main__":
    main()
