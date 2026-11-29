

import json
import re
import urllib.request
import xml.etree.ElementTree as ET

from pathlib import Path
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "sources.json"
REPORTS = ROOT / "reports"

KEYWORDS = {
    "airdrop": 10,
    "testnet": 8,
    "quest": 7,
    "rewards": 7,
    "points": 5,
    "claim": 6,
    "incentive": 7,
    "token": 4,
    "retroactive": 9,
    "galxe": 6,
    "campaign": 5,
    "mainnet": 5,
    "early access": 5,
    "community rewards": 8
}

PAID_INDICATORS = (
    "purchase required",
    "buy our token",
    "paid entry",
    "payment required",
    "subscription required"
)

MAX_FEED_SIZE = 2_000_000


def load_config():
    if not CONFIG.exists():
        raise FileNotFoundError("sources.json non trovato")

    config = json.loads(CONFIG.read_text(encoding="utf-8"))

    if not isinstance(config.get("sources"), list):
        raise ValueError("Configurazione sources non valida")

    return config


def safe_url(url):
    try:
        parsed = urlparse(url.strip())
        return parsed.scheme == "https" and bool(parsed.netloc)
    except Exception:
        return False


def clean_text(value):
    value = unescape(value or "")
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def parse_date(value):
    if not value:
        return None

    try:
        date = parsedate_to_datetime(value)
        return date.isoformat()
    except Exception:
        pass

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).isoformat()
    except Exception:
        return None


def extract_entry(item):
    title = ""
    description = ""
    link = ""
    published = None

    for child in item:
        tag = child.tag.split("}")[-1].lower()

        if tag == "title":
            title = clean_text("".join(child.itertext()))

        elif tag in ("description", "summary", "content", "encoded"):
            description += " " + clean_text(
                "".join(child.itertext())
            )

        elif tag == "link":
            candidate = child.attrib.get("href", "") or child.text or ""

            if safe_url(candidate):
                link = candidate.strip()

        elif tag in ("pubdate", "published", "updated", "date"):
            published = parse_date(
                clean_text("".join(child.itertext()))
            )

    return {
        "title": title,
        "description": description.strip()[:1000],
        "url": link,
        "published": published
    }


def evaluate_lead(entry, source):
    title = entry["title"]
    description = entry["description"]

    combined = (title + " " + description).lower()

    score = sum(
        points
        for keyword, points in KEYWORDS.items()
        if keyword in combined
    )

    if not title or score < 5:
        return None

    if any(word in combined for word in PAID_INDICATORS):
        return None

    return {
        "title": title,
        "description": description,
        "url": entry["url"],
        "published": entry["published"],
        "source": source.get("name", "Unknown"),
        "score": score,
        "status": "UNVERIFIED",
        "warning": "Legitimacy, eligibility and reward not verified."
    }


def scan_feed(source):
    results = []

    url = source.get("url", "")

    if not safe_url(url):
        return results, "Invalid HTTPS feed URL"

    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "U5-Airdrop-Hunter/2.0",
                "Accept": "application/rss+xml, application/atom+xml, application/xml"
            }
        )

        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(MAX_FEED_SIZE)

        root = ET.fromstring(data)

        for item in root.iter():
            tag = item.tag.split("}")[-1].lower()

            if tag not in ("item", "entry"):
                continue

            entry = extract_entry(item)
            lead = evaluate_lead(entry, source)

            if lead:
                results.append(lead)

        return results, None

    except Exception as error:
        return results, str(error)[:300]


def main():
    config = load_config()

    REPORTS.mkdir(exist_ok=True)

    found = []
    source_status = []

    for source in config.get("sources", []):
        if not source.get("enabled", False):
            continue

        leads, error = scan_feed(source)
        found.extend(leads)

        source_status.append({
            "name": source.get("name", "Unknown"),
            "status": "ERROR" if error else "OK",
            "leads_found": len(leads),
            "error": error
        })

    # Remove duplicate links and titles
    unique = {}
    for lead in found:
        key = (
            lead["url"].lower()
            if lead["url"]
            else lead["title"].lower()
        )
        unique[key] = lead

    found = sorted(
        unique.values(),
        key=lambda item: item["score"],
        reverse=True
    )

    timestamp = datetime.now(timezone.utc).isoformat()

    report = {
        "project": "U-5 AIRDROP HUNTER",
        "version": "2.0",
        "generated_at": timestamp,
        "total_leads": len(found),
        "sources_checked": len(source_status),
        "sources": source_status,
        "leads": found,
        "safety": {
            "budget_eur": 0,
            "free_only": True,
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
        "# U-5 AIRDROP HUNTER 2.0",
        "",
        f"Scan: {timestamp}",
        f"Opportunities found: {len(found)}",
        f"Sources checked: {len(source_status)}",
        "",
        "All opportunities are UNVERIFIED.",
        "Never deposit funds or share private keys.",
        "",
        "## Sources"
    ]

    for source in source_status:
        lines.append(
            f"- {source['name']}: {source['status']} "
            f"({source['leads_found']} leads)"
        )

    lines.extend(["", "## Opportunities"])

    for lead in found:
        lines.extend([
            "",
            f"### {lead['title']}",
            f"Score: {lead['score']}",
            f"Source: {lead['source']}",
            f"Published: {lead['published'] or 'Unknown'}",
            f"Link: {lead['url'] or 'Not available'}",
            f"Description: {lead['description']}",
            "Status: UNVERIFIED"
        ])

    (REPORTS / "latest.md").write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    print("================================")
    print("U-5 AIRDROP HUNTER 2.0")
    print("================================")
    print(f"Sources checked: {len(source_status)}")
    print(f"Leads found: {len(found)}")
    print("Reports generated successfully.")
    print("================================")


if __name__ == "__main__":
    main()
