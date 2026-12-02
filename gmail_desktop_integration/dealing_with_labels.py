#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import imaplib
import json
import os
from pathlib import Path
import re


def parse_mailbox_line(raw_line: bytes) -> tuple[str, list[str]]:
    text = raw_line.decode("utf-8", errors="replace")
    flags_match = re.search(r"\(([^)]*)\)", text)
    flags = flags_match.group(1).split() if flags_match else []
    quoted = re.findall(r'"([^"]*)"', text)
    if quoted:
        name = quoted[-1]
    else:
        parts = text.split()
        name = parts[-1] if parts else text
    return name, flags


def quote_mailbox(name: str) -> str:
    escaped = name.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def list_labels(email_user: str, app_password: str) -> list[dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    labels: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, data = mail.list()
        if status == "OK" and data:
            for raw in data:
                if not isinstance(raw, bytes):
                    continue
                name, flags = parse_mailbox_line(raw)
                if not name:
                    continue
                total = None
                unseen = None
                try:
                    st, cnt_data = mail.status(quote_mailbox(name), "(MESSAGES UNSEEN)")
                    if st == "OK" and cnt_data and cnt_data[0]:
                        info = cnt_data[0].decode("utf-8", errors="replace")
                        m_tot = re.search(r"MESSAGES\s+(\d+)", info)
                        m_uns = re.search(r"UNSEEN\s+(\d+)", info)
                        total = int(m_tot.group(1)) if m_tot else None
                        unseen = int(m_uns.group(1)) if m_uns else None
                except Exception:
                    pass
                labels.append(
                    {
                        "name": name,
                        "flags": flags,
                        "messages": total,
                        "unseen": unseen,
                    }
                )
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return labels


def apply_label_action(
    email_user: str,
    app_password: str,
    source_mailbox: str,
    target_label: str,
    msg_ids: list[str],
    move: bool,
    dry_run: bool,
) -> dict:
    clean_ids = [mid.strip() for mid in msg_ids if mid.strip()]
    if not clean_ids:
        raise ValueError("Berikan minimal satu ID pesan.")

    action_name = "move" if move else "copy"
    if dry_run:
        return {
            "dry_run": True,
            "action": action_name,
            "from_mailbox": source_mailbox,
            "target_label": target_label,
            "message_ids": clean_ids,
        }

    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(quote_mailbox(source_mailbox), readonly=False)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox sumber '{source_mailbox}'")

        seq_set = ",".join(clean_ids)
        st, _ = mail.copy(seq_set, quote_mailbox(target_label))
        if st != "OK":
            raise RuntimeError(f"Gagal menyalin pesan {seq_set} ke label '{target_label}'")

        if move:
            st_store, _ = mail.store(seq_set, "+FLAGS", "(\\Deleted)")
            if st_store != "OK":
                raise RuntimeError(f"Gagal menandai pesan {seq_set} untuk dihapus dari '{source_mailbox}'")
            mail.expunge()
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return {
        "dry_run": False,
        "action": action_name,
        "from_mailbox": source_mailbox,
        "target_label": target_label,
        "message_ids": clean_ids,
    }


def append_audit(audit_path: Path, entry: dict) -> None:
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    items: list[dict] = []
    if audit_path.exists():
        try:
            loaded = json.loads(audit_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
        except Exception:
            items = []
    items.append(entry)
    audit_path.write_text(json.dumps(items[-200:], indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Dealing with Labels CLI (Gmail IMAP)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="Tampilkan daftar label/mailbox IMAP")
    p_list.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "labels_summary.json"),
    )

    p_label = sub.add_parser("apply", help="Salin atau pindahkan pesan ke label tujuan")
    p_label.add_argument("--ids", nargs="+", required=True, help="ID pesan (misal: 515 516)")
    p_label.add_argument("--to-label", required=True, help="Nama label/mailbox tujuan")
    p_label.add_argument("--from-mailbox", default="INBOX", help="Mailbox asal (default: INBOX)")
    p_label.add_argument("--move", action="store_true", help="Pindahkan (hapus dari mailbox asal setelah copy)")
    p_label.add_argument("--execute", action="store_true", help="Eksekusi sungguhan (tanpa ini = dry-run)")
    p_label.add_argument(
        "--audit-file",
        default=str(Path.home() / "gmail_desktop_integration" / "labels_audit_log.json"),
    )

    args = parser.parse_args()
    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    if args.cmd == "list":
        labels = list_labels(email_user, app_password)
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(labels, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Terdeteksi {len(labels)} label/mailbox:")
        for lb in labels:
            print(f"  - {lb['name']}: {lb['messages']} pesan (unseen: {lb['unseen']})")
        print(f"Tersimpan di: {out_path}")
    elif args.cmd == "apply":
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        res = apply_label_action(
            email_user=email_user,
            app_password=app_password,
            source_mailbox=args.from_mailbox,
            target_label=args.to_label,
            msg_ids=args.ids,
            move=args.move,
            dry_run=not args.execute,
        )
        res["timestamp_utc"] = now_utc
        if args.execute:
            append_audit(Path(args.audit_file), res)
            print(f"[{now_utc}] Berhasil {res['action']} ID {res['message_ids']} -> '{res['target_label']}'")
        else:
            print(f"[DRY-RUN] Rencana {res['action']} ID {res['message_ids']} dari '{res['from_mailbox']}' -> '{res['target_label']}'")


if __name__ == "__main__":
    main()
