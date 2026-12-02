#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
from email.message import EmailMessage
import imaplib
import json
import os
from pathlib import Path
import re
import smtplib
import ssl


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


def html_to_text(html_content: str) -> str:
    cleaned = re.sub(r"<(style|script)[^>]*>.*?</\1>", "", html_content, flags=re.S | re.I)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def extract_body_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        plain_parts: list[str] = []
        html_parts: list[str] = []
        for part in msg.walk():
            disposition = str(part.get("Content-Disposition") or "")
            if "attachment" in disposition.lower():
                continue
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except LookupError:
                text = payload.decode("utf-8", errors="replace")
            if ctype == "text/plain":
                plain_parts.append(text)
            elif ctype == "text/html":
                html_parts.append(html_to_text(text))
        if plain_parts:
            return "\n".join(plain_parts).strip()
        if html_parts:
            return "\n".join(html_parts).strip()
        return ""

    payload = msg.get_payload(decode=True)
    if payload is None:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    try:
        text = payload.decode(charset, errors="replace")
    except LookupError:
        text = payload.decode("utf-8", errors="replace")
    if msg.get_content_type() == "text/html":
        return html_to_text(text)
    return text.strip()


def cmd_list(args: argparse.Namespace, email_user: str, app_password: str) -> None:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    items: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(args.mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{args.mailbox}'")

        criteria = "UNSEEN" if args.unseen else "ALL"
        status, data = mail.search(None, criteria)
        if status == "OK" and data and data[0]:
            msg_ids = data[0].split()
            selected = msg_ids[-args.limit :] if args.limit > 0 else msg_ids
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
                items.append(
                    {
                        "id": num.decode("utf-8", errors="ignore"),
                        "from": decode_mime_words(msg.get("From")),
                        "subject": decode_mime_words(msg.get("Subject")),
                        "date": decode_mime_words(msg.get("Date")),
                    }
                )
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Tersimpan {len(items)} pesan dari '{args.mailbox}' ke {out_path}")
    for it in items[:10]:
        print(f"  [{it['id']}] {it['subject']} — {it['from']}")


def cmd_read(args: argparse.Namespace, email_user: str, app_password: str) -> None:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(args.mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{args.mailbox}'")

        status, msg_data = mail.fetch(args.msg_id.encode("utf-8"), "(BODY.PEEK[])")
        if status != "OK" or not msg_data:
            raise RuntimeError(f"Pesan ID '{args.msg_id}' tidak ditemukan di '{args.mailbox}'")

        raw_msg = b""
        for entry in msg_data:
            if isinstance(entry, tuple) and entry[1]:
                raw_msg = entry[1]
                break
        msg = email.message_from_bytes(raw_msg)
        body = extract_body_text(msg)
        if args.max_chars > 0 and len(body) > args.max_chars:
            body = body[: args.max_chars] + "\n... [terpotong]"

        print(f"ID      : {args.msg_id}")
        print(f"From    : {decode_mime_words(msg.get('From'))}")
        print(f"To      : {decode_mime_words(msg.get('To'))}")
        print(f"Date    : {decode_mime_words(msg.get('Date'))}")
        print(f"Subject : {decode_mime_words(msg.get('Subject'))}")
        print("-" * 50)
        print(body or "(Tidak ada isi teks)")
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def cmd_send(args: argparse.Namespace, email_user: str, app_password: str) -> None:
    msg = EmailMessage()
    msg["From"] = email_user
    msg["To"] = args.to
    msg["Subject"] = args.subject
    msg.set_content(args.body)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(email_user, app_password)
        server.send_message(msg)

    print(f"Email berhasil dikirim ke {args.to} dengan subjek '{args.subject}'")


def main() -> None:
    parser = argparse.ArgumentParser(description="Getting Inside Gmail CLI (IMAP & SMTP)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_list = subparsers.add_parser("list", help="Cek & simpan daftar pesan")
    p_list.add_argument("--mailbox", default="INBOX")
    p_list.add_argument("--limit", type=int, default=15)
    p_list.add_argument("--unseen", action="store_true")
    p_list.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "inside_mail_list.json"),
    )

    p_read = subparsers.add_parser("read", help="Baca isi pesan berdasarkan ID")
    p_read.add_argument("msg_id", help="Nomor ID pesan dari perintah list")
    p_read.add_argument("--mailbox", default="INBOX")
    p_read.add_argument("--max-chars", type=int, default=1500)

    p_send = subparsers.add_parser("send", help="Kirim email lewat SMTP SSL")
    p_send.add_argument("--to", required=True, help="Alamat email tujuan")
    p_send.add_argument("--subject", required=True, help="Subjek email")
    p_send.add_argument("--body", required=True, help="Isi pesan email")

    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    if args.command == "list":
        cmd_list(args, email_user, app_password)
    elif args.command == "read":
        cmd_read(args, email_user, app_password)
    elif args.command == "send":
        cmd_send(args, email_user, app_password)


if __name__ == "__main__":
    main()
