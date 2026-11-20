from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

TriState = Literal["yes", "no", "unknown"]


class RawListing(BaseModel):
    """Ujednolicony format zwracany przez każdy adapter źródła."""

    source: str
    external_id: str
    url: str | None = None
    title: str
    description: str = ""
    price_pln: float | None = None
    negotiable: bool | None = None
    location: str | None = None
    seller_name: str | None = None
    seller_external_id: str | None = None
    photos: list[str] = Field(default_factory=list)
    params: dict[str, str] = Field(default_factory=dict)
    posted_at: datetime | None = None
    raw: dict = Field(default_factory=dict)


class ExtractedDevice(BaseModel):
    """Wynik ekstrakcji – wspólny kontrakt dla reguł i LLM."""

    family: str | None = None
    model_key: str | None = None
    model_guessed: bool = False  # model przyjęty z kilku pasujących (np. nieznany rozmiar ekranu)
    a_number: str | None = None
    board_number: str | None = None
    year: int | None = None
    chip: str | None = None
    screen_inches: float | None = None
    ram_gb: int | None = None
    storage_gb: int | None = None
    icloud_lock: TriState = "unknown"
    mdm_lock: TriState = "unknown"
    firmware_lock: TriState = "unknown"
    powers_on: TriState = "unknown"
    faults: list[str] = Field(default_factory=list)
    is_for_parts: bool = False
    notes: str | None = None


class AssessmentResult(BaseModel):
    scoring_version: str
    verdict: Literal["buy", "maybe", "ask", "donor", "skip"]
    difficulty: Literal["low", "medium", "high", "blocked", "unknown"]
    confidence: float
    resale_min: float | None = None
    resale_max: float | None = None
    parts_cost_min: float | None = None
    parts_cost_max: float | None = None
    labor_hours: float | None = None
    success_probability: float | None = None
    donor_value_min: float | None = None
    donor_value_max: float | None = None
    expected_profit_min: float | None = None
    expected_profit_max: float | None = None
    missing_fields: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


# ---------- API ----------


class ManualListingIn(BaseModel):
    source: Literal["manual", "olx", "allegro", "allegro_lokalnie", "other"] = "manual"
    title: str = Field(min_length=1, max_length=500)
    description: str = Field("", max_length=20000)
    price_pln: float | None = Field(None, ge=0)
    url: str | None = None
    location: str | None = None
    seller_name: str | None = None
    posted_at: datetime | None = None
    photos: list[str] = Field(default_factory=list, max_length=30)
    params: dict[str, str] = Field(default_factory=dict)
    # automatyczne dodawanie z rozszerzenia: nowe ogłoszenia tylko, jeśli wyglądają na uszkodzonego Maca
    auto: bool = False


class AnswerIn(BaseModel):
    text: str


class NotesIn(BaseModel):
    text: str = Field("", max_length=5000)


class QuestionStatusIn(BaseModel):
    status: Literal["draft", "sent", "answered", "dismissed"]


class OutcomeIn(BaseModel):
    bought: bool
    purchase_price: float | None = None
    actual_faults: list[str] = Field(default_factory=list)
    parts_cost: float | None = None
    hours_spent: float | None = None
    repaired: bool | None = None
    sold_price: float | None = None
    sold_as: Literal["working", "parts", "kept"] | None = None
    notes: str | None = None


class ListingPatchIn(BaseModel):
    """Zmiana statusu i/lub ulubionych – pola pominięte zostają bez zmian."""

    status: Literal["active", "bought", "archived"] | None = None
    favorite: bool | None = None


class ReferencePriceIn(BaseModel):
    """Ogłoszenie SPRAWNEGO egzemplarza – kalibruje ceny sprzedaży."""

    source: Literal["manual", "olx", "allegro", "allegro_lokalnie", "other"] = "manual"
    title: str = Field(min_length=1, max_length=500)
    description: str = Field("", max_length=20000)
    price_pln: float = Field(gt=0)
    url: str | None = None
    params: dict[str, str] = Field(default_factory=dict)
    model_key: str | None = None  # ręczne wskazanie modelu, gdy nie da się go odczytać


class PendingItemIn(BaseModel):
    url: str = Field(max_length=2000)
    title: str = Field(min_length=1, max_length=500)
    price_pln: float | None = Field(None, ge=0)
    photo: str | None = Field(None, max_length=2000)
    location: str | None = Field(None, max_length=255)
    posted_at: datetime | None = None


class PendingBatchIn(BaseModel):
    """Ogłoszenia widoczne na stronie wyników wyszukiwania (z rozszerzenia)."""

    source: Literal["olx", "allegro", "allegro_lokalnie", "other"]
    items: list[PendingItemIn] = Field(max_length=200)
    page_url: str | None = Field(None, max_length=2000)  # adres listy wyników – po nim poznajemy frazę


class QueueAdvanceIn(BaseModel):
    current_url: str | None = None  # obejrzane ogłoszenie – znika z kolejki
    damaged_only: bool = False
    filter: Literal["all", "damaged", "deals", "working", "everything"] | None = None


class UrlsIn(BaseModel):
    urls: list[str] = Field(default_factory=list, max_length=2000)


class UrlIn(BaseModel):
    url: str = Field(max_length=2000)
