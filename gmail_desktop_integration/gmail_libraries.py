#!/usr/bin/env python3
import argparse
from collections import Counter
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


class GmailClient:
    """Reusable Gmail IMAP/SMTP wrapper for Termux automation scripts."""

    def __init__(
        self,
        email_user: str | None = None,
        app_password: str | None = None,
        imap_host: str = "imap.gmail.com",
        imap_port: int = 993,
        smtp_host: str = "smtp.gmail.com",
        smtp_port: int = 465,
    ) -> None:
        self.email_user = (email_user or os.environ.get("GMAIL_USER", "")).strip()
        self.app_password = (app_password or os.environ.get("GMAIL_APP_PASSWORD", "")).strip()
        if not self.email_user or not self.app_password:
            raise ValueError("GMAIL_USER dan GMAIL_APP_PASSWORD wajib tersedia.")
        self.imap_host = imap_host
        self.imap_port = imap_port
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port

    def _connect_imap(self) -> imaplib.IMAP4_SSL:
        conn = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
        conn.login(self.email_user, self.app_password)
        return conn

    def list_folders(self) -> list[str]:
        conn = self._connect_imap()
        folders: list[str] = []
        try:
            status, data = conn.list()
            if status == "OK" and data:
                for raw in data:
                    if isinstance(raw, bytes):
                        line = raw.decode("utf-8", errors="replace")
                        parts = line.split(' "/" ')
                        name = parts[-1].strip().strip('"') if len(parts) > 1 else line.strip()
                        if name:
                            folders.append(name)
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        return folders

    def search_headers(
        self,
        mailbox: str = "INBOX",
        query: str | None = None,
        unseen_only: bool = False,
        limit: int = 15,
    ) -> list[dict]:
        conn = self._connect_imap()
        items: list[dict] = []
        try:
            status, _ = conn.select(mailbox, readonly=True)
            if status != "OK":
                raise RuntimeError(f"Gagal memilih mailbox '{mailbox}'")

            criteria: list[str] = []
            if unseen_only:
                criteria.append("UNSEEN")
            if query:
                clean_q = query.replace('"', "")
                criteria.extend(["OR", "SUBJECT", f'"{clean_q}"', "FROM", f'"{clean_q}"'])

            status, data = conn.search(None, *(criteria or ["ALL"]))
            if status == "OK" and data and data[0]:
                ids = data[0].split()
                selected = ids[-limit:] if limit > 0 else ids
                for num in reversed(selected):
                    st, msg_data = conn.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM TO SUBJECT DATE)])")
                    if st != "OK" or not msg_data:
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
                            "from": decode_mime_header(msg.get("From")),
                            "to": decode_mime_header(msg.get("To")),
                            "subject": decode_mime_header(msg.get("Subject")),
                            "date": decode_mime_header(msg.get("Date")),
                        }
                    )
        finally:
            try:
                conn.logout()
            except Exception:
                pass
        return items

    def send_mail(self, to_addr: str, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["From"] = self.email_user
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)

        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(self.smtp_host, self.smtp_port, context=context) as server:
            server.login(self.email_user, self.app_password)
            server.send_message(msg)


def main() -> None:
    parser = argparse.ArgumentParser(description="Gmail Libraries CLI & Reusable Wrapper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_folders = sub.add_parser("folders", help="Tampilkan daftar folder IMAP")

    p_search = sub.add_parser("search", help="Cari pesan berdasarkan kata kunci")
    p_search.add_argument("--mailbox", default="INBOX")
    p_search.add_argument("--query", default=None)
    p_search.add_argument("--unseen", action="store_true")
    p_search.add_argument("--limit", type=int, default=10)
    p_search.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "library_search.json"),
    )

    p_summary = sub.add_parser("summary", help="Ringkasan pengirim terbanyak dari mailbox")
    p_summary.add_argument("--mailbox", default="INBOX")
    p_summary.add_argument("--limit", type=int, default=20)

    p_send = sub.add_parser("send", help="Kirim email menggunakan GmailClient")
    p_send.add_argument("--to", required=True)
    p_send.add_argument("--subject", required=True)
    p_send.add_argument("--body", required=True)

    args = parser.parse_args()
    client = GmailClient()

    if args.cmd == "folders":
        folders = client.list_folders()
        print(f"Folder ({len(folders)}):")
        for f in folders:
            print(f"  - {f}")
    elif args.cmd == "search":
        results = client.search_headers(
            mailbox=args.mailbox,
            query=args.query,
            unseen_only=args.unseen,
            limit=args.limit,
        )
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Tersimpan {len(results)} hasil ke {out_path}")
        for r in results:
            print(f"  [{r['id']}] {r['subject']} — {r['from']}")
    elif args.cmd == "summary":
        items = client.search_headers(mailbox=args.mailbox, limit=args.limit)
        counts = Counter(it["from"] for it in items if it.get("from"))
        print(f"Ringkasan {len(items)} pesan terbaru di '{args.mailbox}':")
        for sender, cnt in counts.most_common(5):
            print(f"  - {sender}: {cnt} pesan")
    elif args.cmd == "send":
        client.send_mail(to_addr=args.to, subject=args.subject, body=args.body)
        print(f"Email terkirim ke {args.to}")


if __name__ == "__main__":
    main()
