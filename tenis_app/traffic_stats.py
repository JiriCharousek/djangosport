import ipaddress
import json
import logging
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone


logger = logging.getLogger(__name__)
STATS_DIR = settings.BASE_DIR / "database" / "traffic_stats"


BOT_MARKERS = (
    "bot", "crawler", "spider", "slurp", "headless", "python-requests",
    "curl/", "wget/", "gptbot", "claudebot", "ccbot", "bytespider",
    "ahrefs", "semrush", "mj12", "dotbot", "petalbot", "amazonbot",
)


# Známé datacentrové rozsahy poznáme bez dotazu ven. Člověk z prohlížeče
# odtud nechodí, takže je to spolehlivý příznak crawlera.
KNOWN_NETWORKS = (
    ("34.0.0.0/8", "Google Cloud", ""),
    ("35.0.0.0/8", "Google Cloud", ""),
    ("136.70.0.0/16", "Google", ""),
    ("57.141.0.0/16", "Meta", ""),
    ("69.63.176.0/20", "Meta", ""),
    ("31.13.0.0/16", "Meta", ""),
    ("157.240.0.0/16", "Meta", ""),
    ("40.0.0.0/8", "Microsoft Azure", ""),
    ("52.0.0.0/8", "Amazon AWS", ""),
    ("54.0.0.0/8", "Amazon AWS", ""),
    ("43.128.0.0/10", "Tencent Cloud", ""),
    ("49.51.0.0/16", "Tencent Cloud", ""),
    ("142.86.0.0/16", "Tencent Cloud", ""),
    ("161.120.0.0/16", "Tencent Cloud", ""),
    ("170.106.0.0/16", "Tencent Cloud", ""),
    ("104.16.0.0/12", "Cloudflare", ""),
    ("172.64.0.0/13", "Cloudflare", ""),
)
MAX_IP_LOOKUPS = 40


def _known_network(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return None
    for network, provider, country in KNOWN_NETWORKS:
        if address in ipaddress.ip_network(network):
            return {"provider": provider, "country": country, "datacenter": True}
    return None


def _load_ip_cache():
    try:
        return json.loads((STATS_DIR / "ip-info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_ip_cache(cache):
    try:
        STATS_DIR.mkdir(parents=True, exist_ok=True)
        (STATS_DIR / "ip-info.json").write_text(
            json.dumps(cache, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        logger.exception("Nepodařilo se uložit cache informací o IP adresách.")


def _lookup_ip(ip):
    """Provider and country for one IP via ipwho.is, empty dict on failure."""
    try:
        request = urllib.request.Request(
            f"https://ipwho.is/{ip}",
            headers={"User-Agent": "sportadmin-stats/1.0"},
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            data = json.loads(response.read().decode("utf-8"))
        if not data.get("success", True):
            return {}
        connection = data.get("connection") or {}
        provider = connection.get("isp") or connection.get("org") or ""
        return {
            "provider": provider,
            "country": data.get("country_code") or data.get("country") or "",
            "datacenter": False,
        }
    except Exception:
        return {}


def get_ip_info(ips):
    """Map IP -> {provider, country, datacenter}, cached on disk.

    Známé datacentrové rozsahy se poznají lokálně, ostatní adresy se
    jednou zeptají služby ipwho.is a výsledek se uloží do cache, takže
    se každá adresa posílá ven nejvýš jednou.
    """
    cache = _load_ip_cache()
    result = {}
    to_lookup = []
    for ip in ips:
        if not ip or ip in result:
            continue
        known = _known_network(ip)
        if known:
            result[ip] = known
        elif ip in cache:
            result[ip] = cache[ip]
        elif len(to_lookup) < MAX_IP_LOOKUPS:
            to_lookup.append(ip)
            result[ip] = {}
        else:
            result[ip] = {}
    if to_lookup:
        with ThreadPoolExecutor(max_workers=8) as pool:
            for ip, info in zip(to_lookup, pool.map(_lookup_ip, to_lookup)):
                result[ip] = info
                if info:
                    cache[ip] = info
        _save_ip_cache(cache)
    return result


def _client_ip(request):
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def record_competition_view(request, soutez):
    """Append one successful competition-page view without touching the DB."""
    user = request.user
    timestamp = timezone.localtime(timezone.now())
    user_agent = request.META.get("HTTP_USER_AGENT", "")[:300]
    event = {
        "timestamp": timestamp.isoformat(),
        "user_id": user.pk,
        "username": user.get_username(),
        "competition_id": soutez.pk,
        "competition_slug": soutez.slug,
        "competition_name": soutez.nazev,
    }
    if not user.is_authenticated:
        # IP a User-Agent ukládáme jen u hostů, aby šlo poznat boty
        # a opakované přístupy z jedné adresy.
        event["ip"] = _client_ip(request)
        event["user_agent"] = user_agent
        event["is_bot"] = any(marker in user_agent.lower() for marker in BOT_MARKERS)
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


def get_traffic_stats(days=30, selected_day=None):
    cutoff = timezone.now() - timedelta(days=days)
    by_competition = Counter()
    by_user = Counter()
    by_day = Counter()
    by_anonymous_ip = Counter()
    anonymous_bot_views = 0
    anonymous_human_views = 0
    active_user_ids = set()
    anonymous_ips = set()
    total_views = 0
    recent_events = []

    if not STATS_DIR.exists():
        return {
            "days": days,
            "total_views": 0,
            "unique_users": 0,
            "competition_rows": [],
            "user_rows": [],
            "daily_rows": [],
            "anonymous_ip_rows": [],
            "anonymous_ips": 0,
            "anonymous_bot_views": 0,
            "anonymous_human_views": 0,
            "selected_day": selected_day,
            "recent_rows": [],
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
                        event_day = timezone.localtime(viewed_at).date().isoformat()
                        by_day[event_day] += 1
                        if selected_day and event_day != selected_day:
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
                        if not event.get("username"):
                            ip = str(event.get("ip") or "bez IP (starší záznam)")
                            by_anonymous_ip[ip] += 1
                            if event.get("ip"):
                                anonymous_ips.add(ip)
                            if event.get("is_bot"):
                                anonymous_bot_views += 1
                            elif event.get("ip"):
                                anonymous_human_views += 1
                        by_competition[competition] += 1
                        by_user[username] += 1
                        recent_events.append({
                            "viewed_at": timezone.localtime(viewed_at),
                            "who": event.get("username") or event.get("ip") or "Neznámý uživatel",
                            "ip": event.get("ip") or "",
                            "is_anonymous": not event.get("username"),
                            "is_bot": bool(event.get("is_bot")),
                            "competition": competition,
                        })
                    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
                        continue
        except OSError:
            logger.exception("Nepodařilo se přečíst soubor statistik %s.", path)

    recent_rows = sorted(
        recent_events, key=lambda row: row["viewed_at"], reverse=True
    )[:200]
    anonymous_ip_rows = [
        {"ip": ip, "views": count}
        for ip, count in by_anonymous_ip.most_common(30)
    ]
    ip_info = get_ip_info(
        [row["ip"] for row in anonymous_ip_rows]
        + [row["ip"] for row in recent_rows if row["ip"]]
    )
    for row in anonymous_ip_rows:
        info = ip_info.get(row["ip"]) or {}
        row["provider"] = info.get("provider", "")
        row["country"] = info.get("country", "")
        row["datacenter"] = bool(info.get("datacenter"))
    for row in recent_rows:
        info = ip_info.get(row["ip"]) or {}
        row["provider"] = info.get("provider", "")
        row["country"] = info.get("country", "")
        row["datacenter"] = bool(info.get("datacenter"))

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
        "anonymous_ip_rows": anonymous_ip_rows,
        "anonymous_ips": len(anonymous_ips),
        "anonymous_bot_views": anonymous_bot_views,
        "anonymous_human_views": anonymous_human_views,
        "selected_day": selected_day,
        "recent_rows": recent_rows,
    }
