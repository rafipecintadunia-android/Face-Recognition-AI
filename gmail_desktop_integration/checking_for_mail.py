#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import email
from email.header import decode_header
import imaplib
import json
import os
from pathlib import Path
import time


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


def load_state(state_path: Path) -> dict:
    if state_path.exists():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"seen_ids": []}


def save_state(state_path: Path, seen_ids: list[str]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    trimmed = seen_ids[-500:]
    state_path.write_text(json.dumps({"seen_ids": trimmed}, indent=2), encoding="utf-8")


def check_mailbox_once(
    email_user: str,
    app_password: str,
    mailbox: str,
    unseen_only: bool,
    limit: int,
    seen_set: set[str],
) -> tuple[list[dict], list[dict]]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    fetched: list[dict] = []
    brand_new: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        criteria = "UNSEEN" if unseen_only else "ALL"
        status, data = mail.search(None, criteria)
        if status == "OK" and data and data[0]:
            ids = data[0].split()
            selected = ids[-limit:] if limit > 0 else ids
            for num in reversed(selected):
                msg_id = num.decode("utf-8", errors="ignore")
                st, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
                if st != "OK" or not msg_data:
                    continue
                raw_header = b""
                for entry in msg_data:
                    if isinstance(entry, tuple) and entry[1]:
                        raw_header = entry[1]
                        break
                msg = email.message_from_bytes(raw_header)
                entry_obj = {
                    "id": msg_id,
                    "from": decode_mime_header(msg.get("From")),
                    "subject": decode_mime_header(msg.get("Subject")),
                    "date": decode_mime_header(msg.get("Date")),
                }
                fetched.append(entry_obj)
                if msg_id not in seen_set:
                    brand_new.append(entry_obj)
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return fetched, brand_new


def main() -> None:
    parser = argparse.ArgumentParser(description="Checking for Mail Watcher & Poller (IMAP)")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--unseen", action="store_true", help="Hanya cek pesan UNSEEN")
    parser.add_argument("--watch", action="store_true", help="Pantau pesan baru secara berkala")
    parser.add_argument("--interval", type=int, default=30, help="Jeda detik saat --watch (default: 30)")
    parser.add_argument("--cycles", type=int, default=0, help="Batas siklus --watch (0 = tak terbatas)")
    parser.add_argument(
        "--state-file",
        default=str(Path.home() / "gmail_desktop_integration" / "checked_mail_state.json"),
    )
    parser.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "checked_mail_latest.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    state_path = Path(args.state_file)
    out_path = Path(args.output)
    state_data = load_state(state_path)
    seen_list: list[str] = [str(x) for x in state_data.get("seen_ids", [])]
    seen_set = set(seen_list)

    cycle = 0
    try:
        while True:
            cycle += 1
            now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
            fetched, brand_new = check_mailbox_once(
                email_user=email_user,
                app_password=app_password,
                mailbox=args.mailbox,
                unseen_only=args.unseen,
                limit=args.limit,
                seen_set=seen_set,
            )

            for item in reversed(brand_new):
                mid = item["id"]
                if mid not in seen_set:
                    seen_set.add(mid)
                    seen_list.append(mid)

            save_state(state_path, seen_list)

            payload = {
                "checked_at_utc": now_utc,
                "mailbox": args.mailbox,
                "fetched_count": len(fetched),
                "new_count": len(brand_new),
                "new_messages": brand_new,
                "latest_messages": fetched,
            }
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

            print(f"[{now_utc}] Mailbox '{args.mailbox}': {len(fetched)} dicek, {len(brand_new)} pesan baru")
            for msg in brand_new:
                print(f"  [BARU #{msg['id']}] {msg['subject']} — {msg['from']}")
            if not brand_new and fetched:
                top = fetched[0]
                print(f"  [TERBARU #{top['id']}] {top['subject']} — {top['from']}")

            if not args.watch:
                break
            if args.cycles > 0 and cycle >= args.cycles:
                break
            time.sleep(max(5, args.interval))
    except KeyboardInterrupt:
        print("\nPemantauan mail dihentikan oleh pengguna.")


if __name__ == "__main__":
    main()
