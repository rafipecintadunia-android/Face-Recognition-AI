#!/usr/bin/env python3
import argparse
import imaplib
import os
import shutil
import subprocess
import time


def send_notification(title: str, message: str) -> None:
    try:
        if shutil.which("termux-notification"):
            subprocess.run(["termux-notification", "-t", title, "-c", message], check=False)
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", title, message], check=False)
        else:
            print(f"[{title}] {message}")
    except Exception as exc:
        print(f"[{title}] {message} (notif gagal: {exc})")


def check_unread(email_user: str, app_password: str) -> int:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        mail.select("INBOX")
        status, data = mail.search(None, "UNSEEN")
        if status != "OK" or not data or not data[0]:
            return 0
        return len(data[0].split())
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Gmail Desktop Integration Notifier")
    parser.add_argument("--interval", type=int, default=60, help="Interval pengecekan dalam detik")
    parser.add_argument("--once", action="store_true", help="Jalankan satu kali lalu keluar")
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    last_count = None
    while True:
        try:
            unread = check_unread(email_user, app_password)
            if last_count is None:
                if unread > 0:
                    send_notification("Gmail", f"Anda memiliki {unread} email belum dibaca.")
            elif unread > last_count:
                diff = unread - last_count
                send_notification("Gmail Baru", f"{diff} email baru masuk (Total belum dibaca: {unread}).")
            last_count = unread
        except Exception as exc:
            print(f"[Error] Gagal memeriksa Gmail: {exc}")

        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
