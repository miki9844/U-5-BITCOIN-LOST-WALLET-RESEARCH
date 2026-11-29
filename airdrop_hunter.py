
import json
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "sources.json"
REPORTS = ROOT / "reports"

KEYWORDS = (
    "airdrop", "testnet", "quest", "rewards",
    "points", "claim", "incentive", "token"
)

def load_config():
    if not CONFIG.exists():
        print("Errore: sources.json non trovato")
        return {}
    return json.loads(CONFIG.read_text(encoding="utf-8"))

def scan_feed(source):
    results = []
    url = source.get("url", "")

    if not url.startswith("https://"):
        return results

    try:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "U5-Airdrop-Hunter/1.0"}
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(2_000_000)

        root = ET.fromstring(data)

        for item in root.iter():
            if item.tag.split("}")[-1] not in ("item", "entry"):
                continue

            title = ""
            link = ""

            for child in item:
                tag = child.tag.split("}")[-1].lower()
                if tag == "title":
                    title = "".join(child.itertext()).strip()
                elif tag == "link":
                    link = child.attrib.get("href", "") or child.text or ""

            text = title.lower()
            if title and any(word in text for word in KEYWORDS):
                results.append({
                    "title": title,
                    "url": link.strip(),
                    "source": source.get("name", "Unknown"),
                    "status": "UNVERIFIED",
                    "warning": "Check legitimacy and eligibility manually."
                })

    except Exception as error:
        print(f"Feed error ({source.get('name')}): {error}")

    return results

def main():
    config = load_config()
    found = []

    for source in config.get("sources", []):
        if source.get("enabled", False):
            found.extend(scan_feed(source))

    REPORTS.mkdir(exist_ok=True)
    timestamp = datetime.now(timezone.utc).isoformat()

    report = {
        "project": "U-5 AIRDROP HUNTER",
        "generated_at": timestamp,
        "total_leads": len(found),
        "leads": found,
        "safety": {
            "budget_eur": 0,
            "no_deposits": True,
            "no_seed_phrases": True,
            "no_automatic_wallet_connections": True,
            "no_transaction_signing": True,
            "manual_verification_required": True
        }
    }

    (REPORTS / "latest.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    lines = [
        "# U-5 AIRDROP HUNTER",
        "",
        f"Scanned: {timestamp}",
        f"Opportunities found: {len(found)}",
        "",
        "IMPORTANT: All results are unverified leads.",
        "Never deposit funds or share private keys."
    ]

    for lead in found:
        lines.extend([
            "",
            f"## {lead['title']}",
            f"Source: {lead['source']}",
            f"Link: {lead['url']}",
            "Status: UNVERIFIED"
        ])

    (REPORTS / "latest.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )

    print(f"Scan completed. Leads found: {len(found)}")

if __name__ == "__main__":
    main()
