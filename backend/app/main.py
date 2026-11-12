import hashlib
import logging
from datetime import UTC, datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit, urlunsplit

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.db import SessionLocal, get_session
from app.donors import PART_NAMES, Match, Unit, hardware, inventory, match, needed_parts, rank
from app.extraction.llm import extract_with_llm, merge
from app.extraction.rules import (
    extract_with_rules,
    is_buy_request,
    is_damage_search,
    is_mac_title,
    looks_like_damaged_mac,
    market_device,
)
from app.knowledge.catalog import load_catalog
from app.models import (
    Assessment,
    Listing,
    ListingPhoto,
    Outcome,
    PendingListing,
    ReferencePrice,
    SellerAnswer,
    SellerQuestion,
)
from app.photos import PhotoError, download_photos, save_photo, storage
from app.pipeline import ingest, process, rescore_model, run_scrape
from app.pricing import config_factor, reference_stats
from app.schemas import (
    AnswerIn,
    ListingPatchIn,
    ManualListingIn,
    NotesIn,
    OutcomeIn,
    PendingBatchIn,
    QuestionStatusIn,
    QueueAdvanceIn,
    RawListing,
    ReferencePriceIn,
)
from app.vision import VisionError, analyze_listing

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="I'll take care", version="0.1.0")
SessionDep = Annotated[Session, Depends(get_session)]


def normalize_url(url: str) -> str:
    """Ten sam link z innymi parametrami śledzącymi to wciąż to samo ogłoszenie."""
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _latest(listing: Listing) -> Assessment | None:
    return listing.assessments[0] if listing.assessments else None


def _price_change(listing: Listing) -> float | None:
    """Różnica między obecną a pierwszą zanotowaną ceną (ujemna = obniżka)."""
    prices = [float(s.price_pln) for s in listing.snapshots if s.price_pln is not None]
    if len(prices) < 2 or listing.price_pln is None:
        return None
    return float(listing.price_pln) - prices[0] or None


def _summary(listing: Listing) -> dict:
    a = _latest(listing)
    d = listing.device
    return {
        "id": listing.id,
        "source": listing.source,
        "url": listing.url,
        "title": listing.title,
        "price_pln": float(listing.price_pln) if listing.price_pln is not None else None,
        "price_change": _price_change(listing),
        "location": listing.location,
        "status": listing.status,
        "favorite": listing.favorite,
        "viewed_at": listing.viewed_at,
        # treść / cena zmieniła się od ostatniego przejrzenia
        "changed_since_view": bool(
            listing.viewed_at and listing.snapshots and listing.snapshots[-1].captured_at > listing.viewed_at
        ),
        "photo": f"/photos/{listing.stored_photos[0].id}" if listing.stored_photos else None,
        "model_key": d.model_key if d else None,
        "family": d.family if d else None,
        "faults": d.faults if d else [],
        "icloud_lock": d.icloud_lock if d else "unknown",
        "verdict": a.verdict if a else None,
        "difficulty": a.difficulty if a else None,
        "confidence": a.confidence if a else None,
        "expected_profit_min": a.expected_profit_min if a else None,
        "expected_profit_max": a.expected_profit_max if a else None,
        "posted_at": listing.posted_at,
        "first_seen_at": listing.first_seen_at,
    }


def _load(session: Session, listing_id: int) -> Listing:
    listing = session.get(Listing, listing_id)
    if listing is None:
        raise HTTPException(404, "Nie ma takiego ogłoszenia")
    return listing


@app.get("/health")
def health(session: SessionDep):
    session.execute(text("select 1"))
    return {"status": "ok"}


@app.get("/listings")
def list_listings(
    session: SessionDep,
    verdict: str | None = None,
    difficulty: str | None = None,
    sort: Literal["profit", "easy", "posted", "seen"] = "profit",
    status: Literal["active", "bought", "archived", "favorites", "all"] = "active",
    limit: int = 50,
    offset: int = 0,
):
    query = select(Listing).options(
        selectinload(Listing.assessments),
        selectinload(Listing.device),
        selectinload(Listing.stored_photos),
        selectinload(Listing.snapshots),
    )
    if status == "favorites":  # ulubione z każdego statusu
        query = query.where(Listing.favorite.is_(True))
    elif status == "archived":  # archiwum = ręcznie ukryte + zniknięte ze źródła
        query = query.where(Listing.status.in_(("archived", "gone")))
    elif status != "all":
        query = query.where(Listing.status == status)
    listings = session.scalars(query).all()
    rows = [_summary(item) for item in listings]
    if verdict:
        rows = [r for r in rows if r["verdict"] == verdict]
    if difficulty:
        rows = [r for r in rows if r["difficulty"] == difficulty]
    if sort == "profit":
        rows.sort(key=lambda r: (r["expected_profit_max"] is None, -(r["expected_profit_max"] or 0)))
    elif sort == "easy":
        # najłatwiejsze naprawy pierwsze; nieznana trudność i blokady na końcu; w obrębie trudności – zysk
        rank = {"low": 0, "medium": 1, "high": 2, "unknown": 3, "blocked": 4, None: 5}
        rows.sort(key=lambda r: (rank.get(r["difficulty"], 5), -(r["expected_profit_max"] or -1e9)))
    else:
        # najnowsze pierwsze; ogłoszenia bez daty wystawienia na końcu
        key = "posted_at" if sort == "posted" else "first_seen_at"
        rows.sort(key=lambda r: (r[key] is None, -(r[key].timestamp() if r[key] else 0)))
    return {"total": len(rows), "items": rows[offset : offset + limit]}


@app.get("/listings/{listing_id}")
def get_listing(listing_id: int, session: SessionDep):
    listing = _load(session, listing_id)
    d = listing.device
    return {
        **_summary(listing),
        "description": listing.description,
        "hardware": hardware(load_catalog().by_key(d.model_key) if d else None, d.a_number if d else None),
        "user_notes": listing.user_notes,
        "params": listing.params,
        "photos": listing.photos,  # linki źródłowe
        "stored_photos": [{"id": p.id, "url": f"/photos/{p.id}"} for p in listing.stored_photos],
        "seller_name": listing.seller_name,
        "vision": listing.vision,
        "device": {c.name: getattr(d, c.name) for c in d.__table__.columns} if d else None,
        "assessments": [
            {c.name: getattr(a, c.name) for c in a.__table__.columns} for a in listing.assessments
        ],
        "questions": [
            {"id": q.id, "text": q.text, "fields": q.fields, "status": q.status, "created_at": q.created_at}
            for q in listing.questions
        ],
        "answers": [{"id": a.id, "text": a.text, "created_at": a.created_at} for a in listing.answers],
        "price_history": [
            {"price_pln": float(s.price_pln) if s.price_pln is not None else None, "at": s.captured_at}
            for s in listing.snapshots
        ],
        "outcome": (
            {c.name: getattr(listing.outcome, c.name) for c in listing.outcome.__table__.columns}
            if listing.outcome
            else None
        ),
    }


@app.post("/listings/import", status_code=201)
def import_listing(body: ManualListingIn, session: SessionDep):
    """Dodanie ogłoszenia ręcznie lub z rozszerzenia przeglądarki. Ponowne wysłanie tego samego linku
    aktualizuje istniejący rekord (np. zmiana ceny).

    `auto=true` (automatyczne dodawanie przy otwarciu strony): nowe ogłoszenie trafia do bazy tylko, jeśli
    wygląda na uszkodzonego Maca; w przeciwnym razie odpowiedź `{"skipped": powód}`. Znane ogłoszenia są
    zawsze odświeżane. Analiza LLM uruchamia się tylko, gdy treść lub cena się zmieniły.
    """
    url = normalize_url(body.url) if body.url else None
    key = url or f"{body.title}\n{body.description}"
    external_id = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    existing = session.scalar(
        select(Listing).where(Listing.source == body.source, Listing.external_id == external_id)
    )
    if existing is None:
        if is_buy_request(body.title, body.description):
            if body.auto:
                return {"skipped": "ogłoszenie skupu / kupna"}
            raise HTTPException(422, "To ogłoszenie skupu / kupna, a nie sprzedaży – Care go nie dodaje")
        if body.auto and not looks_like_damaged_mac(body.title, body.description):
            return {"skipped": "nie wygląda na uszkodzony komputer Apple"}
    raw = RawListing(
        source=body.source,
        external_id=external_id,
        url=url,
        title=body.title,
        description=body.description,
        price_pln=body.price_pln,
        location=body.location,
        seller_name=body.seller_name,
        posted_at=body.posted_at,
        photos=body.photos,
        params=body.params,
    )
    listing, changed = ingest(session, raw)
    session.flush()
    if changed or not listing.assessments:
        process(session, listing)
    session.commit()
    return {**get_listing(listing.id, session), "created": existing is None, "reprocessed": changed}


@app.patch("/listings/{listing_id}")
def update_listing(listing_id: int, body: ListingPatchIn, session: SessionDep):
    """Status: kupione (zostaje w bazie jako dawca części) / archiwum (ukryte) / aktywne; ulubione."""
    listing = _load(session, listing_id)
    if body.status is not None:
        listing.status = body.status
    if body.favorite is not None:
        listing.favorite = body.favorite
    session.commit()
    return get_listing(listing_id, session)


@app.post("/listings/{listing_id}/viewed")
def mark_viewed(listing_id: int, session: SessionDep):
    """Wywoływane przez UI przy otwarciu ogłoszenia – lista pokazuje, co już było sprawdzane."""
    listing = _load(session, listing_id)
    listing.viewed_at = datetime.now(UTC)
    session.commit()
    return {"id": listing.id, "viewed_at": listing.viewed_at}


@app.delete("/listings/{listing_id}", status_code=204)
def delete_listing(listing_id: int, session: SessionDep):
    """Trwałe usunięcie razem ze zdjęciami, ocenami i wynikiem."""
    listing = _load(session, listing_id)
    keys = [p.storage_key for p in listing.stored_photos]
    session.delete(listing)
    session.commit()
    for key in keys:
        storage().delete(key)


@app.post("/listings/{listing_id}/vision")
def analyze_photos(listing_id: int, session: SessionDep):
    """Analiza zapisanych zdjęć modelem wizyjnym (numer A, widoczne uszkodzenia) → ponowna ocena."""
    listing = _load(session, listing_id)
    try:
        listing.vision = analyze_listing(listing)
    except VisionError as exc:
        raise HTTPException(503, str(exc)) from exc
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.post("/listings/{listing_id}/answers", status_code=201)
def add_answer(listing_id: int, body: AnswerIn, session: SessionDep):
    """Wklejona odpowiedź sprzedającego → ponowna ekstrakcja i ocena."""
    listing = _load(session, listing_id)
    listing.answers.append(SellerAnswer(text=body.text))
    for q in listing.questions:
        if q.status == "sent":
            q.status = "answered"
    session.flush()
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.put("/listings/{listing_id}/notes")
def set_notes(listing_id: int, body: NotesIn, session: SessionDep):
    """Uwagi kupującego (korekty błędnie odczytanych danych) → ponowna ocena."""
    listing = _load(session, listing_id)
    listing.user_notes = body.text.strip() or None
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.post("/listings/{listing_id}/reprocess")
def reprocess(listing_id: int, session: SessionDep):
    listing = _load(session, listing_id)
    process(session, listing)
    session.commit()
    return get_listing(listing_id, session)


@app.put("/listings/{listing_id}/outcome")
def set_outcome(listing_id: int, body: OutcomeIn, session: SessionDep):
    """Rzeczywisty wynik transakcji/naprawy – paliwo dla przyszłego modelu ML."""
    listing = _load(session, listing_id)
    outcome = listing.outcome or Outcome(listing_id=listing_id, bought=body.bought)
    for k, v in body.model_dump().items():
        setattr(outcome, k, v)
    listing.outcome = outcome
    session.commit()
    return get_listing(listing_id, session)


@app.patch("/questions/{question_id}")
def update_question(question_id: int, body: QuestionStatusIn, session: SessionDep):
    q = session.get(SellerQuestion, question_id)
    if q is None:
        raise HTTPException(404, "Nie ma takiego pytania")
    q.status = body.status
    if body.status == "sent":
        q.sent_at = datetime.now(UTC)
    session.commit()
    return {"id": q.id, "status": q.status}


@app.post("/scrape/run", status_code=202)
def trigger_scrape(background: BackgroundTasks, sources: list[str] | None = None):
    background.add_task(run_scrape, SessionLocal, sources)
    return {"status": "started"}


@app.get("/catalog/models")
def catalog_models():
    return [
        {"key": m.key, "name": m.name, "family": m.family, "a_numbers": m.a_numbers,
         "working": m.working, "donor": m.donor}
        for m in load_catalog().models
    ]


@app.get("/catalog/faults")
def catalog_faults():
    return [
        {"key": f.key, "name": f.name, "difficulty": f.difficulty, "success": f.success}
        for f in load_catalog().faults.values()
    ]


class PhotoUrlsIn(BaseModel):
    urls: list[str] = Field(max_length=30)


@app.post("/listings/{listing_id}/photos", status_code=201)
def upload_photo(
    listing_id: int,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    source_url: Annotated[str | None, Form()] = None,
):
    """Zdjęcie pobrane przez rozszerzenie w przeglądarce użytkownika."""
    _load(session, listing_id)
    data = file.file.read(10 * 1024 * 1024 + 1)
    try:
        photo = save_photo(session, listing_id, data, source_url)
    except PhotoError as exc:
        raise HTTPException(422, str(exc)) from exc
    session.commit()
    if photo is None:
        return {"duplicate": True}
    return {"id": photo.id, "url": f"/photos/{photo.id}"}


@app.post("/listings/{listing_id}/photos/fetch", status_code=202)
def fetch_photos(listing_id: int, body: PhotoUrlsIn, background: BackgroundTasks, session: SessionDep):
    """Awaryjne pobranie zdjęć z linków (gdy przeglądarka nie mogła ich pobrać)."""
    _load(session, listing_id)
    background.add_task(download_photos, SessionLocal, listing_id, body.urls)
    return {"status": "started", "count": len(body.urls)}


@app.get("/photos/{photo_id}")
def get_photo(photo_id: int, session: SessionDep):
    photo = session.get(ListingPhoto, photo_id)
    if photo is None:
        raise HTTPException(404, "Nie ma takiego zdjęcia")
    path = storage().path(photo.storage_key)
    if not path.is_file():
        raise HTTPException(404, "Brak pliku zdjęcia")
    return FileResponse(
        path, media_type=photo.content_type, headers={"Cache-Control": "public, max-age=31536000, immutable"}
    )


def _unit(listing: Listing) -> Unit:
    d = listing.device
    a = _latest(listing)
    return Unit(
        id=listing.id,
        title=listing.title,
        model_key=d.model_key if d else None,
        a_number=d.a_number if d else None,
        faults=list(d.faults) if d else [],
        icloud_lock=d.icloud_lock if d else "unknown",
        price=float(listing.price_pln) if listing.price_pln is not None else None,
        url=listing.url,
        verdict=a.verdict if a else None,
    )


def _match_out(m: Match, other: Unit) -> dict:
    """`other` – egzemplarz pokazywany na liście (dawca albo biorca, zależnie od sekcji)."""
    return {
        "id": other.id,
        "title": other.title,
        "url": other.url,
        "price_pln": other.price,
        "verdict": other.verdict,
        "covers": [{"part": p, "name": PART_NAMES[p]} for p in m.covers],
        "missing": [{"part": p, "name": PART_NAMES[p]} for p in m.missing],
        "parts_value_min": m.parts_value_min,
        "parts_value_max": m.parts_value_max,
        "donor_cost": m.donor_cost,
        "net_min": m.net_min,
        "net_max": m.net_max,
        "warnings": m.warnings,
    }


@app.get("/listings/{listing_id}/donors")
def listing_donors(listing_id: int, session: SessionDep):
    """Dawcy części dla tego egzemplarza oraz egzemplarze, dla których on sam może być dawcą."""
    me = _unit(_load(session, listing_id))
    others = [
        _unit(item)
        for item in session.scalars(
            select(Listing)
            .where(Listing.status.in_(("active", "bought")), Listing.id != listing_id)
            .options(selectinload(Listing.device), selectinload(Listing.assessments))
        ).all()
    ]
    donors = rank([m for o in others if (m := match(me, o))])
    recipients = rank([m for o in others if (m := match(o, me))])
    return {
        "model_key": me.model_key,
        "needs": [{"part": p, "name": PART_NAMES[p]} for p in needed_parts(me.faults)],
        "parts": inventory(me),
        "donors": [_match_out(m, m.unit) for m in donors],
        "recipients": [_match_out(m, m.recipient) for m in recipients],
    }


# ---------- ceny referencyjne (sprawne egzemplarze) ----------


def _reference_out(r: ReferencePrice) -> dict:
    return {
        "id": r.id, "model_key": r.model_key, "url": r.url, "source": r.source, "title": r.title,
        "price_pln": r.price_pln, "ram_gb": r.ram_gb, "storage_gb": r.storage_gb,
        "base_price_pln": r.base_price_pln, "created_at": r.created_at, "origin": r.origin,
    }


def _model_prices(session: Session, model_key: str) -> dict:
    model = load_catalog().by_key(model_key)
    st = reference_stats(session, model_key)
    return {
        "model_key": model_key,
        "name": model.name if model else model_key,
        "catalog": model.working if model else None,
        "base": model.base if model else None,
        "count": st.count,
        "min": st.min,
        "max": st.max,
        "used": st.used,
    }


@app.post("/reference-prices", status_code=201)
def add_reference_price(body: ReferencePriceIn, background: BackgroundTasks, session: SessionDep):
    """Cena sprawnego egzemplarza (np. z rozszerzenia). Przeliczana do konfiguracji bazowej modelu."""
    catalog = load_catalog()
    if body.model_key and not catalog.by_key(body.model_key):
        raise HTTPException(422, "Nieznany model")
    device = extract_with_rules(body.title, body.description, body.params)
    # LLM tylko gdy reguły nie wystarczą (model albo konfiguracja nieznane)
    if (not body.model_key and not device.model_key) or device.ram_gb is None or device.storage_gb is None:
        params_text = "\n".join(f"{k}: {v}" for k, v in body.params.items())
        text = f"Tytuł: {body.title}\nParametry:\n{params_text}\nOpis:\n{body.description}"
        device = merge(device, extract_with_llm(text))
    model_key = body.model_key or device.model_key
    if not model_key:
        raise HTTPException(422, "Nie rozpoznano modelu – dopisz numer A (np. A2337) albo model do tytułu")
    factor, _ = config_factor(catalog.by_key(model_key), device.ram_gb, device.storage_gb)

    url = normalize_url(body.url) if body.url else None
    ref = session.scalar(select(ReferencePrice).where(ReferencePrice.url == url)) if url else None
    if ref is None:
        ref = ReferencePrice(url=url)
        session.add(ref)
    ref.model_key, ref.source, ref.title = model_key, body.source, body.title
    ref.price_pln, ref.ram_gb, ref.storage_gb = body.price_pln, device.ram_gb, device.storage_gb
    ref.base_price_pln = round(body.price_pln / factor)
    session.commit()
    background.add_task(rescore_model, SessionLocal, model_key)
    return {"reference": _reference_out(ref), "model": _model_prices(session, model_key)}


@app.get("/reference-prices")
def list_reference_prices(session: SessionDep, model_key: str | None = None):
    query = select(ReferencePrice).order_by(ReferencePrice.model_key, ReferencePrice.created_at.desc())
    if model_key:
        query = query.where(ReferencePrice.model_key == model_key)
    refs = session.scalars(query).all()
    return {
        "models": [_model_prices(session, k) for k in sorted({r.model_key for r in refs})],
        "items": [_reference_out(r) for r in refs],
    }


@app.delete("/reference-prices/{ref_id}", status_code=204)
def delete_reference_price(ref_id: int, background: BackgroundTasks, session: SessionDep):
    ref = session.get(ReferencePrice, ref_id)
    if ref is None:
        raise HTTPException(404, "Nie ma takiej ceny")
    model_key = ref.model_key
    session.delete(ref)
    session.commit()
    background.add_task(rescore_model, SessionLocal, model_key)


# ---------- nowe w wynikach wyszukiwania (jeszcze nie w Care) ----------


def _pending_out(p: PendingListing) -> dict:
    return {
        "id": p.id, "source": p.source, "url": p.url, "title": p.title, "price_pln": p.price_pln,
        "photo": p.photo_url, "location": p.location, "posted_at": p.posted_at, "damaged": p.damaged,
        "first_seen_at": p.first_seen_at,
    }


def _pending_query(damaged_only: bool):
    known = select(Listing.url).where(Listing.url.is_not(None))
    q = select(PendingListing).where(PendingListing.dismissed.is_(False), PendingListing.url.not_in(known))
    if damaged_only:
        q = q.where(PendingListing.damaged.is_(True))
    return q


@app.post("/pending")
def add_pending(body: PendingBatchIn, background: BackgroundTasks, session: SessionDep):
    """Lista wyników wyszukiwania, którą użytkownik ma otwartą. Zapisuje tylko Maki niebędące skupem."""
    now = datetime.now(UTC)
    known_urls = set(session.scalars(select(Listing.url).where(Listing.url.is_not(None))).all())
    stats = {"received": len(body.items), "new": 0, "in_care": 0, "skipped": 0, "market": 0}
    # Lista wyników dla sprawnego sprzętu (np. "macbook air m1") → ceny rynkowe zamiast kolejki
    market_search = not is_damage_search(body.page_url)
    catalog = load_catalog()
    touched_models: set[str] = set()
    for item in body.items:
        url = normalize_url(item.url)
        if url in known_urls:
            stats["in_care"] += 1
            continue
        if not is_mac_title(item.title) or is_buy_request(item.title):
            stats["skipped"] += 1
            continue
        if market_search and not looks_like_damaged_mac(item.title):
            if item.price_pln and (dev := market_device(item.title)):
                model = catalog.by_key(dev.model_key)
                lo, hi = model.working
                if 0.4 * lo <= item.price_pln <= 1.8 * hi:  # odsiewa pomyłki ("1 zł", zestawy)
                    factor, _ = config_factor(model, dev.ram_gb, dev.storage_gb)
                    ref = session.scalar(select(ReferencePrice).where(ReferencePrice.url == url))
                    if ref is None:
                        ref = ReferencePrice(url=url, origin="results")
                        session.add(ref)
                    if ref.origin == "results":  # ręcznie zapisanych nie nadpisujemy
                        ref.model_key, ref.source, ref.title = model.key, body.source, item.title
                        ref.price_pln, ref.ram_gb, ref.storage_gb = item.price_pln, dev.ram_gb, dev.storage_gb
                        ref.base_price_pln = round(item.price_pln / factor)
                        stats["market"] += 1
                        touched_models.add(model.key)
            continue  # sprawne egzemplarze nie trafiają do kolejki "Nowe"
        p = session.scalar(select(PendingListing).where(PendingListing.url == url))
        if p is None:
            p = PendingListing(url=url, source=body.source, first_seen_at=now)
            session.add(p)
            stats["new"] += 1
        p.title, p.price_pln, p.photo_url = item.title, item.price_pln, item.photo
        p.location, p.last_seen_at = item.location, now
        p.posted_at = item.posted_at or p.posted_at
        p.damaged = looks_like_damaged_mac(item.title)
    session.commit()
    for key in touched_models:
        background.add_task(rescore_model, SessionLocal, key)
    stats["pending"] = len(session.scalars(_pending_query(False)).all())
    return stats


@app.get("/pending")
def list_pending(session: SessionDep, damaged_only: bool = False):
    rows = session.scalars(
        _pending_query(damaged_only).order_by(PendingListing.first_seen_at.desc(), PendingListing.id.desc())
    ).all()
    return {"total": len(rows), "items": [_pending_out(p) for p in rows]}


@app.delete("/pending/{pending_id}", status_code=204)
def dismiss_pending(pending_id: int, session: SessionDep):
    """Ukrycie – ogłoszenie nie wróci do kolejki przy kolejnym odczycie wyników."""
    p = session.get(PendingListing, pending_id)
    if p is None:
        raise HTTPException(404, "Nie ma takiej pozycji")
    p.dismissed = True
    session.commit()


@app.post("/pending/dismiss-all", status_code=204)
def dismiss_all_pending(session: SessionDep, damaged_only: bool = False):
    for p in session.scalars(_pending_query(damaged_only)).all():
        p.dismissed = True
    session.commit()


@app.post("/pending/advance")
def advance_queue(body: QueueAdvanceIn, session: SessionDep):
    """Przeglądanie kolejki: obejrzane ogłoszenie znika z kolejki, zwracamy następne (otwiera je użytkownik)."""
    if body.current_url:
        current = session.scalar(select(PendingListing).where(PendingListing.url == normalize_url(body.current_url)))
        if current is not None:
            current.dismissed = True
            session.commit()
    order = (PendingListing.first_seen_at.desc(), PendingListing.id.desc())
    rows = session.scalars(_pending_query(body.damaged_only).order_by(*order)).all()
    return {"next": _pending_out(rows[0]) if rows else None, "remaining": len(rows)}
