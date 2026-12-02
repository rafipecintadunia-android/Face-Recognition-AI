#!/usr/bin/env python3
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re


CHAPTER_MAP = [
    {"chapter": "Chapter 2", "topic": "Integrating Existing Mail", "script": "integrate_existing_mail.py", "runner": "run_integrate_mail.sh"},
    {"chapter": "Chapter 3", "topic": "Gmail Power Tips", "script": "gmail_power_tips.py", "runner": "run_power_tips.sh"},
    {"chapter": "Part II Intro", "topic": "Getting Inside Gmail", "script": "getting_inside_gmail.py", "runner": "run_getting_inside.sh"},
    {"chapter": "Chapter 4", "topic": "Skinning Gmail", "script": "skinning_gmail.py", "runner": "run_skinning_gmail.sh"},
    {"chapter": "Chapter 5", "topic": "How Gmail Works", "script": "how_gmail_works.py", "runner": "run_how_gmail_works.sh"},
    {"chapter": "Chapter 6", "topic": "Gmail and Greasemonkey", "script": "gmail_greasemonkey.py", "runner": "run_greasemonkey.sh"},
    {"chapter": "Chapter 7", "topic": "Gmail Libraries", "script": "gmail_libraries.py", "runner": "run_gmail_libraries.sh"},
    {"chapter": "Chapter 8", "topic": "Checking for Mail", "script": "checking_for_mail.py", "runner": "run_checking_mail.sh"},
    {"chapter": "Chapter 9", "topic": "Reading Mail", "script": "reading_mail.py", "runner": "run_reading_mail.sh"},
    {"chapter": "Chapter 10", "topic": "Sending Mail", "script": "sending_mail.py", "runner": "run_sending_mail.sh"},
    {"chapter": "Chapter 11", "topic": "Dealing with Labels", "script": "dealing_with_labels.py", "runner": "run_dealing_labels.sh"},
    {"chapter": "Chapter 12", "topic": "Addressing Addresses", "script": "addressing_addresses.py", "runner": "run_addressing.sh"},
    {"chapter": "Chapter 13", "topic": "HTML-Only Gmail API", "script": "html_only_api.py", "runner": "run_html_api.sh"},
    {"chapter": "Chapter 14", "topic": "Exporting Your Mail", "script": "exporting_mail.py", "runner": "run_exporting_mail.sh"},
    {"chapter": "Chapter 15", "topic": "Using Gmail Utility & Queue", "script": "using_gmail_to.py", "runner": "run_using_gmail.sh"},
    {"chapter": "Chapter 16", "topic": "Using GmailFS", "script": "using_gmailfs.py", "runner": "run_gmailfs.sh"},
    {"chapter": "Appendix", "topic": "Long Code Listings", "script": "long_code_listings.py", "runner": "run_code_listings.sh"},
]


def iter_source_files(target_dir: Path) -> list[Path]:
    if not target_dir.is_dir():
        return []
    return sorted(
        [p for p in target_dir.iterdir() if p.is_file() and p.suffix in {".py", ".sh", ".md"}],
        key=lambda p: p.name,
    )


def search_terms(target_dir: Path, term: str, limit: int = 40) -> list[dict]:
    needle = term.strip().lower()
    hits: list[dict] = []
    for path in iter_source_files(target_dir):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for idx, line in enumerate(lines, start=1):
            if needle in line.lower():
                hits.append(
                    {
                        "file": path.name,
                        "line": idx,
                        "snippet": line.strip()[:140],
                    }
                )
                if len(hits) >= limit:
                    return hits
    return hits


def extract_symbols(py_path: Path) -> dict:
    text = py_path.read_text(encoding="utf-8", errors="replace")
    functions = re.findall(r"^def\s+([A-Za-z0-9_]+)\s*\(", text, flags=re.MULTILINE)
    classes = re.findall(r"^class\s+([A-Za-z0-9_]+)\s*[:\(]", text, flags=re.MULTILINE)
    subcmds = re.findall(r'add_parser\(\s*["\']([^"\']+)["\']', text)
    return {
        "file": py_path.name,
        "lines": len(text.splitlines()),
        "classes": classes,
        "functions": functions,
        "subcommands": subcmds,
    }


def build_index(target_dir: Path, json_out: Path, md_out: Path) -> dict:
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    py_files = [p for p in iter_source_files(target_dir) if p.suffix == ".py"]
    sh_files = [p for p in iter_source_files(target_dir) if p.suffix == ".sh"]
    symbols = [extract_symbols(p) for p in py_files]

    payload = {
        "generated_at_utc": now_utc,
        "source_dir": str(target_dir),
        "python_scripts_count": len(py_files),
        "bash_wrappers_count": len(sh_files),
        "chapters": CHAPTER_MAP,
        "python_symbols": symbols,
    }

    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    md_lines: list[str] = [
        "# Hacking Gmail — Master Index",
        "",
        f"- Generated (UTC): {now_utc}",
        f"- Source Directory: `{target_dir}`",
        f"- Python Modules: {len(py_files)} | Bash Runners: {len(sh_files)}",
        "",
        "## Chapter & Module Index",
        "",
        "| Section | Topic | Python Script | Bash Runner |",
        "|---|---|---|---|",
    ]
    for row in CHAPTER_MAP:
        md_lines.append(
            f"| {row['chapter']} | {row['topic']} | `{row['script']}` | `{row['runner']}` |"
        )

    md_lines.extend(["", "## Python Symbols & Subcommands", ""])
    for sym in symbols:
        sub_str = ", ".join(sym["subcommands"]) if sym["subcommands"] else "-"
        fn_str = ", ".join(sym["functions"][:8]) if sym["functions"] else "-"
        md_lines.append(
            f"- **`{sym['file']}`** ({sym['lines']} lines) — subcommands: `{sub_str}` | functions: `{fn_str}`"
        )

    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Hacking Gmail Index Builder & Search CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    default_dir = str(Path.home() / "gmail_desktop_integration")

    p_build = sub.add_parser("build", help="Bangun indeks JSON & Markdown dari modul yang ada")
    p_build.add_argument("--dir", default=default_dir)
    p_build.add_argument(
        "--json-out",
        default=str(Path(default_dir) / "hacking_gmail_index.json"),
    )
    p_build.add_argument(
        "--md-out",
        default=str(Path(default_dir) / "HACKING_GMAIL_INDEX.md"),
    )

    p_search = sub.add_parser("search", help="Cari kata kunci di seluruh skrip/dokumen")
    p_search.add_argument("--term", required=True, help="Kata kunci pencarian")
    p_search.add_argument("--dir", default=default_dir)
    p_search.add_argument("--limit", type=int, default=30)

    p_lookup = sub.add_parser("lookup", help="Cari modul berdasarkan topik atau nomor chapter")
    p_lookup.add_argument("--query", required=True, help="Topik atau nama chapter")
    p_lookup.add_argument("--dir", default=default_dir)

    args = parser.parse_args()
    src_dir = Path(getattr(args, "dir", default_dir))

    if args.cmd == "build":
        info = build_index(src_dir, Path(args.json_out), Path(args.md_out))
        print(
            f"Indeks selesai: {info['python_scripts_count']} modul Python, "
            f"{info['bash_wrappers_count']} runner Bash"
        )
        print(f"JSON     : {args.json_out}")
        print(f"Markdown : {args.md_out}")
    elif args.cmd == "search":
        hits = search_terms(src_dir, args.term, args.limit)
        print(f"Hasil pencarian '{args.term}' ({len(hits)} baris):")
        for h in hits:
            print(f"  - {h['file']}:{h['line']} -> {h['snippet']}")
    elif args.cmd == "lookup":
        q = args.query.strip().lower()
        matches = [
            r
            for r in CHAPTER_MAP
            if q in r["chapter"].lower()
            or q in r["topic"].lower()
            or q in r["script"].lower()
        ]
        print(f"Kecocokan topik '{args.query}' ({len(matches)}):")
        for m in matches:
            print(f"  - [{m['chapter']}] {m['topic']} -> {m['script']} ({m['runner']})")


if __name__ == "__main__":
    main()
