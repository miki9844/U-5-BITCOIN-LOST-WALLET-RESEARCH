
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MISSIONS_FILE = ROOT / "missions.json"
REPORT_FILE = ROOT / "reports" / "latest.json"


def load_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise RuntimeError(f"Impossibile leggere {path}: {error}") from error


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )


def mission_id(lead):
    value = lead.get("url") or lead.get("title", "")
    return hashlib.sha256(
        value.strip().lower().encode("utf-8")
    ).hexdigest()[:16]


def sync_missions():
    data = load_json(MISSIONS_FILE, {
        "project": "U-5 AIRDROP HUNTER",
        "version": "1.0",
        "missions": [],
        "rules": {}
    })
    report = load_json(REPORT_FILE, {"opportunities": [], "leads": []})

    leads = report.get("opportunities") or report.get("leads") or []
    existing = {
        item.get("id"): item
        for item in data.get("missions", [])
        if item.get("id")
    }

    added = 0
    updated = 0
    now = datetime.now(timezone.utc).isoformat()

    for lead in leads:
        if not isinstance(lead, dict):
            continue

        mid = mission_id(lead)
        if mid in existing:
            mission = existing[mid]
            mission["last_seen_at"] = now
            mission["title"] = lead.get("title") or mission.get("title", "Untitled")
            mission["url"] = lead.get("url") or mission.get("url", "")
            mission["source"] = lead.get("source") or mission.get("source", "")
            updated += 1
            continue

        mission = {
            "id": mid,
            "title": lead.get("title", "Untitled"),
            "url": lead.get("url", ""),
            "description": lead.get("description", ""),
            "source": lead.get("source", ""),
            "published": lead.get("published", ""),
            "score": lead.get("score", 0),
            "budget_eur": lead.get("budget_eur", 0),
            "status": "NEW",
            "verification": "NOT_VERIFIED",
            "human_action_required": True,
            "created_at": now,
            "last_seen_at": now
        }
        data["missions"].append(mission)
        existing[mid] = mission
        added += 1

    save_json(MISSIONS_FILE, data)

    print(f"Opportunita lette dal report: {len(leads)}")
    print(f"Nuove missioni aggiunte: {added}")
    print(f"Missioni gia presenti aggiornate: {updated}")
    print(f"Missioni totali: {len(data['missions'])}")


def list_missions():
    data = load_json(MISSIONS_FILE, {"missions": []})
    missions = data.get("missions", [])

    if not missions:
        print("Nessuna missione registrata.")
        return

    for mission in missions:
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
