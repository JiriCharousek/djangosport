import json
import logging
import os
from collections import Counter
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone


logger = logging.getLogger(__name__)
STATS_DIR = settings.BASE_DIR / "database" / "traffic_stats"


def record_competition_view(user, soutez):
    """Append one successful competition-page view without touching the DB."""
    timestamp = timezone.localtime(timezone.now())
    event = {
        "timestamp": timestamp.isoformat(),
        "user_id": user.pk,
        "username": user.get_username(),
        "competition_id": soutez.pk,
        "competition_slug": soutez.slug,
        "competition_name": soutez.nazev,
    }
    try:
        STATS_DIR.mkdir(parents=True, exist_ok=True)
        path = STATS_DIR / f"views-{timestamp:%Y-%m}.jsonl"
        payload = (json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        file_descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(file_descriptor, payload)
        finally:
            os.close(file_descriptor)
    except OSError:
        # A statistics write must never make the competition page unavailable.
        logger.exception("Nepodařilo se zapsat statistiku návštěvy soutěže.")


def get_traffic_stats(days=30):
    cutoff = timezone.now() - timedelta(days=days)
    by_competition = Counter()
    by_user = Counter()
    by_day = Counter()
    active_user_ids = set()
    total_views = 0

    if not STATS_DIR.exists():
        return {
            "days": days,
            "total_views": 0,
            "unique_users": 0,
            "competition_rows": [],
            "user_rows": [],
            "daily_rows": [],
        }

    for path in sorted(STATS_DIR.glob("views-*.jsonl")):
        try:
            with path.open("r", encoding="utf-8") as event_file:
                for line in event_file:
                    try:
                        event = json.loads(line)
                        viewed_at = datetime.fromisoformat(event["timestamp"])
                        if timezone.is_naive(viewed_at):
                            viewed_at = timezone.make_aware(viewed_at)
                        if viewed_at < cutoff:
                            continue
                        username = str(event.get("username") or "Neznámý uživatel")
                        user_id = event.get("user_id", username)
                        competition = str(
                            event.get("competition_name")
                            or event.get("competition_slug")
                            or "Neznámá soutěž"
                        )
                        total_views += 1
                        active_user_ids.add(user_id)
                        by_competition[competition] += 1
                        by_user[username] += 1
                        by_day[timezone.localtime(viewed_at).date().isoformat()] += 1
                    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                        continue
        except OSError:
            logger.exception("Nepodařilo se přečíst soubor statistik %s.", path)

    return {
        "days": days,
        "total_views": total_views,
        "unique_users": len(active_user_ids),
        "competition_rows": [
            {"name": name, "views": count}
            for name, count in by_competition.most_common()
        ],
        "user_rows": [
            {"name": name, "views": count}
            for name, count in by_user.most_common()
        ],
        "daily_rows": [
            {"date": day, "views": by_day[day]}
            for day in sorted(by_day, reverse=True)
        ],
    }
