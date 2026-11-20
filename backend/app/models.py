from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# JSONB w Postgresie, zwykły JSON w innych silnikach (np. SQLite w testach)
JsonType = JSON().with_variant(JSONB(), "postgresql")


class Listing(Base):
    """Ogłoszenie w postaci możliwie bliskiej źródłu."""

    __tablename__ = "listings"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))  # olx, manual, allegro, ...
    external_id: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, default="")
    price_pln: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    negotiable: Mapped[bool | None] = mapped_column(Boolean)
    location: Mapped[str | None] = mapped_column(String(255))
    seller_name: Mapped[str | None] = mapped_column(String(255))
    seller_external_id: Mapped[str | None] = mapped_column(String(128))
    photos: Mapped[list] = mapped_column(JsonType, default=list)
    params: Mapped[dict] = mapped_column(JsonType, default=dict)  # parametry strukturalne ze źródła
    raw: Mapped[dict] = mapped_column(JsonType, default=dict)
    user_notes: Mapped[str | None] = mapped_column(Text)  # korekty kupującego, ważniejsze od opisu
    content_hash: Mapped[str] = mapped_column(String(64))
    # active | bought (kupione – zostają jako dawcy) | archived (ukryte) | gone (znikło ze źródła)
    status: Mapped[str] = mapped_column(String(16), default="active")
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # device = cały komputer (wyceniany), part = ogłoszenie części (tylko wyszukiwarka części / dawcy)
    kind: Mapped[str] = mapped_column(String(8), default="device", server_default="device")
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # ostatnie otwarcie w UI
    needs_processing: Mapped[bool] = mapped_column(Boolean, default=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    vision: Mapped[dict | None] = mapped_column(JsonType)  # wynik analizy zdjęć modelem wizyjnym
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    device: Mapped["Device | None"] = relationship(back_populates="listing", cascade="all, delete-orphan")
    snapshots: Mapped[list["ListingSnapshot"]] = relationship(
        cascade="all, delete-orphan", order_by="ListingSnapshot.captured_at"
    )
    stored_photos: Mapped[list["ListingPhoto"]] = relationship(
        cascade="all, delete-orphan", order_by="ListingPhoto.position"
    )
    assessments: Mapped[list["Assessment"]] = relationship(
        cascade="all, delete-orphan", order_by="Assessment.created_at.desc()"
    )
    questions: Mapped[list["SellerQuestion"]] = relationship(
        cascade="all, delete-orphan", order_by="SellerQuestion.created_at"
    )
    answers: Mapped[list["SellerAnswer"]] = relationship(
        cascade="all, delete-orphan", order_by="SellerAnswer.created_at"
    )
    outcome: Mapped["Outcome | None"] = relationship(cascade="all, delete-orphan")


class ListingPhoto(Base):
    """Zdjęcie zapisane lokalnie (kopia na wypadek usunięcia ogłoszenia; później analiza obrazu)."""

    __tablename__ = "listing_photos"
    __table_args__ = (UniqueConstraint("listing_id", "sha256"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(default=0)
    source_url: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(String(128))
    content_type: Mapped[str] = mapped_column(String(32))
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ListingSnapshot(Base):
    """Historia zmian ogłoszenia (cena, opis) – sygnał do negocjacji i do oceny rynku."""

    __tablename__ = "listing_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    price_pln: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    content_hash: Mapped[str] = mapped_column(String(64))
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Device(Base):
    """Znormalizowany opis egzemplarza wyekstrahowany z ogłoszenia (+ odpowiedzi sprzedającego)."""

    __tablename__ = "devices"

    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), primary_key=True)
    model_key: Mapped[str | None] = mapped_column(String(64))  # klucz z katalogu modeli
    model_guessed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    family: Mapped[str | None] = mapped_column(String(32))  # macbook_air, macbook_pro, imac, mac_mini, ...
    a_number: Mapped[str | None] = mapped_column(String(16))
    board_number: Mapped[str | None] = mapped_column(String(16))
    year: Mapped[int | None]
    chip: Mapped[str | None] = mapped_column(String(32))
    ram_gb: Mapped[int | None]
    storage_gb: Mapped[int | None]
    icloud_lock: Mapped[str] = mapped_column(String(8), default="unknown")  # yes | no | unknown
    mdm_lock: Mapped[str] = mapped_column(String(8), default="unknown")
    firmware_lock: Mapped[str] = mapped_column(String(8), default="unknown")
    powers_on: Mapped[str] = mapped_column(String(8), default="unknown")
    faults: Mapped[list] = mapped_column(JsonType, default=list)  # klucze z katalogu usterek
    is_for_parts: Mapped[bool] = mapped_column(Boolean, default=False)
    missing_fields: Mapped[list] = mapped_column(JsonType, default=list)
    extraction_method: Mapped[str] = mapped_column(String(32))  # rules | llm+rules
    extraction_notes: Mapped[str | None] = mapped_column(Text)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    listing: Mapped[Listing] = relationship(back_populates="device")


class Assessment(Base):
    """Wynik oceny. Każda ocena ma wersję – pozwala porównywać reguły z modelem ML."""

    __tablename__ = "assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    scoring_version: Mapped[str] = mapped_column(String(32))
    verdict: Mapped[str] = mapped_column(String(16))  # buy | maybe | ask | donor | skip
    difficulty: Mapped[str] = mapped_column(String(16))  # low | medium | high | blocked | unknown
    confidence: Mapped[float]
    resale_min: Mapped[float | None]
    resale_max: Mapped[float | None]
    parts_cost_min: Mapped[float | None]
    parts_cost_max: Mapped[float | None]
    labor_hours: Mapped[float | None]
    success_probability: Mapped[float | None]
    donor_value_min: Mapped[float | None]
    donor_value_max: Mapped[float | None]
    expected_profit_min: Mapped[float | None]
    expected_profit_max: Mapped[float | None]
    reasons: Mapped[list] = mapped_column(JsonType, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SellerQuestion(Base):
    """Szkic wiadomości do sprzedającego. Wysyłka zawsze ręczna."""

    __tablename__ = "seller_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    fields: Mapped[list] = mapped_column(JsonType, default=list)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | sent | answered | dismissed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SellerAnswer(Base):
    """Odpowiedź sprzedającego wklejona przez użytkownika – trafia do ponownej ekstrakcji."""

    __tablename__ = "seller_answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Outcome(Base):
    """Rzeczywisty wynik – dane treningowe dla przyszłego modelu ML."""

    __tablename__ = "outcomes"

    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id", ondelete="CASCADE"), primary_key=True)
    bought: Mapped[bool]
    purchase_price: Mapped[float | None]
    actual_faults: Mapped[list] = mapped_column(JsonType, default=list)
    parts_cost: Mapped[float | None]
    hours_spent: Mapped[float | None]
    repaired: Mapped[bool | None]
    sold_price: Mapped[float | None]
    sold_as: Mapped[str | None] = mapped_column(String(16))  # working | parts | kept
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ReferencePrice(Base):
    """Cena sprawnego egzemplarza z rynku – kalibruje widełki `working` z katalogu."""

    __tablename__ = "reference_prices"

    id: Mapped[int] = mapped_column(primary_key=True)
    model_key: Mapped[str] = mapped_column(String(64), index=True)
    url: Mapped[str | None] = mapped_column(Text, unique=True)
    source: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(Text)
    price_pln: Mapped[float]
    ram_gb: Mapped[int | None]
    storage_gb: Mapped[int | None]
    base_price_pln: Mapped[float]  # cena przeliczona do konfiguracji bazowej modelu
    origin: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")  # manual | results
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PendingListing(Base):
    """Ogłoszenie zauważone na stronie wyników wyszukiwania (otwartej przez użytkownika), jeszcze nie w Care.

    Tylko to, co widać na liście wyników: tytuł, cena, miniatura, link. Pełne dane trafiają do `listings`
    dopiero po otwarciu ogłoszenia (rozszerzenie).
    """

    __tablename__ = "pending_listings"

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(Text, unique=True)
    title: Mapped[str] = mapped_column(Text)
    price_pln: Mapped[float | None]
    photo_url: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(255))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    damaged: Mapped[bool] = mapped_column(Boolean, default=False)  # tytuł wskazuje na usterkę
    kind: Mapped[str] = mapped_column(String(8), default="device", server_default="device")  # device | part
    deal: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # sprawny poniżej rynku
    deal_margin: Mapped[float | None]  # szacowany zysk z odsprzedaży
    origin: Mapped[str] = mapped_column(String(16), default="results", server_default="results")  # results | email
    # kind: device | part | other (other = odpadłoby w filtrach – akcesorium, nie-MacBook, skup…; powód poniżej)
    excluded_reason: Mapped[str | None] = mapped_column(String(120))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # otwarte i sprawdzone w rozszerzeniu
    dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProcessedEmail(Base):
    """Przetworzony mail z powiadomieniem – żeby nie analizować go drugi raz."""

    __tablename__ = "processed_emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[str] = mapped_column(String(255), unique=True)
    sender: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(500))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offers: Mapped[int] = mapped_column(default=0)
    new: Mapped[int] = mapped_column(default=0)
    deals: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
