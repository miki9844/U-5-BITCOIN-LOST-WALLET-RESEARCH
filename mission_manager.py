
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
MISSIONS_FILE = ROOT / "missions.json"
REPORT_FILE = ROOT / "reports" / "latest.json"


def load_json(path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )


def mission_id(lead):
    value = lead.get("url") or lead.get("title", "")
    return hashlib.sha256(
        value.lower().encode("utf-8")
    ).hexdigest()[:16]


def sync_missions():
    data = load_json(MISSIONS_FILE, {
        "project": "U-5 AIRDROP HUNTER",
        "version": "1.0",
        "missions": [],
        "rules": {}
    })

    report = load_json(REPORT_FILE, {"leads": []})

    existing = {
        item.get("id"): item
        for item in data.get("missions", [])
    }

    added = 0

    for lead in report.get("leads", []):
        mid = mission_id(lead)

        if mid in existing:
            continue

        mission = {
            "id": mid,
            "title": lead.get("title", "Untitled"),
            "url": lead.get("url", ""),
            "source": lead.get("source", ""),
            "score": lead.get("score", 0),
            "status": "NEW",
            "verification": "NOT_VERIFIED",
            "human_action_required": False,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat()
        }

        data["missions"].append(mission)
        added += 1

    save_json(MISSIONS_FILE, data)

    print(f"Nuove missioni aggiunte: {added}")
    print(f"Missioni totali: {len(data['missions'])}")


def list_missions():
    data = load_json(MISSIONS_FILE, {"missions": []})

    for mission in data.get("missions", []):
        print(
            mission.get("id"),
            "|",
            mission.get("status"),
            "|",
            mission.get("title")
        )


if __name__ == "__main__":
    import sys

    command = sys.argv[1] if len(sys.argv) > 1 else "sync"

    if command == "sync":
        sync_missions()
    elif command == "list":
        list_missions()
    else:
        print("Comandi disponibili: sync, list")
