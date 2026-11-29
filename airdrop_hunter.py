
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCES_FILE = os.path.join(BASE_DIR, "sources.json")
WALLETS_FILE = os.path.join(BASE_DIR, "wallets.json")
REPORT_DIR = os.path.join(BASE_DIR, "reports")

os.makedirs(REPORT_DIR, exist_ok=True)

CHAINS = {
    "ethereum": "Ethereum",
    "bnb": "BNB Chain",
    "polygon": "Polygon",
    "arbitrum": "Arbitrum",
    "solana": "Solana"
}

CAMPAIGN_WORDS = (
    "airdrop", "quest", "campaign", "reward",
    "task", "mission", "claim", "testnet"
)

FREE_WORDS = (
    "free", "no cost", "zero cost", "without payment",
    "gratis", "no purchase", "free to join"
)

PAID_WORDS = (
    "deposit required", "buy now", "purchase required",
    "paid entry", "subscription required"
)


def download_url(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "U5-Airdrop-Hunter/2.0"}
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def load_json(path, default):
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as file:
            json.dump(default, file, indent=2)
        return default

    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def load_config():
    return load_json(SOURCES_FILE, {"sources": []})


def load_wallets():
    return load_json(WALLETS_FILE, {
        "wallets": [],
        "supported_chains": list(CHAINS.keys())
    })


def get_text(element, names):
    for name in names:
        found = element.find(name)
        if found is not None and found.text:
            return found.text.strip()
    return ""


def parse_feed(data, source_name):
    root = ET.fromstring(data)
    items = root.findall(".//item")

    if not items:
        items = root.findall(
            ".//{http://www.w3.org/2005/Atom}entry"
        )

    results = []

    for item in items:
        title = get_text(
            item, ["title", "{http://www.w3.org/2005/Atom}title"]
        )
        description = get_text(
            item,
            [
                "description", "summary",
                "{http://www.w3.org/2005/Atom}summary"
            ]
        )
        link = get_text(item, ["link"])

        if not link:
            atom_link = item.find(
                "{http://www.w3.org/2005/Atom}link"
            )
            if atom_link is not None:
                link = atom_link.attrib.get("href", "")

        if title and link:
            results.append({
                "title": title,
                "url": link,
                "description": description[:1000],
                "source": source_name,
                "status": "TO_REVIEW",
                "eligibility": "NOT_VERIFIED",
                "budget_eur": 0
            })

    return results


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current_url = None
        self.current_text = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.current_url = dict(attrs).get("href")
            self.current_text = []

    def handle_data(self, data):
        if self.current_url:
            self.current_text.append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.current_url:
            label = " ".join(self.current_text).strip()
            self.links.append((self.current_url, label))
            self.current_url = None
            self.current_text = []


def scan_web_source(url, source_name):
    data = download_url(url)
    parser = LinkParser()
    parser.feed(data.decode("utf-8", errors="ignore"))

    results = []

    for href, label in parser.links:
        title = label.strip()
        if not title or not href:
            continue

        text = title.lower()

        if not any(word in text for word in CAMPAIGN_WORDS):
            continue

        if any(word in text for word in PAID_WORDS):
            continue

        free_indicated = any(word in text for word in FREE_WORDS)

        results.append({
            "title": title[:200],
            "url": urljoin(url, href),
            "description": (
                "Free participation indicated by page text; "
                "eligibility and costs are not verified."
            ),
            "source": source_name,
            "status": "TO_REVIEW",
            "eligibility": (
                "FREE_INDICATED_NOT_VERIFIED"
                if free_indicated else "NOT_VERIFIED"
            ),
            "budget_eur": 0
        })

    return results


def scan_sources(config):
    results = []
    statuses = []

    for source in config.get("sources", []):
        if not source.get("enabled", False):
            continue

        name = source.get("name", "Unknown")
        url = source.get("url", "")
        source_type = source.get("type", "rss").lower()

        try:
            if source_type == "rss":
                found = parse_feed(download_url(url), name)
            elif source_type == "web":
                found = scan_web_source(url, name)
            else:
                statuses.append({
                    "name": name,
                    "status": "UNSUPPORTED_TYPE"
                })
                continue

            results.extend(found)
            statuses.append({
                "name": name,
                "status": "OK",
                "items_found": len(found)
            })

        except Exception as error:
            statuses.append({
                "name": name,
                "status": "ERROR",
                "message": str(error)[:250]
            })

    unique = {}
    for item in results:
        parsed = urlparse(item["url"])
        if parsed.scheme in ("http", "https"):
            unique[item["url"]] = item

    return list(unique.values()), statuses


def validate_wallet_address(chain, address):
    address = address.strip()

    if chain == "solana":
        return bool(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", address))

    if chain in ("ethereum", "bnb", "polygon", "arbitrum"):
        return bool(re.fullmatch(r"0x[a-fA-F0-9]{40}", address))

    return False


def wallet_report(wallet_data):
    results = []

    for wallet in wallet_data.get("wallets", []):
        chain = wallet.get("chain", "").lower()
        address = wallet.get("address", "").strip()

        if chain not in CHAINS:
            results.append({
                "chain": chain,
                "status": "UNSUPPORTED_CHAIN"
            })
            continue

        valid = validate_wallet_address(chain, address)

        results.append({
            "name": wallet.get("name", "My wallet"),
            "chain": CHAINS[chain],
            "address": address if valid else "",
            "status": (
                "ADDRESS_FORMAT_OK"
                if valid else "MISSING_OR_INVALID_ADDRESS"
            ),
            "balance_monitoring": "NOT_CONNECTED"
        })

    return results


def save_reports(opportunities, statuses, wallets):
    now = datetime.now(timezone.utc).isoformat()

    report = {
        "project": "U-5 AIRDROP HUNTER",
        "generated_at": now,
        "opportunities_found": len(opportunities),
        "opportunities": opportunities,
        "sources": statuses,
        "wallet_manager": {
            "supported_chains": list(CHAINS.keys()),
            "wallets": wallets
        },
        "security": {
            "private_keys_requested": False,
            "seed_phrases_requested": False,
            "automatic_wallet_connection": False,
            "automatic_transactions": False,
            "automatic_signing": False,
            "human_approval_required": True
        }
    }

    with open(
        os.path.join(REPORT_DIR, "latest.json"),
        "w", encoding="utf-8"
    ) as file:
        json.dump(report, file, indent=2, ensure_ascii=False)

    with open(
        os.path.join(REPORT_DIR, "latest.md"),
        "w", encoding="utf-8"
    ) as file:
        file.write("# U-5 AIRDROP HUNTER\n\n")
        file.write(f"Generated: {now}\n\n")
        file.write(
            f"Opportunities found: {len(opportunities)}\n\n"
        )

        file.write("## Source status\n\n")
        for source in statuses:
            file.write(
                f"- {source['name']}: {source['status']}\n"
            )
            if source.get("message"):
                file.write(f"  - {source['message']}\n")

        file.write("\n## Opportunities\n\n")
        for item in opportunities:
            file.write(f"### {item['title']}\n")
            file.write(f"- Source: {item['source']}\n")
            file.write(f"- Link: {item['url']}\n")
            file.write(f"- Eligibility: {item['eligibility']}\n")
            file.write("- Status: TO_REVIEW\n\n")

        file.write("## Wallet Manager\n\n")
        file.write("Supported networks: Ethereum, BNB Chain, ")
        file.write("Polygon, Arbitrum, Solana.\n\n")

        for wallet in wallets:
            file.write(
                f"- {wallet.get('name', 'Wallet')}: "
                f"{wallet['chain']} - {wallet['status']}\n"
            )
            if wallet.get("address"):
                file.write(f"  - Public address: {wallet['address']}\n")

        file.write("\n## Security\n")
        file.write("- No private keys or seed phrases stored.\n")
        file.write("- No automatic wallet connections.\n")
        file.write("- No automatic transactions or signatures.\n")
        file.write("- Human review required.\n")


def main():
    print("Starting U-5 AIRDROP HUNTER...")

    config = load_config()
    wallet_data = load_wallets()

    opportunities, statuses = scan_sources(config)
    wallets = wallet_report(wallet_data)

    save_reports(opportunities, statuses, wallets)

    print("Scan completed.")
    print("Opportunities:", len(opportunities))
    print("Wallets registered:", len(wallets))
    print("Reports saved in reports/")


if __name__ == "__main__":
    main()
