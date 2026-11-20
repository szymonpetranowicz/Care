"""Wyszukiwanie części do naprawy: "A1989 ekran" → ogłoszenia części + egzemplarze-dawcy z bazy.

Trzy źródła:
- ogłoszenia samych części (Listing.kind == "part"), model odczytany z tytułu,
- całe egzemplarze z bazy, w których ta część jest sprawna (dopasowanie dawców z donors.py),
- części zauważone na listach wyników (PendingListing.kind == "part"), jeszcze nieotwarte.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.donors import PART_NAMES, Unit, inventory, part_value
from app.extraction.rules import extract_with_rules, part_types
from app.knowledge.catalog import load_catalog
from app.models import Listing, PendingListing


def parse_query(q: str) -> tuple[str | None, str | None, str | None]:
    """'A1989 ekran' → (model_key, a_number, część)."""
    d = extract_with_rules(q, "")
    types = part_types(q)
    part = next((t for t in types if t in PART_NAMES), None)
    return d.model_key, d.a_number, part


def _compat(a_query: str | None, a_offer: str | None) -> tuple[int, str]:
    """(ranga, opis zgodności) – niższa ranga = lepsze dopasowanie."""
    if a_query and a_offer:
        if a_query == a_offer:
            return 0, f"ten sam numer {a_offer}"
        return 2, f"inny numer A ({a_offer}) – sprawdź zgodność części"
    return 1, "ten sam model – numer A potwierdź u sprzedającego"


def find_parts(
    session: Session,
    model_key: str,
    part: str,
    a_number: str | None = None,
    exclude_id: int | None = None,
    limit: int = 50,
) -> dict:
    catalog = load_catalog()
    model = catalog.by_key(model_key)
    offers, donors, pending = [], [], []

    # 1) ogłoszenia samych części
    rows = session.scalars(
        select(Listing)
        .where(Listing.kind == "part", Listing.status.in_(("active", "bought")))
        .options(selectinload(Listing.device), selectinload(Listing.stored_photos))
    ).all()
    for r in rows:
        if r.id == exclude_id or not r.device or r.device.model_key != model_key:
            continue
        types = part_types(r.title)
        if part not in types and types[:1] != ["mixed"]:  # zestaw części tylko gdy to główny typ
            continue
        rank, compat = _compat(a_number, r.device.a_number)
        offers.append({
            "kind": "part_listing", "id": r.id, "title": r.title, "url": r.url, "price_pln": _f(r.price_pln),
            "a_number": r.device.a_number, "compat": compat, "rank": rank,
            "note": "zestaw części – sprawdź, czy jest ta część" if part not in types else None,
            "photo": f"/photos/{r.stored_photos[0].id}" if r.stored_photos else None,
            "status": r.status, "last_seen_at": r.last_seen_at,
        })

    # 2) całe egzemplarze, które mogą oddać tę część
    rows = session.scalars(
        select(Listing)
        .where(Listing.kind == "device", Listing.status.in_(("active", "bought")))
        .options(selectinload(Listing.device), selectinload(Listing.stored_photos))
    ).all()
    for r in rows:
        d = r.device
        if r.id == exclude_id or not d or d.model_key != model_key:
            continue
        unit = Unit(
            id=r.id, title=r.title, model_key=d.model_key, a_number=d.a_number, faults=list(d.faults),
            icloud_lock=d.icloud_lock, price=_f(r.price_pln), url=r.url,
        )
        item = next((i for i in inventory(unit, catalog) if i["part"] == part), None)
        if not item or item["status"] not in ("ok", "unknown", "check"):
            continue
        rank, compat = _compat(a_number, d.a_number)
        donors.append({
            "kind": "donor", "id": r.id, "title": r.title, "url": r.url, "price_pln": unit.price,
            "a_number": d.a_number, "compat": compat, "rank": rank + (0 if item["status"] == "ok" else 1),
            "part_status": item["status"], "note": item["note"],
            "photo": f"/photos/{r.stored_photos[0].id}" if r.stored_photos else None,
            "status": r.status, "bought": r.status == "bought",
        })

    # 3) części z list wyników (jeszcze nie w Care)
    known = select(Listing.url).where(Listing.url.is_not(None))
    for p in session.scalars(
        select(PendingListing).where(PendingListing.kind == "part", PendingListing.url.not_in(known))
    ).all():
        dev = extract_with_rules(p.title, "")
        if dev.model_key != model_key:
            continue
        types = part_types(p.title)
        if part not in types and types[:1] != ["mixed"]:  # zestaw części tylko gdy to główny typ
            continue
        rank, compat = _compat(a_number, dev.a_number)
        pending.append({
            "kind": "pending_part", "id": p.id, "title": p.title, "url": p.url, "price_pln": p.price_pln,
            "a_number": dev.a_number, "compat": compat, "rank": rank, "photo": p.photo_url,
            "note": "zestaw części – sprawdź, czy jest ta część" if part not in types else None,
        })

    def order(x):
        return (x["rank"], x["price_pln"] if x["price_pln"] is not None else 1e9)

    value = part_value(model, part, catalog)
    return {
        "model_key": model_key,
        "model_name": model.name if model else model_key,
        "a_numbers": list(model.a_numbers) if model else [],
        "part": part,
        "part_name": PART_NAMES.get(part, part),
        "part_value_min": round(value[0]) if value else None,
        "part_value_max": round(value[1]) if value else None,
        "offers": sorted(offers, key=order)[:limit],
        "donors": sorted(donors, key=order)[:limit],
        "pending": sorted(pending, key=order)[:limit],
    }


def _f(v) -> float | None:
    return float(v) if v is not None else None
