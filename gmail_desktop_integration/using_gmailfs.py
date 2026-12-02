#!/usr/bin/env python3
import argparse
import base64
from datetime import datetime, timezone
import email
from email.header import decode_header
from email.message import EmailMessage
import hashlib
import imaplib
import json
import os
from pathlib import Path
import re
import smtplib
import ssl


FS_TAG = "[GMAILFS]"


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


def split_chunks(data: bytes, chunk_size: int) -> list[bytes]:
    size = max(512, chunk_size)
    return [data[i : i + size] for i in range(0, len(data), size)]


def format_block_payload(
    fs_name: str,
    file_id: str,
    index: int,
    total: int,
    sha256_hex: str,
    chunk_bytes: bytes,
) -> str:
    b64_text = base64.b64encode(chunk_bytes).decode("ascii")
    return (
        f"GMAILFS-META-START\n"
        f"name={fs_name}\n"
        f"file_id={file_id}\n"
        f"chunk={index}/{total}\n"
        f"sha256={sha256_hex}\n"
        f"GMAILFS-META-END\n"
        f"{b64_text}\n"
    )


def parse_block_payload(raw_text: str) -> dict | None:
    m = re.search(
        r"GMAILFS-META-START\s*(.*?)\s*GMAILFS-META-END\s*([A-Za-z0-9+/=\s]+)",
        raw_text,
        re.DOTALL,
    )
    if not m:
        return None
    meta_block, b64_raw = m.group(1), m.group(2)
    meta: dict[str, str] = {}
    for line in meta_block.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()

    if not {"name", "file_id", "chunk", "sha256"} <= set(meta.keys()):
        return None
    if "/" not in meta["chunk"]:
        return None
    idx_s, tot_s = meta["chunk"].split("/", 1)
    try:
        idx = int(idx_s)
        tot = int(tot_s)
    except ValueError:
        return None

    clean_b64 = "".join(b64_raw.split())
    try:
        decoded_bytes = base64.b64decode(clean_b64, validate=True)
    except Exception:
        return None

    return {
        "name": meta["name"],
        "file_id": meta["file_id"],
        "index": idx,
        "total": tot,
        "sha256": meta["sha256"].lower(),
        "data": decoded_bytes,
    }


def extract_body_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        return payload.decode(charset, errors="replace")
                    except LookupError:
                        return payload.decode("utf-8", errors="replace")
    payload = msg.get_payload(decode=True)
    if payload is None:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def load_index(index_path: Path) -> dict:
    if index_path.exists():
        try:
            data = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("files"), dict):
                return data
        except Exception:
            pass
    return {"files": {}}


def save_index(index_path: Path, data: dict) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def put_file_blocks(
    email_user: str,
    app_password: str,
    source_path: Path,
    fs_name: str,
    chunk_size: int,
    send: bool,
) -> dict:
    if not source_path.is_file():
        raise FileNotFoundError(f"Berkas tidak ditemukan: {source_path}")

    raw_bytes = source_path.read_bytes()
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    file_id = sha256_hex[:12]
    chunks = split_chunks(raw_bytes, chunk_size)
    total = len(chunks)
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if send:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
            server.login(email_user, app_password)
            for idx, ch in enumerate(chunks, start=1):
                msg = EmailMessage()
                msg["From"] = email_user
                msg["To"] = email_user
                msg["Subject"] = f"{FS_TAG} {fs_name} [{idx}/{total}] id={file_id}"
                msg.set_content(
                    format_block_payload(
                        fs_name=fs_name,
                        file_id=file_id,
                        index=idx,
                        total=total,
                        sha256_hex=sha256_hex,
                        chunk_bytes=ch,
                    )
                )
                server.send_message(msg)

    return {
        "sent": bool(send),
        "uploaded_at_utc": now_utc,
        "fs_name": fs_name,
        "file_id": file_id,
        "size_bytes": len(raw_bytes),
        "chunk_size": chunk_size,
        "chunks_count": total,
        "sha256": sha256_hex,
    }


def scan_fs_blocks(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
) -> dict[str, dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    grouped: dict[str, dict] = {}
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
                msg = email.message_from_bytes(raw_bytes)
                subj = decode_mime_header(msg.get("Subject"))
                if FS_TAG not in subj.upper():
                    continue
                parsed = parse_block_payload(extract_body_text(msg))
                if not parsed:
                    continue
                key = parsed["name"]
                entry_obj = grouped.setdefault(
                    key,
                    {
                        "fs_name": key,
                        "file_id": parsed["file_id"],
                        "total_chunks": parsed["total"],
                        "sha256": parsed["sha256"],
                        "blocks": {},
                    },
                )
                entry_obj["blocks"][parsed["index"]] = parsed["data"]
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return grouped


def main() -> None:
    parser = argparse.ArgumentParser(description="Using GmailFS File Chunker & Reconstructor (Chapter 16)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_put = sub.add_parser("put", help="Pecah berkas menjadi blok Base64 untuk disimpan ke Gmail")
    p_put.add_argument("--file", required=True, help="Path berkas lokal")
    p_put.add_argument("--name", default=None, help="Nama berkas di GmailFS (default: nama berkas asli)")
    p_put.add_argument("--chunk-size", type=int, default=12000, help="Ukuran byte per blok sebelum Base64")
    p_put.add_argument("--send", action="store_true", help="Kirim blok ke Gmail (tanpa ini = dry-run)")
    p_put.add_argument(
        "--index-file",
        default=str(Path.home() / "gmail_desktop_integration" / "gmailfs_index.json"),
    )

    p_list = sub.add_parser("list", help="Daftar berkas blok [GMAILFS] yang terdeteksi di mailbox")
    p_list.add_argument("--mailbox", default="INBOX")
    p_list.add_argument("--limit", type=int, default=60)

    p_get = sub.add_parser("get", help="Rekonstruksi berkas [GMAILFS] dari mailbox ke direktori lokal")
    p_get.add_argument("--name", required=True, help="Nama berkas di GmailFS")
    p_get.add_argument("--out", required=True, help="Path keluaran berkas hasil rekonstruksi")
    p_get.add_argument("--mailbox", default="INBOX")
    p_get.add_argument("--limit", type=int, default=60)

    args = parser.parse_args()
    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    if args.cmd == "put":
        src = Path(args.file)
        fs_name = args.name or src.name
        info = put_file_blocks(
            email_user=email_user,
            app_password=app_password,
            source_path=src,
            fs_name=fs_name,
            chunk_size=args.chunk_size,
            send=args.send,
        )
        mode_label = "SENT" if args.send else "DRY-RUN"
        print(f"[{mode_label}] GmailFS '{info['fs_name']}' (id={info['file_id']})")
        print(f"  Ukuran : {info['size_bytes']} bytes -> {info['chunks_count']} blok")
        print(f"  SHA256 : {info['sha256']}")
        if args.send:
            idx_path = Path(args.index_file)
            idx_data = load_index(idx_path)
            idx_data["files"][fs_name] = info
            save_index(idx_path, idx_data)
            print(f"  Index  : {idx_path}")

    elif args.cmd == "list":
        grouped = scan_fs_blocks(
            email_user=email_user,
            app_password=app_password,
            mailbox=args.mailbox,
            limit=args.limit,
        )
        print(f"Ditemukan {len(grouped)} berkas GmailFS di '{args.mailbox}':")
        for name, item in grouped.items():
            have = len(item["blocks"])
            tot = item["total_chunks"]
            print(f"  - {name}: {have}/{tot} blok | id={item['file_id']} | sha256={item['sha256'][:12]}...")

    elif args.cmd == "get":
        grouped = scan_fs_blocks(
            email_user=email_user,
            app_password=app_password,
            mailbox=args.mailbox,
            limit=args.limit,
        )
        if args.name not in grouped:
            raise SystemExit(f"Berkas GmailFS '{args.name}' tidak ditemukan di '{args.mailbox}'.")
        item = grouped[args.name]
        tot = item["total_chunks"]
        missing = [i for i in range(1, tot + 1) if i not in item["blocks"]]
        if missing:
            raise SystemExit(f"Blok belum lengkap untuk '{args.name}', blok hilang: {missing}")

        assembled = b"".join(item["blocks"][i] for i in range(1, tot + 1))
        actual_sha = hashlib.sha256(assembled).hexdigest()
        if actual_sha != item["sha256"]:
            raise SystemExit(f"Checksum SHA-256 tidak cocok! Expected={item['sha256']}, Got={actual_sha}")

        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(assembled)
        print(f"Berhasil merekonstruksi '{args.name}' ({len(assembled)} bytes) -> {out_path}")
        print(f"SHA256 terverifikasi: {actual_sha}")


if __name__ == "__main__":
    main()
