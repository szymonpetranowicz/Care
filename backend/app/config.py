from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Cała konfiguracja przez zmienne środowiskowe (12-factor) – ułatwia późniejszą migrację do chmury."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://care:care@127.0.0.1:5432/care"

    # LLM (Ollama lokalnie; adres można podmienić na zdalny endpoint)
    llm_enabled: bool = True
    ollama_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen3:14b"
    llm_timeout_seconds: float = 120.0

    # Model wizyjny (analiza zdjęć: numer A z obudowy, widoczne uszkodzenia)
    vision_enabled: bool = True
    vision_model: str = "qwen2.5vl:7b"
    vision_max_photos: int = 8
    vision_timeout_seconds: float = 180.0

    # Scraping – celowo wolno i jawnie
    scraper_user_agent: str = "CareBot/0.1 (private hobby project; low request rate)"
    scrape_delay_seconds: float = 4.0
    scrape_interval_minutes: int = 60
    scrape_max_pages_per_query: int = 3
    scrape_queries: list[str] = [
        "macbook uszkodzony",
        "macbook na części",
        "macbook zalany",
        "macbook nie włącza się",
        "macbook zbity ekran",
    ]

    # Poczta z powiadomieniami OLX / Allegro (IMAP, tylko odczyt)
    imap_enabled: bool = False
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""  # w Gmailu: hasło aplikacji (wymaga weryfikacji dwuetapowej)
    imap_folder: str = "INBOX"
    imap_poll_minutes: int = 15
    imap_days: int = 7  # ile dni wstecz przeglądać
    imap_senders: list[str] = ["olx.pl", "allegro.pl", "allegrolokalnie.pl"]

    # Zdjęcia (lokalny katalog; w kontenerze wolumen /data/photos)
    photos_dir: str = "./data/photos"

    # Ekonomia
    hourly_rate_pln: float = 50.0
    shipping_cost_pln: float = 25.0
    min_profit_pln: float = 200.0  # próg "warto kupić" dla środka przedziału zysku


@lru_cache
def get_settings() -> Settings:
    return Settings()
