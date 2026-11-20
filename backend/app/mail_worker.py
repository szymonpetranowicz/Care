"""Cykliczne sprawdzanie poczty (`python -m app.mail_worker`). Bez konfiguracji IMAP tylko czeka."""

import logging
import time

from app.config import get_settings
from app.db import SessionLocal
from app.mail_ingest import MailError, check_mailbox

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("mail")


def main() -> None:
    s = get_settings()
    if not s.imap_enabled:
        log.info("IMAP_ENABLED=false – poczta wyłączona (włącz w .env i zrestartuj kontener mail)")
    while True:
        if s.imap_enabled:
            try:
                check_mailbox(SessionLocal)
            except MailError as exc:
                log.warning("%s", exc)
            except Exception:
                log.exception("Sprawdzanie poczty nie powiodło się")
        time.sleep(max(60, s.imap_poll_minutes * 60))


if __name__ == "__main__":
    main()
