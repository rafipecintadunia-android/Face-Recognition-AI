#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import email
from email.header import decode_header
from email.message import EmailMessage
import imaplib
import json
import os
from pathlib import Path
import smtplib
import ssl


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


def send_self_note(
    email_user: str,
    app_password: str,
    tag: str,
    title: str,
    content: str,
) -> None:
    msg = EmailMessage()
    msg["From"] = email_user
    msg["To"] = email_user
    msg["Subject"] = f"[{tag.upper()}] {title}"
    msg.set_content(content)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(email_user, app_password)
        server.send_message(msg)


def save_note_entry(store_path: Path, entry: dict) -> list[dict]:
    store_path.parent.mkdir(parents=True, exist_ok=True)
    items: list[dict] = []
    if store_path.exists():
        try:
            loaded = json.loads(store_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except Exception:
            items = []
    items.append(entry)
    trimmed = items[-300:]
    store_path.write_text(json.dumps(trimmed, indent=2, ensure_ascii=False), encoding="utf-8")
    return trimmed


def scan_task_messages(
    email_user: str,
    app_password: str,
    mailbox: str,
    tag: str,
    limit: int,
) -> list[dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    tasks: list[dict] = []
    tag_token = f"[{tag.strip().lower()}]"
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        st, data = mail.search(None, "ALL")
        if st == "OK" and data and data[0]:
            ids = data[0].split()
            selected = ids[-limit:] if limit > 0 else ids
            for num in reversed(selected):
                fst, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if fst != "OK" or not msg_data:
                    continue
                raw_header = b""
                for entry in msg_data:
                    if isinstance(entry, tuple) and entry[1]:
                        raw_header = entry[1]
                        break
                msg = email.message_from_bytes(raw_header)
                subj = decode_mime_header(msg.get("Subject"))
                if tag_token in subj.lower():
                    tasks.append(
                        {
                            "id": num.decode("utf-8", errors="ignore"),
                            "tag": tag.upper(),
                            "subject": subj,
                            "from": decode_mime_header(msg.get("From")),
                            "date": decode_mime_header(msg.get("Date")),
                        }
                    )
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return tasks


def main() -> None:
    parser = argparse.ArgumentParser(description="Using Gmail as Utility Note & Task Queue (Chapter 15)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_note = sub.add_parser("note", help="Catat utilitas/snippet dan opsional kirim ke email sendiri")
    p_note.add_argument("--tag", default="NOTE", help="Tag utilitas (misal: NOTE, TODO, LOG)")
    p_note.add_argument("--title", required=True, help="Judul catatan")
    p_note.add_argument("--content", required=True, help="Isi catatan/snippet")
    p_note.add_argument("--send-self", action="store_true", help="Kirim juga ke alamat GMAIL_USER")
    p_note.add_argument(
        "--store-file",
        default=str(Path.home() / "gmail_desktop_integration" / "gmail_notes_store.json"),
    )

    p_tasks = sub.add_parser("tasks", help="Ekstrak pesan bertag tertentu sebagai antrean tugas/perintah")
    p_tasks.add_argument("--mailbox", default="INBOX")
    p_tasks.add_argument("--tag", default="CMD", help="Tag pada subjek (misal: CMD, TODO, ALERT)")
    p_tasks.add_argument("--limit", type=int, default=30)
    p_tasks.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "gmail_tasks_queue.json"),
    )

    args = parser.parse_args()
    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if args.cmd == "note":
        entry = {
            "created_at_utc": now_utc,
            "tag": args.tag.upper(),
            "title": args.title,
            "content": args.content,
            "sent_to_self": bool(args.send_self),
            "account": email_user,
        }
        if args.send_self:
            send_self_note(
                email_user=email_user,
                app_password=app_password,
                tag=args.tag,
                title=args.title,
                content=args.content,
            )
        store = save_note_entry(Path(args.store_file), entry)
        print(f"[{now_utc}] Catatan [{args.tag.upper()}] '{args.title}' disimpan (total: {len(store)})")
        print(f"Store file : {args.store_file}")
        if args.send_self:
            print(f"Terkirim ke: {email_user}")
    elif args.cmd == "tasks":
        found = scan_task_messages(
            email_user=email_user,
            app_password=app_password,
            mailbox=args.mailbox,
            tag=args.tag,
            limit=args.limit,
        )
        payload = {
            "scanned_at_utc": now_utc,
            "mailbox": args.mailbox,
            "tag": args.tag.upper(),
            "count": len(found),
            "tasks": found,
        }
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Ditemukan {len(found)} pesan bertag [{args.tag.upper()}] di '{args.mailbox}'")
        for t in found:
            print(f"  [#{t['id']}] {t['subject']} — {t['from']}")
        print(f"Queue file : {out_path}")


if __name__ == "__main__":
    main()
