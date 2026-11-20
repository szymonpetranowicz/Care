"""Korekty ceny sprzedaży: konfiguracja (RAM/dysk) i ceny referencyjne sprawnych egzemplarzy.

`working` w katalogu dotyczy konfiguracji bazowej (`base`). Każde podwojenie RAM / dysku względem bazy
podnosi cenę o stały procent (mniej – obniża). Ceny referencyjne z rynku są przeliczane do konfiguracji
bazowej, dzięki czemu egzemplarze 8/256 i 16/512 tego samego modelu dają wspólną statystykę.
"""

import math
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge.catalog import AppleModel

RAM_STEP = 0.08  # +8% za każde podwojenie RAM
STORAGE_STEP = 0.05  # +5% za każde podwojenie dysku
MAX_UP, MAX_DOWN = 0.40, -0.25
DONOR_SHARE = 0.5  # na wartość dawcy (płyta z większą pamięcią) korekta działa w połowie

MIN_REFERENCES = 4  # od ilu cen referencyjnych nadpisujemy widełki z katalogu

# Ceny w ogłoszeniach to ceny WYSTAWIENIA. Naprawiony egzemplarz sprzedaje się zwykle w dolnej połowie rynku,
# a kupujący negocjuje – stąd kwantyle 20–50% i rabat na negocjacje.
MARKET_QUANTILES = (0.20, 0.50)
SALE_FACTOR = 0.92


def _doublings(value: int | None, base: int) -> float:
    if not value or not base or value <= 0:
        return 0.0
    # 1000 GB i 1024 GB to w ogłoszeniach to samo
    return round(math.log2(value / base) * 2) / 2


def config_factor(model: AppleModel | None, ram_gb: int | None, storage_gb: int | None) -> tuple[float, str | None]:
    """Zwraca (mnożnik, opis). Mnożnik 1.0, gdy brak danych o konfiguracji lub modelu."""
    if not model or not model.base:
        return 1.0, None
    base_ram, base_storage = model.base
    ram_d, sto_d = _doublings(ram_gb, base_ram), _doublings(storage_gb, base_storage)
    delta = max(MAX_DOWN, min(MAX_UP, RAM_STEP * ram_d + STORAGE_STEP * sto_d))
    if abs(delta) < 0.005:
        return 1.0, None
    conf = f"{ram_gb or base_ram} GB / {_fmt_storage(storage_gb or base_storage)}"
    base_conf = f"{base_ram} GB / {_fmt_storage(base_storage)}"
    return 1.0 + delta, f"Konfiguracja {conf} (bazowa {base_conf}): {delta:+.0%} do ceny sprzedaży"


def _fmt_storage(gb: int) -> str:
    return f"{gb / 1000:g} TB" if gb >= 1000 else f"{gb} GB"


@dataclass
class ReferenceStats:
    count: int
    min: float | None  # widełki w konfiguracji bazowej (kwartyle)
    max: float | None
    used: bool  # czy jest ich dość, by zastąpić katalog


def _quantile(sorted_vals: list[float], q: float) -> float:
    pos = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo)


def stats_from_prices(base_prices: list[float]) -> ReferenceStats:
    vals = sorted(base_prices)
    if not vals:
        return ReferenceStats(0, None, None, False)
    # odrzucamy skrajności (pomyłki w cenie, "zamienię", zestawy) – poza połową / podwojeniem mediany
    med = _quantile(vals, 0.5)
    vals = [v for v in vals if med / 2 <= v <= med * 2] or vals
    lo, hi = (_quantile(vals, q) * SALE_FACTOR for q in MARKET_QUANTILES)
    if hi - lo < 0.1 * hi:  # bardzo zgodne ceny → i tak zostawiamy sensowny przedział ±5%
        mid = (lo + hi) / 2
        lo, hi = mid * 0.95, mid * 1.05
    return ReferenceStats(len(vals), round(lo), round(hi), len(vals) >= MIN_REFERENCES)


def market_prices(session: Session, model_key: str) -> dict[str, float]:
    """Ceny sprawnych egzemplarzy z naszej bazy (adres → cena w konfiguracji bazowej).

    - ceny zapisane z list wyników / ręcznie (ReferencePrice),
    - sprawne MacBooki w Care (treść przeczytana: bez usterek, włącza się, model pewny),
    - bez ogłoszeń, które po przeczytaniu treści okazały się uszkodzone (cena z tytułu była myląca).
    """
    from app.knowledge.catalog import load_catalog  # importy lokalne – unikamy cyklu modułów
    from app.models import Device, Listing, ReferencePrice

    model = load_catalog().by_key(model_key)
    refs = session.execute(
        select(ReferencePrice.url, ReferencePrice.base_price_pln).where(ReferencePrice.model_key == model_key)
    ).all()
    out = {url or f"ref:{i}": float(price) for i, (url, price) in enumerate(refs)}

    care = session.execute(
        select(
            Listing.url, Listing.price_pln, Device.faults, Device.is_for_parts, Device.powers_on,
            Device.model_guessed, Device.ram_gb, Device.storage_gb,
        )
        .join(Device, Device.listing_id == Listing.id)
        .where(Device.model_key == model_key, Listing.kind == "device", Listing.url.is_not(None))
    ).all()
    for url, price, faults, for_parts, powers_on, guessed, ram, storage in care:
        damaged = bool(faults) or for_parts or powers_on == "no"
        if damaged:
            out.pop(url, None)  # z tytułu wyglądało na sprawny, treść mówi co innego
        elif powers_on == "yes" and not guessed and price and model:
            lo, hi = model.working
            if 0.4 * lo <= float(price) <= 1.8 * hi:
                factor, _ = config_factor(model, ram, storage)
                out[url] = round(float(price) / factor)
    return out


def reference_stats(session: Session, model_key: str | None) -> ReferenceStats | None:
    if not model_key:
        return None
    return stats_from_prices(list(market_prices(session, model_key).values()))
