#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
from email.utils import getaddresses
import hashlib
import imaplib
import json
import mailbox
import os
from pathlib import Path
import re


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
    elif args.cmd == "bundle":
        cmd_bundle(base_dir, Path(args.out_dir))
    elif args.cmd == "search":
        cmd_search(base_dir, args.term)


if __name__ == "__main__":
    main()
