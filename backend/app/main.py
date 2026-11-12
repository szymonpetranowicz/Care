import hashlib
import logging
from datetime import UTC, datetime
from typing import Annotated
from urllib.parse import urlsplit, urlunsplit

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.db import SessionLocal, get_session
from app.knowledge.catalog import load_catalog
from app.models import Assessment, Listing, Outcome, SellerAnswer, SellerQuestion
from app.pipeline import ingest, process, run_scrape
from app.schemas import AnswerIn, ManualListingIn, OutcomeIn, QuestionStatusIn, RawListing

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="I'll take care", version="0.1.0")
SessionDep = Annotated[Session, Depends(get_session)]


def normalize_url(url: str) -> str:
    """Ten sam link z innymi parametrami śledzącymi to wciąż to samo ogłoszenie."""
    parts = urlsplit(url.strip())
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), "", ""))


def _latest(listing: Listing) -> Assessment | None:
    return listing.assessments[0] if listing.assessments else None


def _summary(listing: Listing) -> dict:
    a = _latest(listing)
    d = listing.device
    return {
        "id": listing.id,
        "source": listing.source,
        "url": listing.url,
        "title": listing.title,
        "price_pln": float(listing.price_pln) if listing.price_pln is not None else None,
        "location": listing.location,
        "status": listing.status,
        "photo": listing.photos[0] if listing.photos else None,
        "model_key": d.model_key if d else None,
        "faults": d.faults if d else [],
        "icloud_lock": d.icloud_lock if d else "unknown",
        "verdict": a.verdict if a else None,
        "difficulty": a.difficulty if a else None,
        "confidence": a.confidence if a else None,
        "expected_profit_min": a.expected_profit_min if a else None,
        "expected_profit_max": a.expected_profit_max if a else None,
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
    limit: int = 50,
    offset: int = 0,
):
    listings = session.scalars(
        select(Listing)
        .where(Listing.status == "active")
        .options(selectinload(Listing.assessments), selectinload(Listing.device))
    ).all()
    rows = [_summary(item) for item in listings]
    if verdict:
        rows = [r for r in rows if r["verdict"] == verdict]
    if difficulty:
        rows = [r for r in rows if r["difficulty"] == difficulty]
    rows.sort(key=lambda r: (r["expected_profit_max"] is None, -(r["expected_profit_max"] or 0)))
    return {"total": len(rows), "items": rows[offset : offset + limit]}


@app.get("/listings/{listing_id}")
def get_listing(listing_id: int, session: SessionDep):
    listing = _load(session, listing_id)
    d = listing.device
    return {
        **_summary(listing),
        "description": listing.description,
        "params": listing.params,
        "photos": listing.photos,
        "seller_name": listing.seller_name,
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
    aktualizuje istniejący rekord (np. zmiana ceny)."""
    url = normalize_url(body.url) if body.url else None
    key = url or f"{body.title}\n{body.description}"
    raw = RawListing(
        source=body.source,
        external_id=hashlib.sha256(key.encode("utf-8")).hexdigest()[:32],
        url=url,
        title=body.title,
        description=body.description,
        price_pln=body.price_pln,
        location=body.location,
        seller_name=body.seller_name,
        photos=body.photos,
        params=body.params,
    )
    listing, _ = ingest(session, raw)
    session.flush()
    process(session, listing)
    session.commit()
    return get_listing(listing.id, session)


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
