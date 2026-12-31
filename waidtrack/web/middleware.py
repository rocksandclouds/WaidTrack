from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..config import Settings

SAFE = {"GET", "HEAD", "OPTIONS"}
MAX_BODY = 12_000_000

# Kartenkacheln und Bilder kommen direkt im Browser von diesen Servern (siehe frontend/src/core/map.ts)
TILES = (
    "https://tile.openstreetmap.org https://*.tile.opentopomap.org https://server.arcgisonline.com "
    "https://*.bayernwolke.de https://geoservices.bayern.de"
)
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    # Svelte und Leaflet setzen style-Attribute
    "style-src 'self' 'unsafe-inline'",
    f"img-src 'self' data: blob: {TILES}",
    "font-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])
HEADERS = {
    "Content-Security-Policy": CSP,
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    # nicht "no-referrer": die OSM-Kachelserver verlangen einen Referer
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "geolocation=(self), camera=(self), microphone=(), payment=(), usb=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class SecurityMiddleware:
    """Host-Prüfung, CSRF-Schutz, Größenlimit und Sicherheits-Header"""

    def __init__(self, app, settings: Settings):
        self.app = app
        self.public_host = settings.public_host

    def _reject(self, request: Request) -> JSONResponse | None:
        if self.public_host and request.url.path != "/api/health":
            if (request.url.hostname or "").lower() not in (self.public_host, "localhost", "127.0.0.1"):
                return JSONResponse({"detail": "Unbekannter Host"}, 421)
        if request.method in SAFE:
            return None
        # Der eigene Header erzwingt bei fremden Seiten einen CORS-Preflight, der hier immer scheitert
        if request.headers.get("x-waidtrack") != "1" or request.headers.get("sec-fetch-site", "same-origin") != "same-origin":
            return JSONResponse({"detail": "Anfrage von fremder Seite abgelehnt"}, 403)
        length = request.headers.get("content-length")
        if length is None and "transfer-encoding" in request.headers:
            return JSONResponse({"detail": "Content-Length fehlt"}, 411)
        if length is not None and (not length.isdigit() or int(length) > MAX_BODY):
            return JSONResponse({"detail": "Anfrage zu groß"}, 413)
        return None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for key, value in HEADERS.items():
                    headers[key] = value
                if scope["path"].startswith("/api/") and "cache-control" not in headers:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        response = self._reject(Request(scope))
        await (response or self.app)(scope, receive, send_with_headers)
