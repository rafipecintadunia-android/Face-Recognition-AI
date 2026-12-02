#!/usr/bin/env python3
import argparse
import email
from email.header import decode_header
import imaplib
import json
import os
from pathlib import Path


DEFAULT_RULES = [
    {
        "name": "CI Build Alert",
        "match_any": ["run failed", "build failed", "workflow", "github"],
        "tag": "CI-ALERT",
        "color": "#ff6b6b",
    },
    {
        "name": "Account Security",
        "match_any": ["security alert", "account", "verification", "password"],
        "tag": "SEC",
        "color": "#ffd166",
    },
    {
        "name": "Promo & Newsletter",
        "match_any": ["promo", "diskon", "newsletter", "voucher", "12.12"],
        "tag": "PROMO",
        "color": "#6bcBef",
    },
]


def decode_mime_words(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for part, enc in parts:
        if isinstance(part, bytes):
            charset = enc or "utf-8"
            try:
                decoded.append(part.decode(charset, errors="replace"))
            except LookupError:
                decoded.append(part.decode("utf-8", errors="replace"))
        else:
            decoded.append(str(part))
    return "".join(decoded).strip()


def generate_userscript(rules: list[dict], out_path: Path) -> None:
    rules_json = json.dumps(rules, ensure_ascii=False, indent=2)
    script = f"""// ==UserScript==
// @name         Termux Hacking Gmail - Auto Triage
// @namespace    https://github.com/rafipecintadunia-android/Face-Recognition-AI
// @version      1.0.0
// @description  Highlight and tag Gmail rows based on sender/subject rules
// @match        https://mail.google.com/*
// @grant        none
// ==/UserScript==

(function () {{
  "use strict";

  const RULES = {rules_json};

  function applyRules() {{
    const rows = document.querySelectorAll('tr.zA, [role="listitem"]');
    rows.forEach((row) => {{
      if (row.dataset.gmTriaged === "1") return;
      const text = (row.innerText || "").toLowerCase();
      for (const rule of RULES) {{
        const keywords = (rule.match_any || []).map((k) => String(k).toLowerCase());
        if (keywords.some((kw) => kw && text.includes(kw))) {{
          row.dataset.gmTriaged = "1";
          row.style.borderLeft = `4px solid ${{rule.color || "#38bdf8"}}`;
          const badge = document.createElement("span");
          badge.textContent = `[${{rule.tag || "RULE"}}]`;
          badge.style.marginRight = "6px";
          badge.style.fontWeight = "700";
          badge.style.color = rule.color || "#38bdf8";
          row.prepend(badge);
          break;
        }}
      }}
    }});
  }}

  const observer = new MutationObserver(() => applyRules());
  observer.observe(document.body || document.documentElement, {{
    childList: true,
    subtree: true,
  }});
  applyRules();
}})();
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(script, encoding="utf-8")


def evaluate_rules_on_imap(
    email_user: str,
    app_password: str,
    mailbox: str,
    limit: int,
    rules: list[dict],
) -> list[dict]:
    mail = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    results: list[dict] = []
    try:
        mail.login(email_user, app_password)
        status, _ = mail.select(mailbox, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Gagal membuka mailbox '{mailbox}'")

        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            return results

        msg_ids = data[0].split()
        selected = msg_ids[-limit:] if limit > 0 else msg_ids
        for num in reversed(selected):
            st, msg_data = mail.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            if st != "OK" or not msg_data:
                continue
            raw_header = b""
            for entry in msg_data:
                if isinstance(entry, tuple) and entry[1]:
                    raw_header = entry[1]
                    break
            msg = email.message_from_bytes(raw_header)
            sender = decode_mime_words(msg.get("From"))
            subject = decode_mime_words(msg.get("Subject"))
            date_str = decode_mime_words(msg.get("Date"))
            haystack = f"{sender} {subject}".lower()

            matched_rule = None
            for rule in rules:
                keywords = [str(k).lower() for k in rule.get("match_any", [])]
                if any(kw and kw in haystack for kw in keywords):
                    matched_rule = rule
                    break

            results.append(
                {
                    "id": num.decode("utf-8", errors="ignore"),
                    "rule_name": matched_rule["name"] if matched_rule else "Unmatched",
                    "tag": matched_rule["tag"] if matched_rule else "NONE",
                    "from": sender,
                    "subject": subject,
                    "date": date_str,
                }
            )
    finally:
        try:
            mail.logout()
        except Exception:
            pass
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Gmail and Greasemonkey Userscript & Rule Runner")
    parser.add_argument("--mailbox", default="INBOX")
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument(
        "--userscript-out",
        default=str(Path.home() / "gmail_desktop_integration" / "gmail_auto_triage.user.js"),
    )
    parser.add_argument(
        "--json-out",
        default=str(Path.home() / "gmail_desktop_integration" / "greasemonkey_matches.json"),
    )
    args = parser.parse_args()

    email_user = os.environ.get("GMAIL_USER", "").strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not email_user or not app_password:
        raise SystemExit("Set GMAIL_USER dan GMAIL_APP_PASSWORD terlebih dahulu.")

    js_path = Path(args.userscript_out)
    generate_userscript(DEFAULT_RULES, js_path)

    matches = evaluate_rules_on_imap(
        email_user=email_user,
        app_password=app_password,
        mailbox=args.mailbox,
        limit=args.limit,
        rules=DEFAULT_RULES,
    )
    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(matches, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Userscript dibuat di : {js_path}")
    print(f"Hasil evaluasi disimpan: {json_path} ({len(matches)} pesan)")
    for item in matches:
        print(f"  [{item['tag']}] #{item['id']} | {item['subject']} — {item['from']}")


if __name__ == "__main__":
    main()
