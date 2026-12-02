#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


def sanitize_slug(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return slug or "custom_listing"


def collect_scripts(target_dir: Path) -> list[dict]:
    if not target_dir.is_dir():
        return []
    files = sorted(
        [p for p in target_dir.iterdir() if p.is_file() and p.suffix in {".py", ".sh"}],
        key=lambda p: p.name,
    )
    items: list[dict] = []
    for p in files:
        content = p.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        items.append(
            {
                "name": p.name,
                "path": str(p),
                "type": "python" if p.suffix == ".py" else "bash",
                "lines": len(lines),
                "size_bytes": p.stat().st_size,
                "sha256": digest,
                "content": content,
            }
        )
    return items


def build_bundle(
    scripts: list[dict],
    bundle_md: Path,
    manifest_json: Path,
    source_dir: Path,
) -> dict:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    manifest = {
        "generated_at_utc": now_utc,
        "source_dir": str(source_dir),
        "total_files": len(scripts),
        "total_lines": sum(s["lines"] for s in scripts),
        "scripts": [
            {
                "name": s["name"],
                "type": s["type"],
                "lines": s["lines"],
                "size_bytes": s["size_bytes"],
                "sha256": s["sha256"],
            }
            for s in scripts
        ],
    }

    md_parts: list[str] = [
        "# Appendix: Long Code Listings — Hacking Gmail",
        "",
        f"- Generated (UTC): {now_utc}",
        f"- Source Directory: `{source_dir}`",
        f"- Total Scripts: {len(scripts)} | Total Lines: {manifest['total_lines']}",
        "",
        "## Index",
        "",
    ]
    for s in scripts:
        md_parts.append(f"- `{s['name']}` ({s['type']}, {s['lines']} lines, sha256: `{s['sha256'][:12]}...`)")

    md_parts.append("")
    md_parts.append("## Full Code Listings")
    md_parts.append("")

    for s in scripts:
        lang = "python" if s["type"] == "python" else "bash"
        md_parts.append(f"### `{s['name']}`")
        md_parts.append("")
        md_parts.append(f"```{lang}")
        md_parts.append(s["content"].rstrip())
        md_parts.append("```")
        md_parts.append("")

    bundle_md.parent.mkdir(parents=True, exist_ok=True)
    bundle_md.write_text("\n".join(md_parts), encoding="utf-8")

    manifest_json.parent.mkdir(parents=True, exist_ok=True)
    manifest_json.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def create_scaffold(target_dir: Path, title: str) -> tuple[Path, Path]:
    slug = sanitize_slug(title)
    py_path = target_dir / f"{slug}.py"
    sh_path = target_dir / f"run_{slug}.sh"
    target_dir.mkdir(parents=True, exist_ok=True)

    if not py_path.exists():
        py_path.write_text(
            f"""#!/usr/bin/env python3
import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(description="Appendix Custom Listing: {title}")
    parser.add_argument("--info", action="store_true", help="Tampilkan informasi modul")
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    if args.info:
        print(f"Modul: {title} | GMAIL_USER terpasang: {{bool(email_user)}}")
    else:
        print(f"Siap menjalankan listing kustom: {title}")


if __name__ == "__main__":
    main()
""",
            encoding="utf-8",
        )
        py_path.chmod(0o755)

    if not sh_path.exists():
        sh_path.write_text(
            f"""#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${{HOME}}/.config/gmail_desktop_integration/.env"
if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
fi

python3 "{py_path}" "$@"
""",
            encoding="utf-8",
        )
        sh_path.chmod(0o755)

    return py_path, sh_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Appendix: Long Code Listings Manager")
    sub = parser.add_subparsers(dest="cmd", required=True)

    default_dir = str(Path.home() / "gmail_desktop_integration")

    p_list = sub.add_parser("list", help="Tampilkan daftar listing skrip yang tersedia")
    p_list.add_argument("--dir", default=default_dir, help="Direktori skrip")

    p_bundle = sub.add_parser("bundle", help="Gabungkan seluruh skrip menjadi Markdown & JSON manifest")
    p_bundle.add_argument("--dir", default=default_dir, help="Direktori skrip")
    p_bundle.add_argument(
        "--md-out",
        default=str(Path(default_dir) / "long_code_bundle.md"),
    )
    p_bundle.add_argument(
        "--json-out",
        default=str(Path(default_dir) / "long_code_manifest.json"),
    )

    p_scaf = sub.add_parser("scaffold", help="Buat kerangka skrip + wrapper baru untuk listing kustom")
    p_scaf.add_argument("--title", required=True, help="Judul/nama listing kustom")
    p_scaf.add_argument("--dir", default=default_dir, help="Direktori tujuan")

    args = parser.parse_args()
    src_dir = Path(args.dir)

    if args.cmd == "list":
        scripts = collect_scripts(src_dir)
        print(f"Ditemukan {len(scripts)} berkas skrip di '{src_dir}':")
        for s in scripts:
            print(f"  - {s['name']} [{s['type']}] | {s['lines']} baris | {s['size_bytes']} B")
    elif args.cmd == "bundle":
        scripts = collect_scripts(src_dir)
        manifest = build_bundle(
            scripts=scripts,
            bundle_md=Path(args.md_out),
            manifest_json=Path(args.json_out),
            source_dir=src_dir,
        )
        print(
            f"Bundle selesai: {manifest['total_files']} file ({manifest['total_lines']} baris)"
        )
        print(f"Markdown : {args.md_out}")
        print(f"Manifest : {args.json_out}")
    elif args.cmd == "scaffold":
        py_p, sh_p = create_scaffold(src_dir, args.title)
        print(f"Dibuat : {py_p}")
        print(f"Wrapper: {sh_p}")


if __name__ == "__main__":
    main()
