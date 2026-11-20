"""Powiadomienia mailowe z OLX / Allegro (obserwowane wyszukiwania) → kolejka "Nowe", okazje, ceny rynkowe.

Skrzynka czytana przez IMAP **tylko do odczytu** (BODY.PEEK – maile nie są oznaczane jako przeczytane,
niczego nie wysyłamy ani nie usuwamy). Analizujemy wyłącznie maile od nadawców z IMAP_SENDERS.
Dane logowania są tylko w .env na tym komputerze.
"""

import email
import imaplib
import logging
import re
from datetime import UTC, date, datetime, timedelta
from email.header import decode_header, make_header
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import unquote

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.models import ProcessedEmail
from app.results_ingest import Item, ingest_results

log = logging.getLogger(__name__)

OFFER_URL = re.compile(
    r"https?://(?:www\.)?(olx\.pl/d/oferta/[^\s\"'<>?#&]+|allegro\.pl/oferta/[^\s\"'<>?#&]+|"
    r"allegrolokalnie\.pl/oferta/[^\s\"'<>?#&]+)",
    re.IGNORECASE,
)
PRICE = re.compile(r"(\d[\d\s .]*(?:,\d{1,2})?)\s*zł", re.IGNORECASE)


class MailError(RuntimeError):
    pass


def offer_url(href: str) -> str | None:
    """Adres oferty – także ukryty w linku śledzącym (zakodowany w parametrze, czasem kilkukrotnie)."""
    candidate = href or ""
    for _ in range(4):
        m = OFFER_URL.search(candidate)
        if m:
            path = m.group(1)
            if path.lower().startswith("olx.pl"):
                path = "www." + path
            return "https://" + path
        decoded = unquote(candidate)
        if decoded == candidate:
            return None
        candidate = decoded
    return None


def source_of(url: str) -> str:
    if "allegrolokalnie.pl" in url:
        return "allegro_lokalnie"
    return "allegro" if "allegro.pl" in url else "olx"


def _price(text: str) -> float | None:
    m = PRICE.search(text)
    if not m:
        return None
    n = float(re.sub(r"[\s .]", "", m.group(1)).replace(",", "."))
    return n if n > 0 else None


class _Collector(HTMLParser):
    """Zbiera linki (adres, tekst, alt i src obrazka) oraz cały tekst w kolejności – do szukania ceny obok linku."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[dict] = []
        self._a: dict | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self._a = {"href": a.get("href") or "", "text": [], "alt": None, "img": None, "pos": len(self.text)}
        elif tag == "img" and self._a is not None:
            self._a["alt"] = self._a["alt"] or a.get("alt")
            src = a.get("src") or ""
            if src.startswith("http") and not self._a["img"]:
                self._a["img"] = src
        elif tag in ("br", "p", "div", "tr", "td", "li"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag == "a" and self._a is not None:
            self._a["text"] = " ".join("".join(self._a["text"]).split())
            self._a["end"] = len(self.text)
            self.links.append(self._a)
            self._a = None

    def handle_data(self, data):
        self.text.append(data)
        if self._a is not None:
            self._a["text"].append(data)


def extract_offers(html: str) -> list[Item]:
    c = _Collector()
    c.feed(html)
    by_url: dict[str, dict] = {}
    for link in c.links:
        url = offer_url(link["href"])
        if not url:
            continue
        o = by_url.setdefault(url, {"titles": [], "photo": None, "after": ""})
        o["titles"] += [t for t in (link["text"], link["alt"]) if t]
        o["photo"] = o["photo"] or link["img"]
        # cena: w tekście linku albo tuż za nim (kafelek w mailu)
        o["after"] += " " + link["text"] + " " + "".join(c.text[link["end"] : link["end"] + 40])[:300]
    items = []
    for url, o in by_url.items():
        titles = [t for t in o["titles"] if len(t) >= 5 and not PRICE.fullmatch(t.strip())]
        if not titles:
            continue
        title = max(titles, key=len)[:300]
        items.append(Item(url=url, title=title, price_pln=_price(o["after"]), photo=o["photo"]))
    return items


def extract_offers_text(text: str) -> list[Item]:
    """Mail bez HTML: adres oferty w osobnej linii, tytuł w linii wyżej."""
    lines = [ln.strip() for ln in text.splitlines()]
    items = []
    for i, ln in enumerate(lines):
        url = offer_url(ln)
        if url:
            title = next(
                (
                    lines[j]
                    for j in range(i - 1, max(-1, i - 4), -1)
                    if len(lines[j]) >= 5 and not PRICE.fullmatch(lines[j]) and not offer_url(lines[j])
                ),
                "",
            )
            if title:
                items.append(Item(url=url, title=title[:300], price_pln=_price(" ".join(lines[i - 2 : i + 2]))))
    return items


def _header(msg: Message, name: str) -> str:
    return str(make_header(decode_header(msg.get(name, ""))))


def _body(msg: Message) -> tuple[str | None, str | None]:
    html = text = None
    for part in msg.walk() if msg.is_multipart() else [msg]:
        ctype = part.get_content_type()
        if ctype not in ("text/html", "text/plain") or part.get_filename():
            continue
        payload = part.get_payload(decode=True) or b""
        content = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        if ctype == "text/html" and html is None:
            html = content
        elif ctype == "text/plain" and text is None:
            text = content
    return html, text


def process_message(session: Session, raw: bytes) -> dict:
    """Jeden mail (RFC 822) → kolejka. Zwraca statystyki (pusty słownik, jeśli mail był już przetworzony)."""
    msg = email.message_from_bytes(raw)
    message_id = (msg.get("Message-ID") or "").strip() or f"no-id:{hash(raw)}"
    if session.scalar(select(ProcessedEmail).where(ProcessedEmail.message_id == message_id)):
        return {}
    subject, sender = _header(msg, "Subject"), _header(msg, "From")
    html, text = _body(msg)
    items = extract_offers(html) if html else []
    if not items and text:
        items = extract_offers_text(text)
    totals: dict = {"offers": len(items)}
    by_source: dict[str, list[Item]] = {}
    for it in items:
        by_source.setdefault(source_of(it.url), []).append(it)
    for source, group in by_source.items():
        stats, _ = ingest_results(session, source, group, context=subject, origin="email")
        for k, v in stats.items():
            totals[k] = totals.get(k, 0) + v
    try:
        received = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
    except (TypeError, ValueError):
        received = None
    session.add(ProcessedEmail(
        message_id=message_id[:255], sender=sender[:255], subject=subject[:500], received_at=received,
        offers=len(items), new=totals.get("new", 0), deals=totals.get("deals", 0),
    ))
    return totals


def _sender_ok(sender: str) -> bool:
    s = sender.lower()
    return any(dom in s for dom in get_settings().imap_senders)


def check_mailbox(session_factory: sessionmaker, days: int | None = None) -> dict:
    s = get_settings()
    if not (s.imap_enabled and s.imap_user and s.imap_password):
        raise MailError("Poczta nie jest skonfigurowana (IMAP_ENABLED, IMAP_USER, IMAP_PASSWORD w .env)")
    since = (date.today() - timedelta(days=days or s.imap_days)).strftime("%d-%b-%Y")
    summary = {"checked": 0, "relevant": 0, "processed": 0, "new": 0, "deals": 0, "market": 0, "parts": 0}
    try:
        with imaplib.IMAP4_SSL(s.imap_host, s.imap_port, timeout=60) as imap:
            imap.login(s.imap_user, s.imap_password)
            typ, _ = imap.select(s.imap_folder, readonly=True)  # tylko odczyt
            if typ != "OK":
                raise MailError(f"Brak folderu {s.imap_folder}")
            _, data = imap.search(None, f"(SINCE {since})")
            ids = data[0].split() if data and data[0] else []
            for num in ids:
                summary["checked"] += 1
                _, hdr = imap.fetch(num, "(BODY.PEEK[HEADER.FIELDS (FROM)])")
                sender = _header(email.message_from_bytes(hdr[0][1]), "From") if hdr and hdr[0] else ""
                if not _sender_ok(sender):
                    continue
                summary["relevant"] += 1
                _, msg_data = imap.fetch(num, "(BODY.PEEK[])")
                raw = msg_data[0][1]
                with session_factory() as session:
                    stats = process_message(session, raw)
                    session.commit()
                if stats:
                    summary["processed"] += 1
                    for k in ("new", "deals", "market", "parts"):
                        summary[k] += stats.get(k, 0)
    except imaplib.IMAP4.error as exc:
        raise MailError(f"Błąd IMAP (sprawdź login / hasło aplikacji): {exc}") from exc
    except OSError as exc:
        raise MailError(f"Brak połączenia z {s.imap_host}: {exc}") from exc
    summary["at"] = datetime.now(UTC).isoformat()
    log.info("Poczta: %s", summary)
    return summary
