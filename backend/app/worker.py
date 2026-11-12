"""Cykliczne scrapowanie. Uruchamiane jako osobny kontener (`python -m app.worker`)."""

import logging
import time

from app.config import get_settings
from app.db import SessionLocal
from app.pipeline import run_scrape

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("worker")


def main() -> None:
    interval = get_settings().scrape_interval_minutes * 60
    while True:
        started = time.monotonic()
        try:
            stats = run_scrape(SessionLocal)
            log.info("Przebieg zakończony: %s", stats)
        except Exception:
            log.exception("Przebieg nie powiódł się")
        time.sleep(max(60, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
