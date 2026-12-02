#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import email
from email.header import decode_header
import imaplib
import json
import mailbox
import os
from pathlib import Path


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


def extract_plain_preview(msg: email.message.Message, max_chars: int = 400) -> str:
    texts: list[str] = []
    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        texts.append(payload.decode(charset, errors="replace"))
                    except LookupError:
                        texts.append(payload.decode("utf-8", errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            try:
                texts.append(payload.decode(charset, errors="replace"))
            except LookupError:
                texts.append(payload.decode("utf-8", errors="replace"))

    joined = "\n".join(t.strip() for t in texts if t.strip()).strip()
    if len(joined) > max_chars:
        return joined[:max_chars].rstrip() + "..."
    return joined


def export_mailbox(
    email_user: str,
    app_password: str,
    mailbox_name: str,
    limit: int,
    query: str | None,
    mbox_path: Path,
    json_path: Path,
) -> dict:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    records: list[dict] = []
    raw_messages: list[tuple[str, bytes]] = []

    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox_name, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox_name}'")

        if query:
            clean_q = query.replace('"', "")
            st, data = mail.search(None, "OR", "SUBJECT", f'"{clean_q}"', "FROM", f'"{clean_q}"')
        else:
            st, data = mail.search(None, "ALL")

        if st == "OK" and data and data[0]:
            ids = data[0].split()
            selected = ids[-limit:] if limit > 0 else ids
            for num in reversed(selected):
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
                mid_str = num.decode("utf-8", errors="ignore")
                raw_messages.append((mid_str, raw_bytes))
                parsed = email.message_from_bytes(raw_bytes)
                records.append(
                    {
                        "id": mid_str,
                        "from": decode_mime_header(parsed.get("From")),
                        "to": decode_mime_header(parsed.get("To")),
                        "subject": decode_mime_header(parsed.get("Subject")) or "(Tanpa Subjek)",
                        "date": decode_mime_header(parsed.get("Date")),
                        "body_preview": extract_plain_preview(parsed),
                        "size_bytes": len(raw_bytes),
                    }
                )
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    mbox_path.parent.mkdir(parents=True, exist_ok=True)
    if mbox_path.exists():
        mbox_path.unlink()

    mbox_obj = mailbox.mbox(str(mbox_path))
    try:
        mbox_obj.lock()
        for _, raw_bytes in raw_messages:
            mbox_obj.add(mailbox.mboxMessage(raw_bytes))
        mbox_obj.flush()
    finally:
        try:
            mbox_obj.unlock()
        except Exception:
            pass
        mbox_obj.close()

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    summary = {
        "exported_at_utc": now_utc,
        "account": email_user,
        "mailbox": mailbox_name,
        "query": query,
        "exported_count": len(records),
        "mbox_file": str(mbox_path),
        "messages": records,
    }

    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Exporting Your Mail to MBOX & JSON (Chapter 14)")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--limit", type=int, default=15)
    parser.add_argument("--query", default=None, help="Filter kata kunci pada SUBJECT atau FROM")
    parser.add_argument(
        "--mbox-out",
        default=str(Path.home() / "gmail_desktop_integration" / "exported_mail.mbox"),
    )
    parser.add_argument(
        "--json-out",
        default=str(Path.home() / "gmail_desktop_integration" / "exported_mail.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    summary = export_mailbox(
        email_user=email_user,
        app_password=app_password,
        mailbox_name=args.mailbox,
        limit=args.limit,
        query=args.query,
        mbox_path=Path(args.mbox_out),
        json_path=Path(args.json_out),
    )

    print(f"Diekspor {summary['exported_count']} pesan dari '{summary['mailbox']}'")
    print(f"MBOX : {summary['mbox_file']}")
    print(f"JSON : {args.json_out}")


if __name__ == "__main__":
    main()
