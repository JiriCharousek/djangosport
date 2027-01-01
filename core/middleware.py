import ipaddress
import threading
import time
from collections import defaultdict, deque

from django.http import HttpResponse, HttpResponseForbidden


# Agresivní AI/SEO crawlery, které pro veřejnou ligu nejsou potřeba.
# Googlebot a Bingbot tu schválně nejsou: řídí se robots.txt a úvodní
# stránka tak může zůstat dohledatelná ve vyhledávačích.
BLOCKED_BOT_MARKERS = (
    "gptbot",
    "chatgpt-user",
    "oai-searchbot",
    "claudebot",
    "claude-web",
    "anthropic-ai",
    "ccbot",
    "bytespider",
    "amazonbot",
    "meta-externalagent",
    "meta-externalfetcher",
    "ahrefsbot",
    "semrushbot",
    "mj12bot",
    "dotbot",
    "petalbot",
    "dataforseobot",
    "blexbot",
    "serpstatbot",
    "zoominfobot",
)

PUBLIC_PATH_MARKERS = (
    "/detail/",
    "/historie/",
    "/historie-nova/",
)

# Datacentrové rozsahy Google Cloudu. Odtud nechodí lidé z prohlížeče,
# ale crawlery, které se tváří jako hosté. Googlebot (66.249.*) tu
# schválně není, aby úvodní stránka zůstala dohledatelná ve vyhledávači.
BLOCKED_GOOGLE_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in ("34.0.0.0/8", "35.0.0.0/8", "136.70.0.0/16")
)

# Datacentrové rozsahy Tencent Cloudu, ověřené podle adres, které
# 1. ledna 2027 večer pomalu procházely soutěže jako hosté.
BLOCKED_TENCENT_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in (
        "43.128.0.0/10",
        "49.51.0.0/16",
        "142.86.0.0/16",
        "161.120.0.0/16",
        "170.106.0.0/16",
    )
)

BLOCKED_DATACENTER_NETWORKS = BLOCKED_GOOGLE_NETWORKS + BLOCKED_TENCENT_NETWORKS

RATE_LIMIT_REQUESTS = 20
RATE_LIMIT_WINDOW_SECONDS = 60


class BotAndRateLimitMiddleware:
    """Levně odmítne známé scrapery a omezí anonymní záplavu požadavků.

    Běží až po AuthenticationMiddleware, takže přihlášení hráči nejsou
    omezeni. Počítadlo je v paměti procesu; při více workerech je limit
    přibližný, ale jako ochrana proti crawl záplavě stačí a nic nestojí.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self._requests = defaultdict(deque)
        self._lock = threading.Lock()

    def __call__(self, request):
        user = getattr(request, "user", None)
        is_authenticated = bool(user and user.is_authenticated)

        if not is_authenticated:
            user_agent = request.META.get("HTTP_USER_AGENT", "").lower()
            if any(marker in user_agent for marker in BLOCKED_BOT_MARKERS):
                return HttpResponseForbidden(
                    "Automatizovaný přístup není povolen.",
                    content_type="text/plain; charset=utf-8",
                )

            # Datacentrové adresy Googlu a Tencentu na veřejné stránky nepouštíme.
            # Přihlášení a robots.txt zůstávají přístupné.
            if self._is_public_page(request.path) or request.path in ("/", "/kaminka/"):
                if self._is_blocked_google_ip(self._client_ip(request)):
                    return HttpResponseForbidden(
                        "Automatizovaný přístup není povolen.",
                        content_type="text/plain; charset=utf-8",
                    )

            if request.method in ("GET", "HEAD") and self._is_public_page(request.path):
                if not self._allow_request(self._client_ip(request)):
                    response = HttpResponse(
                        "Příliš mnoho požadavků, zkuste to prosím za chvíli.",
                        status=429,
                        content_type="text/plain; charset=utf-8",
                    )
                    response["Retry-After"] = str(RATE_LIMIT_WINDOW_SECONDS)
                    return response

        response = self.get_response(request)

        # Veřejné stránky se mění jen po zadání výsledku. Krátká cache
        # v prohlížeči/crawleru ušetří opakované výpočty tabulek a historie.
        if (
            not is_authenticated
            and request.method in ("GET", "HEAD")
            and response.status_code == 200
            and self._is_public_page(request.path)
        ):
            response["Cache-Control"] = "public, max-age=300"
            response["X-Robots-Tag"] = "noindex, nofollow"

        return response

    @staticmethod
    def _is_public_page(path):
        return any(marker in path for marker in PUBLIC_PATH_MARKERS)

    @staticmethod
    def _is_blocked_google_ip(client_ip):
        try:
            address = ipaddress.ip_address(client_ip)
        except ValueError:
            return False
        return any(address in network for network in BLOCKED_DATACENTER_NETWORKS)

    @staticmethod
    def _client_ip(request):
        forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded_for:
            return forwarded_for.split(",", 1)[0].strip()
        return request.META.get("REMOTE_ADDR", "unknown")

    def _allow_request(self, client_ip):
        now = time.monotonic()
        cutoff = now - RATE_LIMIT_WINDOW_SECONDS
        with self._lock:
            timestamps = self._requests[client_ip]
            while timestamps and timestamps[0] < cutoff:
                timestamps.popleft()
            if len(timestamps) >= RATE_LIMIT_REQUESTS:
                return False
            timestamps.append(now)

            # Občasné uklizení prázdných záznamů, ať slovník neroste věčně.
            if len(self._requests) > 10000:
                empty = [ip for ip, values in self._requests.items() if not values]
                for ip in empty:
                    del self._requests[ip]
            return True
