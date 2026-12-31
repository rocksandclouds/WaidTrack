from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Konfiguration über `.env` bzw. Umgebungsvariablen mit Präfix `WAIDTRACK_`."""

    model_config = SettingsConfigDict(env_prefix="WAIDTRACK_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    # Leer = SQLite in data_dir/waidtrack.db
    database_url: str = ""
    host: str = "0.0.0.0"
    port: int = 8080
    # Gebautes Frontend (Vite-Ausgabe). Leer = waidtrack/web/dist im Paket
    frontend_dir: Path | None = None
    backup_keep_days: int = 14

    # Öffentliche Adresse (https://…). Gesetzt = Anfragen mit anderem Host werden abgelehnt.
    public_url: str = ""
    # Nur diesen Adressen (IP/CIDR, mit Komma getrennt) wird X-Forwarded-For geglaubt – NIE "*",
    # sonst lässt sich die Login-Sperre mit erfundenen Adressen umgehen.
    trusted_proxies: str = "127.0.0.1"
    # Nur zum Entwickeln: Cookie auch ohne HTTPS
    insecure_cookies: bool = False
    api_docs: bool = False
    session_idle_days: int = 14
    session_max_days: int = 60

    @property
    def db_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{(self.data_dir / 'waidtrack.db').resolve()}"

    @property
    def dist_dir(self) -> Path:
        return self.frontend_dir or Path(__file__).parent / "web" / "dist"

    @property
    def public_host(self) -> str:
        return (urlsplit(self.public_url).hostname or "").lower()

    @property
    def cookie_name(self) -> str:
        # __Host-: der Browser erzwingt Secure, Path=/ und keine Domain
        return "waidtrack" if self.insecure_cookies else "__Host-waidtrack"


@lru_cache
def get_settings() -> Settings:
    return Settings()
