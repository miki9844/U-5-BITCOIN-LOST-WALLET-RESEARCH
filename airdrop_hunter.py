
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

ROOT = Path(__file__).resolve().parent
SOURCES_FILE = ROOT / "sources.json"
REPORT_DIR = ROOT / "reports"
JSON_REPORT = REPORT_DIR / "latest.json"
MD_REPORT = REPORT_DIR / "latest.md"

USER_AGENT = "U5-Airdrop-Hunter/1.0"


def load_sources():
    if not SOURCES_FILE.exists():
        raise FileNotFoundError("sources.json non trovato")

    data = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    return [
        source for source in data.get("sources", [])
        if source.get("enabled") and source.get("url")
    ]


def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()


def fetch_feed(source):
    request = urllib.request.Request(
        source["url"],
        headers={"User-Agent": USER_AGENT}
    )

    with urllib.request.urlopen(request, timeout=25) as response:
        content = response.read()

    root = ET.fromstring(content)
    items = []

    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"))
        url = clean_text(item.findtext("link"))
        description = clean_text(item.findtext("description"))
        date_text = clean_text(item.findtext("pubDate"))

        if not title or not url:
            continue

        published = ""
        if date_text:
            try:
                published = parsedate_to_datetime(
                    date_text
                ).isoformat()
            except (TypeError, ValueError):
                published = date_text

        items.append({
            "title": title,
            "url": url,
            "description": description[:1000],
            "source": source.get("name", source["url"]),
            "published": published,
            "status": "TO_REVIEW",
            "budget_eur": 0
        })

    return items


def write_reports(report):
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    JSON_REPORT.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    lines = [
        "# U-5 AIRDROP HUNTER",
        "",
        f"Scansione: {report['date']}",
        f"Budget: {report['budget']}",
        f"Opportunità trovate: {len(report['opportunities'])}",
        "",
        "## Opportunità"
    ]

    if not report["opportunities"]:
        lines.append("Nessuna opportunità raccolta.")

    for item in report["opportunities"]:
        lines.extend([
            "",
            f"### {item['title']}",
            f"- Fonte: {item['source']}",
            f"- Link: {item['url']}",
            f"- Stato: {item['status']}",
            f"- Pubblicazione: {item['published'] or 'Non indicata'}",
            f"- Descrizione: {item['description'] or 'Non disponibile'}"
        ])

    lines.extend([
        "",
        "## Sicurezza",
        "- Nessuna seed phrase richiesta.",
        "- Nessuna firma automatica.",
        "- Nessun deposito o pagamento.",
        "- Verificare manualmente ogni opportunità prima di partecipare."
    ])

    MD_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def scan():
    opportunities = []
    source_results = []

    for source in load_sources():
        try:
            found = fetch_feed(source)
            opportunities.extend(found)
            source_results.append({
                "source": source.get("name", source["url"]),
                "status": "success",
                "items_found": len(found)
            })
        except Exception as error:
            source_results.append({
                "source": source.get("name", source["url"]),
                "status": "error",
                "message": str(error)
            })

    unique = {}
    for item in opportunities:
        unique[item["url"]] = item

    report = {
        "project": "U-5 AIRDROP HUNTER",
        "date": datetime.now(timezone.utc).isoformat(),
        "budget": "0 EUR",
        "opportunities": list(unique.values()),
        "sources": source_results,
        "security": {
            "automatic_wallet_connections": False,
            "automatic_transactions": False,
            "private_keys_requested": False,
            "human_review_required": True
        }
    }

    write_reports(report)

    print(json.dumps({
        "opportunities_found": len(report["opportunities"]),
        "reports_created": [
            str(JSON_REPORT.relative_to(ROOT)),
            str(MD_REPORT.relative_to(ROOT))
        ],
        "sources": source_results
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    scan()
