#!/usr/bin/env python3
import argparse
from collections import Counter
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


def build_imap_criteria(query: str | None, unseen_only: bool) -> list[str]:
    criteria: list[str] = []
    if unseen_only:
        criteria.append("UNSEEN")
    if query:
        safe_q = query.replace('"', "")
        criteria.extend(["OR", "SUBJECT", f'"{safe_q}"', "FROM", f'"{safe_q}"'])
    return criteria or ["ALL"]


def run_power_tips(
    email_user: str,
    app_password: str,
    mailbox: str = "INBOX",
    query: str | None = None,
    unseen_only: bool = False,
    limit: int = 25,
) -> dict:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    messages: list[dict] = []
    sender_counts: Counter[str] = Counter()

    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        criteria = build_imap_criteria(query, unseen_only)
        status, data = mail.search(None, *criteria)
        if status != "OK" or not data or not data[0]:
            return {
                "mailbox": mailbox,
                "criteria": criteria,
                "matched_count": 0,
                "top_senders": [],
                "messages": [],
            }

        msg_ids = data[0].split()
        total_matched = len(msg_ids)
        selected_ids = msg_ids[-limit:] if limit > 0 else msg_ids

        for num in reversed(selected_ids):
            status, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])")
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

            if sender:
                sender_counts[sender] += 1

            messages.append(
                {
                    "id": num.decode("utf-8", errors="ignore"),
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

    top_senders = [
        {"sender": sender, "count": count}
        for sender, count in sender_counts.most_common(5)
    ]

    return {
        "mailbox": mailbox,
        "criteria": criteria,
        "matched_count": total_matched,
        "exported_count": len(messages),
        "top_senders": top_senders,
        "messages": messages,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Gmail Power Tips CLI Helper via IMAP")
    parser.add_argument("--mailbox", default="INBOX", help="Nama folder IMAP (default: INBOX)")
    parser.add_argument("--query", default=None, help="Cari kata kunci pada Subject atau From")
    parser.add_argument("--unseen", action="store_true", help="Ambil hanya pesan yang belum dibaca")
    parser.add_argument("--limit", type=int, default=25, help="Jumlah pesan terbaru yang diproses (default: 25)")
    parser.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "power_tips_report.json"),
        help="Path file output JSON",
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    report = run_power_tips(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        query=args.query,
        unseen_only=args.unseen,
        limit=args.limit,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Mailbox: {report['mailbox']} | Cocok: {report['matched_count']} | Tersimpan: {report['exported_count']}")
    print(f"Laporan disimpan ke: {out_path}")
    if report["top_senders"]:
        print("Top pengirim pada hasil ini:")
        for item in report["top_senders"]:
            print(f"  - {item['sender']}: {item['count']} pesan")


if __name__ == "__main__":
    main()
