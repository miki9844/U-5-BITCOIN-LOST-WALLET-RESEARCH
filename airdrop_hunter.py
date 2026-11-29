
import json
import os
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCES_FILE = os.path.join(BASE_DIR, "sources.json")
REPORT_DIR = os.path.join(BASE_DIR, "reports")

os.makedirs(REPORT_DIR, exist_ok=True)


def load_config():
    with open(SOURCES_FILE, "r", encoding="utf-8") as file:
        return json.load(file)


def download_feed(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "U5-Airdrop-Hunter/1.0",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"
        }
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def get_text(element, names):
    for name in names:
        found = element.find(name)
        if found is not None and found.text:
            return found.text.strip()
    return ""


def parse_feed(xml_data, source_name):
    root = ET.fromstring(xml_data)
    opportunities = []

    # RSS 2.0
    items = root.findall(".//item")

    # Atom
    if not items:
        items = root.findall(".//{http://www.w3.org/2005/Atom}entry")

    for item in items:
        title = get_text(item, ["title", "{http://www.w3.org/2005/Atom}title"])
        description = get_text(
            item,
            ["description", "summary", "content",
             "{http://www.w3.org/2005/Atom}summary",
             "{http://www.w3.org/2005/Atom}content"]
        )

        link = get_text(item, ["link"])

        if not link:
            atom_link = item.find("{http://www.w3.org/2005/Atom}link")
            if atom_link is not None:
                link = atom_link.attrib.get("href", "")

        published = get_text(
            item,
            ["pubDate", "published", "updated",
             "{http://www.w3.org/2005/Atom}published",
             "{http://www.w3.org/2005/Atom}updated"]
        )

        if title and link:
            opportunities.append({
                "title": title,
                "url": link,
                "description": description[:1000],
                "source": source_name,
                "published": published,
                "status": "TO_REVIEW",
                "budget_eur": 0
            })

    return opportunities


def scan_sources(config):
    results = []
    source_status = []

    for source in config.get("sources", []):
        if not source.get("enabled", False):
            continue

        name = source.get("name", "Unknown")
        url = source.get("url", "")
        source_type = source.get("type", "rss").lower()

        if source_type != "rss":
            source_status.append({
                "name": name,
                "status": "NOT_SCANNED",
                "message": "Web source registered but not yet supported."
            })
            continue

        try:
            xml_data = download_feed(url)
            found = parse_feed(xml_data, name)
            results.extend(found)

            source_status.append({
                "name": name,
                "status": "OK",
                "items_found": len(found)
            })

        except Exception as error:
            source_status.append({
                "name": name,
                "status": "ERROR",
                "message": str(error)[:300]
            })

    unique = {}
    for item in results:
        unique[item["url"]] = item

    return list(unique.values()), source_status


def save_reports(opportunities, source_status):
    now = datetime.now(timezone.utc).isoformat()

    report = {
        "project": "U-5 AIRDROP HUNTER",
        "generated_at": now,
        "budget_eur": 0,
        "total_opportunities": len(opportunities),
        "opportunities": opportunities,
        "sources": source_status,
        "security": {
            "automatic_wallet_connection": False,
            "automatic_transactions": False,
            "private_keys_requested": False,
            "human_review_required": True
        }
    }

    json_path = os.path.join(REPORT_DIR, "latest.json")
    md_path = os.path.join(REPORT_DIR, "latest.md")

    with open(json_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    with open(md_path, "w", encoding="utf-8") as file:
        file.write("# U-5 AIRDROP HUNTER\n\n")
        file.write(f"Generated: {now}\n\n")
        file.write(f"Opportunities found: {len(opportunities)}\n\n")
        file.write("## Source status\n\n")

        for source in source_status:
            file.write(f"- **{source['name']}**: {source['status']}\n")
            if source.get("message"):
                file.write(f"  - {source['message']}\n")
            if "items_found" in source:
                file.write(f"  - Items found: {source['items_found']}\n")

        file.write("\n## Opportunities to review\n\n")

        if not opportunities:
            file.write("No opportunities were collected in this scan.\n")
        else:
            for item in opportunities:
                file.write(f"### {item['title']}\n")
                file.write(f"- Source: {item['source']}\n")
                file.write(f"- Link: {item['url']}\n")
                file.write(f"- Status: {item['status']}\n")
                file.write(f"- Published: {item['published']}\n\n")
                file.write(f"{item['description']}\n\n")

        file.write("\n## Safety\n")
        file.write("- No automatic wallet connections.\n")
        file.write("- No transaction signing.\n")
        file.write("- No private keys or seed phrases requested.\n")
        file.write("- Human review required before any action.\n")


def main():
    print("Starting U-5 AIRDROP HUNTER...")

    config = load_config()
    opportunities, source_status = scan_sources(config)

    save_reports(opportunities, source_status)

    print(f"Scan completed. Opportunities collected: {len(opportunities)}")
    print("Reports saved in reports/")


if __name__ == "__main__":
    main()
