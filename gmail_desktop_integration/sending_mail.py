#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
from email.message import EmailMessage
import json
import mimetypes
import os
from pathlib import Path
import smtplib
import ssl


def build_message(
    sender: str,
    to_list: list[str],
    subject: str,
    body: str,
    cc_list: list[str],
    bcc_list: list[str],
    in_reply_to: str | None,
    references: str | None,
    attachments: list[Path],
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = ", ".join(to_list)
    if cc_list:
        msg["Cc"] = ", ".join(cc_list)
    if bcc_list:
        msg["Bcc"] = ", ".join(bcc_list)
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references
    msg.set_content(body)

    for att_path in attachments:
        if not att_path.is_file():
            raise FileNotFoundError(f"Lampiran tidak ditemukan: {att_path}")
        ctype, _ = mimetypes.guess_type(str(att_path))
        if ctype:
            maintype, subtype = ctype.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"
        msg.add_attachment(
            att_path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=att_path.name,
        )
    return msg


def append_log(log_path: Path, record: dict) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    history: list[dict] = []
    if log_path.exists():
        try:
            loaded = json.loads(log_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                history = loaded
        except Exception:
            history = []
    history.append(record)
    log_path.write_text(json.dumps(history[-200:], indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sending Mail CLI & SMTP Sender (Chapter 10)")
    parser.add_argument("--to", nargs="+", required=True, help="Alamat email tujuan (bisa lebih dari satu)")
    parser.add_argument("--cc", nargs="*", default=[], help="Alamat email Cc")
    parser.add_argument("--bcc", nargs="*", default=[], help="Alamat email Bcc")
    parser.add_argument("--subject", required=True, help="Subjek email")
    parser.add_argument("--body", default=None, help="Isi teks email")
    parser.add_argument("--body-file", default=None, help="Baca isi teks email dari file")
    parser.add_argument("--attach", nargs="*", default=[], help="Path file lampiran")
    parser.add_argument("--in-reply-to", default=None, help="Header Message-ID yang dibalas")
    parser.add_argument("--references", default=None, help="Header References thread")
    parser.add_argument("--send", action="store_true", help="Kirim sungguhan lewat SMTP SSL (tanpa ini = dry-run)")
    parser.add_argument(
        "--log-file",
        default=str(Path.home() / "gmail_desktop_integration" / "sent_mail_log.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    if args.body_file:
        body_text = Path(args.body_file).read_text(encoding="utf-8")
    elif args.body is not None:
        body_text = args.body
    else:
        raise SystemExit("Berikan --body atau --body-file.")

    attachment_paths = [Path(p) for p in args.attach]
    msg = build_message(
        sender=email_user,
        to_list=args.to,
        subject=args.subject,
        body=body_text,
        cc_list=args.cc,
        bcc_list=args.bcc,
        in_reply_to=args.in_reply_to,
        references=args.references,
        attachments=attachment_paths,
    )

    recipients = list(dict.fromkeys(args.to + args.cc + args.bcc))
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if not args.send:
        print("=== DRY-RUN MODE (Belum terkirim, gunakan --send untuk mengirim) ===")
        print(f"From       : {email_user}")
        print(f"To         : {', '.join(args.to)}")
        if args.cc:
            print(f"Cc         : {', '.join(args.cc)}")
        if args.bcc:
            print(f"Bcc        : {', '.join(args.bcc)}")
        print(f"Subject    : {args.subject}")
        print(f"Attachments: {[str(p) for p in attachment_paths]}")
        print("-" * 50)
        print(body_text)
        print("-" * 50)
        return

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(email_user, app_password)
        server.send_message(msg, from_addr=email_user, to_addrs=recipients)

    record = {
        "sent_at_utc": now_utc,
        "from": email_user,
        "to": args.to,
        "cc": args.cc,
        "bcc": args.bcc,
        "subject": args.subject,
        "attachments": [p.name for p in attachment_paths],
        "body_preview": body_text[:300],
    }
    append_log(Path(args.log_file), record)
    print(f"[{now_utc}] Email berhasil dikirim ke {', '.join(recipients)} | Log: {args.log_file}")


if __name__ == "__main__":
    main()
