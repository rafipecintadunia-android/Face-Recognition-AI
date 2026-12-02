#!/usr/bin/env python3
import argparse
from collections import Counter
import email
from email.header import decode_header
from email.utils import getaddresses
import imaplib
import json
import os
from pathlib import Path


GMAIL_DOMAINS = {"gmail.com", "googlemail.com"}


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


def normalize_address(addr: str) -> dict:
    raw = (addr or "").strip().lower()
    if "@" not in raw:
        return {
            "raw": addr.strip(),
            "valid": False,
            "local_raw": raw,
            "plus_tag": None,
            "domain": "",
            "canonical": raw,
        }
    local_part, domain = raw.rsplit("@", 1)
    plus_tag = None
    base_local = local_part
    if "+" in local_part:
        base_local, plus_tag = local_part.split("+", 1)

    if domain in GMAIL_DOMAINS:
        clean_local = base_local.replace(".", "")
        clean_domain = "gmail.com"
        canonical = f"{clean_local}@{clean_domain}"
    else:
        canonical = f"{base_local}@{domain}"

    return {
        "raw": addr.strip(),
        "valid": True,
        "local_raw": local_part,
        "plus_tag": plus_tag,
        "domain": domain,
        "canonical": canonical,
    }


def make_plus_aliases(base_email: str, tags: list[str]) -> list[str]:
    clean_base = base_email.strip().lower()
    if "@" not in clean_base:
        raise ValueError(f"Alamat tidak valid: {base_email}")
    local_part, domain = clean_base.rsplit("@", 1)
    root_local = local_part.split("+", 1)[0]
    aliases: list[str] = []
    for t in tags:
        clean_tag = "".join(ch for ch in t.strip().lower() if ch.isalnum() or ch in "-_")
        if clean_tag:
            aliases.append(f"{root_local}+{clean_tag}@{domain}")
    return aliases


def scan_addresses(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
) -> dict:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    sender_counts: Counter[str] = Counter()
    domain_counts: Counter[str] = Counter()
    tag_counts: Counter[str] = Counter()
    unique_contacts: dict[str, dict] = {}
    scanned_messages = 0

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
                fst, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM TO CC)])")
                if fst != "OK" or not msg_data:
                    continue
                raw_header = b""
                for entry in msg_data:
                    if isinstance(entry, tuple) and entry[1]:
                        raw_header = entry[1]
                        break
                msg = email.message_from_bytes(raw_header)
                scanned_messages += 1

                from_val = decode_mime_header(msg.get("From"))
                to_val = decode_mime_header(msg.get("To"))
                cc_val = decode_mime_header(msg.get("Cc"))

                for idx, header_val in enumerate([from_val, to_val, cc_val]):
                    for disp_name, addr in getaddresses([header_val]):
                        info = normalize_address(addr)
                        if not info["valid"]:
                            continue
                        canon = info["canonical"]
                        if info["domain"]:
                            domain_counts[info["domain"]] += 1
                        if info["plus_tag"]:
                            tag_counts[info["plus_tag"]] += 1
                        if idx == 0:
                            sender_counts[canon] += 1
                        if canon not in unique_contacts:
                            unique_contacts[canon] = {
                                "canonical": canon,
                                "display_name": decode_mime_header(disp_name),
                                "domain": info["domain"],
                                "seen_tags": [],
                            }
                        if info["plus_tag"] and info["plus_tag"] not in unique_contacts[canon]["seen_tags"]:
                            unique_contacts[canon]["seen_tags"].append(info["plus_tag"])
    finally:
        try:
            mail.logout()
        except Exception:
            pass

    return {
        "account": email_user,
        "mailbox": mailbox,
        "scanned_messages": scanned_messages,
        "unique_addresses_count": len(unique_contacts),
        "top_senders": [{"address": k, "count": v} for k, v in sender_counts.most_common(10)],
        "top_domains": [{"domain": k, "count": v} for k, v in domain_counts.most_common(10)],
        "plus_tags": [{"tag": k, "count": v} for k, v in tag_counts.most_common(15)],
        "contacts": list(unique_contacts.values()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Addressing Addresses CLI (Gmail Alias & Address Book)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_alias = sub.add_parser("alias", help="Buat variasi alamat +tag dan normalisasi alamat")
    p_alias.add_argument("--address", required=True, help="Alamat email dasar")
    p_alias.add_argument("--tags", nargs="+", default=["github", "termux", "alerts", "test"])

    p_scan = sub.add_parser("scan", help="Pindai dan rekap alamat dari mailbox IMAP")
    p_scan.add_argument("--mailbox", default="INBOX")
    p_scan.add_argument("--limit", type=int, default=30)
    p_scan.add_argument(
        "--output",
        default=str(Path.home() / "gmail_desktop_integration" / "address_book_report.json"),
    )

    args = parser.parse_args()

    if args.cmd == "alias":
        norm = normalize_address(args.address)
        aliases = make_plus_aliases(args.address, args.tags)
        print(f"Input     : {norm['raw']}")
        print(f"Canonical : {norm['canonical']}")
        print(f"Domain    : {norm['domain']} | Tag terdeteksi: {norm['plus_tag']}")
        print("Plus aliases:")
        for al in aliases:
            print(f"  - {al}")
        return

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    report = scan_addresses(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        limit=args.limit,
    )
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print(
        f"Dipindai {report['scanned_messages']} pesan di '{report['mailbox']}' | "
        f"{report['unique_addresses_count']} alamat unik"
    )
    print("Top pengirim (canonical):")
    for item in report["top_senders"][:5]:
        print(f"  - {item['address']}: {item['count']}")
    print("Top domain:")
    for dom in report["top_domains"][:5]:
        print(f"  - {dom['domain']}: {dom['count']}")
    print(f"Laporan tersimpan di: {out_path}")


if __name__ == "__main__":
    main()
