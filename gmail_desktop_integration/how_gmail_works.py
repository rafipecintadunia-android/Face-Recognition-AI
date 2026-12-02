#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
import imaplib
import json
import os
from pathlib import Path
import re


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


def parse_mailbox_line(raw_line: bytes) -> tuple[str, list[str]]:
    text = raw_line.decode("utf-8", errors="replace")
    flags_match = re.search(r"\(([^)]*)\)", text)
    flags = flags_match.group(1).split() if flags_match else []
    quoted_match = re.findall(r'"([^"]*)"', text)
    if quoted_match:
        name = quoted_match[-1]
    else:
        parts = text.split()
        name = parts[-1] if parts else text
    return name, flags


def inspect_mailboxes(mail: imaplib.IMAP4_SSL) -> list[dict]:
    status, data = mail.list()
    mailboxes: list[dict] = []
    if status != "OK" or not data:
        return mailboxes

    for raw in data:
        if not isinstance(raw, bytes):
            continue
        name, flags = parse_mailbox_line(raw)
        if not name:
            continue
        msg_count = None
        try:
            st, cnt_data = mail.status(f'"{name}"', "(MESSAGES UNSEEN)")
            if st == "OK" and cnt_data and cnt_data[0]:
                info_str = cnt_data[0].decode("utf-8", errors="replace")
                m_total = re.search(r"MESSAGES\s+(\d+)", info_str)
                m_unseen = re.search(r"UNSEEN\s+(\d+)", info_str)
                mailboxes.append(
                    {
                        "name": name,
                        "flags": flags,
                        "messages": int(m_total.group(1)) if m_total else None,
                        "unseen": int(m_unseen.group(1)) if m_unseen else None,
                    }
                )
                continue
        except Exception:
            pass
        mailboxes.append(
            {
                "name": name,
                "flags": flags,
                "messages": msg_count,
                "unseen": None,
            }
        )
    return mailboxes


def inspect_message_internals(msg_bytes: bytes, msg_id: str) -> dict:
    msg = email.message_from_bytes(msg_bytes)
    mime_types: list[str] = []
    for part in msg.walk():
        mime_types.append(part.get_content_type())

    received_hops = [decode_mime_words(h) for h in msg.get_all("Received", [])]
    return {
        "id": msg_id,
        "size_bytes": len(msg_bytes),
        "from": decode_mime_words(msg.get("From")),
        "to": decode_mime_words(msg.get("To")),
        "subject": decode_mime_words(msg.get("Subject")),
        "date": decode_mime_words(msg.get("Date")),
        "message_id": decode_mime_words(msg.get("Message-ID")),
        "in_reply_to": decode_mime_words(msg.get("In-Reply-To")),
        "references": decode_mime_words(msg.get("References")),
        "return_path": decode_mime_words(msg.get("Return-Path")),
        "received_hops_count": len(received_hops),
        "latest_received": received_hops[0] if received_hops else "",
        "mime_parts": mime_types,
    }


def run_internals(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
) -> dict:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        mailboxes = inspect_mailboxes(mail)

        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        status, data = mail.search(None, "ALL")
        internals: list[dict] = []
        if status == "OK" and data and data[0]:
            ids = data[0].split()
            selected = ids[-limit:] if limit > 0 else ids
            for num in reversed(selected):
                st, msg_data = mail.fetch(num, "(RFC822)")
                if st != "OK" or not msg_data:
                    continue
                raw_bytes = b""
                for entry in msg_data:
                    if isinstance(entry, tuple) and entry[1]:
                        raw_bytes = entry[1]
                        break
                if raw_bytes:
                    internals.append(
                        inspect_message_internals(raw_bytes, num.decode("utf-8", errors="ignore"))
                    )
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return {
        "account": email_user,
        "inspected_mailbox": mailbox,
        "mailboxes_summary": mailboxes,
        "messages_internals": internals,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="How Gmail Works Inspector (IMAP & Message Internals)")
    parser.add_argument("--mailbox", default="INBOX", help="Mailbox untuk inspeksi pesan (default: INBOX)")
    parser.add_argument("--limit", type=int, default=5, help="Jumlah pesan terbaru yang diinspeksi (default: 5)")
    parser.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "how_gmail_works_report.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    report = run_internals(email_user, app_password, mailbox=args.mailbox, limit=args.limit)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Akun: {report['account']} | Folder terdeteksi: {len(report['mailboxes_summary'])}")
    for mb in report["mailboxes_summary"][:8]:
        print(f"  - {mb['name']}: {mb['messages']} pesan (unseen: {mb['unseen']})")

    print(f"\nInspeksi {len(report['messages_internals'])} pesan terbaru di '{args.mailbox}':")
    for item in report["messages_internals"]:
        print(
            f"  [{item['id']}] {item['subject']} | "
            f"hops={item['received_hops_count']} | size={item['size_bytes']}B | "
            f"mime={','.join(item['mime_parts'])}"
        )
    print(f"\nLaporan lengkap tersimpan di: {out_path}")


if __name__ == "__main__":
    main()
