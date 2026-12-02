#!/usr/bin/env python3
import argparse
from collections import Counter
import email
from email.header import decode_header
from email.message import EmailMessage
from email.utils import getaddresses
import hashlib
import imaplib
import json
import mailbox
import os
from pathlib import Path
import re
import smtplib
import ssl


GMAIL_DOMAINS = {"gmail.com", "googlemail.com"}

MODULES_CATALOG = [
    ("ch02", "Integrating Existing Mail", "integrate_existing_mail.py", "run_integrate_mail.sh"),
    ("ch03", "Gmail Power Tips", "gmail_power_tips.py", "run_power_tips.sh"),
    ("inside", "Getting Inside Gmail", "getting_inside_gmail.py", "run_getting_inside.sh"),
    ("ch04", "Skinning Gmail", "skinning_gmail.py", "run_skinning_gmail.sh"),
    ("ch05", "How Gmail Works", "how_gmail_works.py", "run_how_gmail_works.sh"),
    ("ch06", "Gmail and Greasemonkey", "gmail_greasemonkey.py", "run_greasemonkey.sh"),
    ("ch07", "Gmail Libraries", "gmail_libraries.py", "run_gmail_libraries.sh"),
    ("ch08", "Checking for Mail", "checking_for_mail.py", "run_checking_mail.sh"),
    ("ch09", "Reading Mail", "reading_mail.py", "run_reading_mail.sh"),
    ("ch10", "Sending Mail", "sending_mail.py", "run_sending_mail.sh"),
    ("ch11", "Dealing with Labels", "dealing_with_labels.py", "run_dealing_labels.sh"),
    ("ch12", "Addressing Addresses", "addressing_addresses.py", "run_addressing.sh"),
    ("ch13", "HTML-Only Gmail API", "html_only_api.py", "run_html_api.sh"),
    ("ch14", "Exporting Your Mail", "exporting_mail.py", "run_exporting_mail.sh"),
    ("ch15", "Using Gmail Utility & Queue", "using_gmail_to.py", "run_using_gmail.sh"),
    ("ch16", "Using GmailFS", "using_gmailfs.py", "run_gmailfs.sh"),
    ("appendix", "Long Code Listings", "long_code_listings.py", "run_code_listings.sh"),
    ("index", "Hacking Gmail Index", "gmail_index.py", "run_gmail_index.sh"),
]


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


def normalize_gmail_address(addr: str) -> dict:
    raw = (addr or "").strip().lower()
    if "@" not in raw:
        return {"raw": addr.strip(), "valid": False, "plus_tag": None, "domain": "", "canonical": raw}
    local_part, domain = raw.rsplit("@", 1)
    plus_tag = None
    base_local = local_part
    if "+" in local_part:
        base_local, plus_tag = local_part.split("+", 1)
    if domain in GMAIL_DOMAINS:
        canonical = f"{base_local.replace('.', '')}@gmail.com"
    else:
        canonical = f"{base_local}@{domain}"
    return {
        "raw": addr.strip(),
        "valid": True,
        "plus_tag": plus_tag,
        "domain": domain,
        "canonical": canonical,
    }


def cmd_status(base_dir: Path) -> None:
    py_files = sorted(base_dir.glob("*.py"))
    sh_files = sorted(base_dir.glob("*.sh"))
    print(f"Direktori : {base_dir}")
    print(f"Total .py : {len(py_files)} | Total .sh : {len(sh_files)}")
    print("Daftar modul terintegrasi:")
    for key, title, py_name, sh_name in MODULES_CATALOG:
        py_ok = (base_dir / py_name).is_file()
        sh_ok = (base_dir / sh_name).is_file()
        print(f"  [{key:8s}] {title:28s} | py={py_ok} sh={sh_ok}")


def cmd_address(addr: str, tags: list[str]) -> None:
    norm = normalize_gmail_address(addr)
    print(f"Raw       : {norm['raw']}")
    print(f"Canonical : {norm['canonical']}")
    print(f"Tag       : {norm['plus_tag']}")
    if "@" in addr.strip():
        local_part, domain = addr.strip().lower().rsplit("@", 1)
        root = local_part.split("+", 1)[0]
        aliases = [f"{root}+{re.sub(r'[^a-z0-9_-]+', '', t.lower())}@{domain}" for t in tags if t.strip()]
        print("Aliases   :", ", ".join(aliases))


def cmd_export(email_user: str, app_password: str, mailbox_name: str, limit: int, out_dir: Path) -> None:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    raw_items: list[bytes] = []
    meta_items: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox_name, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox_name}'")
        st, data = mail.search(None, "ALL")
        if st == "OK" and data and data[0]:
            ids = data[0].split()
            selected = list(reversed(ids[-limit:] if limit > 0 else ids))
            for num in selected:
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
                raw_items.append(raw_bytes)
                parsed = email.message_from_bytes(raw_bytes)
                addrs = [a for _, a in getaddresses([decode_mime_header(parsed.get("From"))]) if a]
                meta_items.append(
                    {
                        "id": num.decode("utf-8", errors="ignore"),
                        "from": decode_mime_header(parsed.get("From")),
                        "canonical_from": normalize_gmail_address(addrs[0])["canonical"] if addrs else "",
                        "subject": decode_mime_header(parsed.get("Subject")) or "(Tanpa Subjek)",
                        "date": decode_mime_header(parsed.get("Date")),
                    }
                )
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    out_dir.mkdir(parents=True, exist_ok=True)
    mbox_file = out_dir / "suite_export.mbox"
    if mbox_file.exists():
        mbox_file.unlink()
    mbox_obj = mailbox.mbox(str(mbox_file))
    try:
        mbox_obj.lock()
        for rb in raw_items:
            mbox_obj.add(mailbox.mboxMessage(rb))
        mbox_obj.flush()
    finally:
        try:
            mbox_obj.unlock()
        except Exception:
            pass
        mbox_obj.close()

    json_file = out_dir / "suite_export.json"
    json_file.write_text(
        json.dumps({"mailbox": mailbox_name, "count": len(meta_items), "messages": meta_items}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Diekspor {len(meta_items)} pesan ke '{out_dir}':")
    print(f"  - MBOX : {mbox_file}")
    print(f"  - JSON : {json_file}")


def load_exported_messages(json_file: Path) -> list[dict]:
    if not json_file.is_file():
        raise FileNotFoundError(f"Berkas ekspor tidak ditemukan: {json_file}")
    payload = json.loads(json_file.read_text(encoding="utf-8"))
    msgs = payload.get("messages", []) if isinstance(payload, dict) else []
    return [m for m in msgs if isinstance(m, dict)]


def cmd_summary(json_file: Path) -> None:
    msgs = load_exported_messages(json_file)
    senders = Counter(m.get("canonical_from") or m.get("from") or "(unknown)" for m in msgs)
    print(f"File ekspor  : {json_file}")
    print(f"Total pesan  : {len(msgs)}")
    print("Top pengirim :")
    for sender, cnt in senders.most_common(5):
        print(f"  - {sender}: {cnt} pesan")


def cmd_filter(json_file: Path, sender_q: str, subject_q: str, limit: int) -> None:
    msgs = load_exported_messages(json_file)
    sq = (sender_q or "").strip().lower()
    tq = (subject_q or "").strip().lower()
    matched: list[dict] = []
    for m in msgs:
        f_val = f"{m.get('from', '')} {m.get('canonical_from', '')}".lower()
        s_val = str(m.get("subject", "")).lower()
        if sq and sq not in f_val:
            continue
        if tq and tq not in s_val:
            continue
        matched.append(m)
        if limit > 0 and len(matched) >= limit:
            break
    print(f"Ditemukan {len(matched)} pesan cocok:")
    for m in matched:
        print(f"  [#{m.get('id', '?')}] {m.get('subject', '')} | dari: {m.get('from', '')}")


def cmd_send(email_user: str, app_password: str, to_addr: str, subject: str, body: str, send: bool) -> None:
    if not send:
        print("[DRY-RUN] Pesan belum dikirim (tambahkan --send untuk mengirim):")
        print(f"  From    : {email_user}")
        print(f"  To      : {to_addr}")
        print(f"  Subject : {subject}")
        print(f"  Body    : {body}")
        return

    msg = EmailMessage()
    msg["From"] = email_user
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(email_user, app_password)
        server.send_message(msg)
    print(f"Berhasil dikirim ke {to_addr} dengan subjek '{subject}'.")


def cmd_audit(base_dir: Path) -> None:
    sensitive_ext = {".json", ".mbox", ".html"}
    root_hits = [p.name for p in sorted(base_dir.iterdir()) if p.is_file() and p.suffix in sensitive_ext]
    out_dir = base_dir / "outputs"
    out_count = len(list(out_dir.glob("*"))) if out_dir.is_dir() else 0
    print(f"Audit direktori : {base_dir}")
    print(f"Output tersimpan: {out_count} berkas di {out_dir}")
    print(f"Sisa .json/.mbox/.html di root: {root_hits if root_hits else 'Bersih (0)'}")


def cmd_bundle(base_dir: Path, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    py_files = sorted(base_dir.glob("*.py"))
    bundle_path = out_dir / "all_modules_bundle.md"
    lines_out: list[str] = ["# Hacking Gmail Unified Module Bundle", ""]
    total_lines = 0
    for pf in py_files:
        text = pf.read_text(encoding="utf-8", errors="replace")
        lc = len(text.splitlines())
        total_lines += lc
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        lines_out.append(f"## `{pf.name}` ({lc} lines, sha256: `{digest}`)")
        lines_out.append("")
        lines_out.append("```python")
        lines_out.append(text.rstrip())
        lines_out.append("```")
        lines_out.append("")
    bundle_path.write_text("\n".join(lines_out), encoding="utf-8")
    print(f"Bundle dibuat: {bundle_path} ({len(py_files)} file .py, {total_lines} baris)")


def cmd_search(base_dir: Path, term: str) -> None:
    needle = term.strip().lower()
    hits = 0
    for pf in sorted(base_dir.glob("*.py")):
        for idx, line in enumerate(pf.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            if needle in line.lower():
                print(f"  {pf.name}:{idx} -> {line.strip()[:120]}")
                hits += 1
                if hits >= 25:
                    print("  (dibatasi 25 hasil)")
                    return
    print(f"Total kecocokan '{term}': {hits}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Hacking Gmail Single-File Unified CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    default_dir = Path.home() / "gmail_desktop_integration"
    default_out = default_dir / "outputs"
    default_json = default_out / "suite_export.json"

    p_st = sub.add_parser("status", help="Lihat status seluruh modul")
    p_st.add_argument("--dir", default=str(default_dir))

    p_ad = sub.add_parser("address", help="Normalisasi alamat & buat alias +tag")
    p_ad.add_argument("--address", required=True)
    p_ad.add_argument("--tags", nargs="+", default=["github", "termux", "backup"])

    p_ex = sub.add_parser("export", help="Ekspor pesan IMAP ke MBOX & JSON di folder outputs/")
    p_ex.add_argument("--mailbox", default="INBOX")
    p_ex.add_argument("--limit", type=int, default=10)
    p_ex.add_argument("--dir", default=str(default_dir))
    p_ex.add_argument("--out-dir", default=str(default_out))

    p_sm = sub.add_parser("summary", help="Ringkasan statistik dari berkas JSON hasil ekspor")
    p_sm.add_argument("--file", default=str(default_json))

    p_fl = sub.add_parser("filter", help="Saring pesan pada JSON hasil ekspor berdasarkan pengirim/subjek")
    p_fl.add_argument("--file", default=str(default_json))
    p_fl.add_argument("--from", dest="sender_q", default="")
    p_fl.add_argument("--subject", dest="subject_q", default="")
    p_fl.add_argument("--limit", type=int, default=15)

    p_sd = sub.add_parser("send", help="Kirim email singkat via SMTP SSL (default dry-run)")
    p_sd.add_argument("--to", required=True)
    p_sd.add_argument("--subject", required=True)
    p_sd.add_argument("--body", required=True)
    p_sd.add_argument("--send", action="store_true", help="Kirim sungguhan (tanpa ini = dry-run)")

    p_au = sub.add_parser("audit", help="Periksa kebersihan direktori skrip & berkas keluaran")
    p_au.add_argument("--dir", default=str(default_dir))

    p_bu = sub.add_parser("bundle", help="Satukan seluruh skrip .py menjadi satu berkas Markdown")
    p_bu.add_argument("--dir", default=str(default_dir))
    p_bu.add_argument("--out-dir", default=str(default_out))

    p_se = sub.add_parser("search", help="Cari kata kunci di seluruh skrip .py")
    p_se.add_argument("--term", required=True)
    p_se.add_argument("--dir", default=str(default_dir))

    args = parser.parse_args()
    base_dir = Path(getattr(args, "dir", default_dir))

    if args.cmd == "status":
        cmd_status(base_dir)
    elif args.cmd == "address":
        cmd_address(args.address, args.tags)
    elif args.cmd == "export":
        user = os.environ.get("GMAIL_USER", "").strip()
        pwd = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
        if not user or not pwd:
            raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")
        cmd_export(user, pwd, args.mailbox, args.limit, Path(args.out_dir))
    elif args.cmd == "summary":
        cmd_summary(Path(args.file))
    elif args.cmd == "filter":
        cmd_filter(Path(args.file), args.sender_q, args.subject_q, args.limit)
    elif args.cmd == "send":
        user = os.environ.get("GMAIL_USER", "").strip()
        pwd = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
        if not user or not pwd:
            raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")
        cmd_send(user, pwd, args.to, args.subject, args.body, args.send)
    elif args.cmd == "audit":
        cmd_audit(base_dir)
    elif args.cmd == "bundle":
        cmd_bundle(base_dir, Path(args.out_dir))
    elif args.cmd == "search":
        cmd_search(base_dir, args.term)


if __name__ == "__main__":
    main()
