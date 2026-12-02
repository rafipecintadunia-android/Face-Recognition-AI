#!/usr/bin/env python3
"""
Gmail Desktop Integration - Notifier & Mailto Helper (Termux / Linux Desktop)
Menggunakan App Password Gmail (bukan password utama) via IMAP SSL.
"""
import argparse
import imaplib
import os
import subprocess
import time
import urllib.parse


def send_notification(title: str, message: str) -> None:
    # Coba notifikasi Termux jika tersedia, fallback ke notify-send (desktop/VNC)
    if subprocess.call(["command", "-v", "termux-notification"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        subprocess.run(["termux-notification", "-t", title, "-c", message], check=False)
    elif subprocess.call(["command", "-v", "notify-send"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        subprocess.run(["notify-send", title, message], check=False)
    else:
        print(f"[{title}] {message}")


def check_unread_count(email_user: str, app_password: str) -> int:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        mail.select("INBOX")
        status, messages = mail.search(None, "UNSEEN")
        if status != "OK" or not messages or not messages[0]:
            return 0
        return len(messages[0].split())
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def parse_mailto(mailto_uri: str) -> dict:
    cleaned = mailto_uri[7:] if mailto_uri.lower().startswith("mailto:") else mailto_uri
    parts = cleaned.split("?", 1)
    to_addr = urllib.parse.unquote(parts[0])
    query = urllib.parse.parse_qs(parts[1]) if len(parts) > 1 else {}
    return {
        "to": to_addr,
        "subject": query.get("subject", [""])[0],
        "body": query.get("body", [""])[0],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Gmail Desktop Integration")
    parser.add_argument("--mailto", help="Parse URI mailto: untuk integrasi desktop/browser")
    parser.add_argument("--interval", type=int, default=60, help="Interval cek email (detik)")
    parser.add_argument("--once", action="store_true", help="Cek sekali saja lalu keluar")
    args = parser.parse_args()

    if args.mailto:
        info = parse_mailto(args.mailto)
        print("Draft Mailto:")
        print(f"  To      : {info['to']}")
        print(f"  Subject : {info['subject']}")
        print(f"  Body    : {info['body']}")
        return

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set env GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    last_count = None
    while True:
        unread = check_unread_count(email_user, app_password)
        if unread != last_count:
            send_notification("Gmail Desktop Integration", f"Pesan belum dibaca (UNSEEN): {unread}")
            last_count = unread
        if args.once:
            break
        time.sleep(max(10, args.interval))


if __name__ == "__main__":
    main()
