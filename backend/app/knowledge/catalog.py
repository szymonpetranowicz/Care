"""Ładowanie i odpytywanie bazy wiedzy (modele, usterki) z plików YAML."""

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from app.text import compile_folded

KNOWLEDGE_DIR = Path(__file__).parent

DIFFICULTY_ORDER = {"unknown": -1, "low": 0, "medium": 1, "high": 2, "blocked": 3}


@dataclass(frozen=True)
class AppleModel:
    key: str
    name: str
    family: str
    a_numbers: tuple[str, ...]
    years: tuple[int, int]
    chip: str
    working: tuple[float, float]
    donor: tuple[float, float]
    aliases: tuple[re.Pattern, ...] = ()
    known_issues: tuple[str, ...] = ()
    ram: str = "varies"  # soldered | removable | proprietary | varies
    storage: str = "varies"
    storage_by_a: tuple[tuple[str, str], ...] = ()
    fanless: bool = False
    base: tuple[int, int] | None = None  # (RAM GB, dysk GB) konfiguracji, do której odnosi się `working`

    @property
    def is_intel(self) -> bool:
        return self.chip.startswith("intel")

    def storage_for(self, a_number: str | None) -> str:
        """Dysk bywa różny w obrębie jednego klucza (np. MBP 13" 2016–17 z Touch Barem i bez)."""
        return dict(self.storage_by_a).get((a_number or "").upper(), self.storage)


@dataclass(frozen=True)
class Fault:
    key: str
    name: str
    difficulty: str
    parts_ratio: tuple[float, float]
    labor_hours: float
    success: float
    patterns: tuple[re.Pattern, ...] = field(default=())


@dataclass(frozen=True)
class Catalog:
    models: tuple[AppleModel, ...]
    faults: dict[str, Fault]
    family_defaults: dict[str, dict]

    def by_key(self, key: str | None) -> AppleModel | None:
        return next((m for m in self.models if m.key == key), None)

    def by_a_number(self, a_number: str | None) -> AppleModel | None:
        if not a_number:
            return None
        a = a_number.upper().replace(" ", "")
        return next((m for m in self.models if a in m.a_numbers), None)

    def by_alias(self, text: str, family: str | None = None) -> AppleModel | None:
        """`text` musi być złożony przez app.text.fold."""
        for m in self.models:
            if family and m.family != family:
                continue
            if any(p.search(text) for p in m.aliases):
                return m
        return None

    def resolve(
        self,
        family: str | None,
        year: int | None,
        chip: str | None = None,
        screen_inches: float | None = None,
        guess: bool = False,
    ) -> AppleModel | None:
        """Dopasowanie po cechach, gdy brak numeru A i aliasu. Zwraca model tylko przy jednoznaczności.

        `guess=True`: gdy pasuje kilka modeli różniących się tylko rozmiarem ekranu (np. "MacBook Pro 2017"
        bez rozmiaru), zwraca najmniejszy – najczęstszy na rynku. Wywołujący oznacza to jako przybliżenie.
        """
        candidates = self.candidates(family, year, chip, screen_inches)
        if len(candidates) == 1:
            return candidates[0]
        if guess and candidates and not screen_inches:
            sizes = [_screen_of(m) for m in candidates]
            if None not in sizes and len(set(sizes)) == len(sizes):
                return min(candidates, key=_screen_of)
        return None

    def candidates(
        self,
        family: str | None,
        year: int | None,
        chip: str | None = None,
        screen_inches: float | None = None,
    ) -> list[AppleModel]:
        """Wszystkie modele zgodne ze znanymi cechami. Bez rodziny i roku – pusta lista (za mało danych)."""
        if not family or not year:
            return []
        candidates = [m for m in self.models if m.family == family and m.years[0] <= year <= m.years[1]]
        if chip:
            is_intel = chip.startswith("intel")
            candidates = [m for m in candidates if m.is_intel == is_intel] or candidates
            if not is_intel:
                exact = [m for m in candidates if m.chip == chip]
                # M3 Max → model "M3 Pro/Max": ta sama generacja i klasa (bazowy vs Pro/Max)
                same_tier = [m for m in candidates if _chip_tier(m.chip) == _chip_tier(chip)]
                candidates = exact or same_tier or candidates
        if screen_inches:
            size = f'{screen_inches:g}"'
            candidates = [m for m in candidates if size in m.name] or candidates
        return candidates


_SIZE = re.compile(r'(\d+(?:\.\d)?)"')


def _screen_of(model: AppleModel) -> float | None:
    m = _SIZE.search(model.name)
    return float(m.group(1)) if m else None


def _chip_tier(chip: str) -> tuple[str, str]:
    """("m3", "pro") dla m3_pro/m3_max/m3_ultra, ("m3", "base") dla m3."""
    gen, _, variant = chip.partition("_")
    return gen, "pro" if variant in ("pro", "max", "ultra") else "base"


@lru_cache
def load_catalog() -> Catalog:
    models_doc = yaml.safe_load((KNOWLEDGE_DIR / "models.yaml").read_text(encoding="utf-8"))
    faults_doc = yaml.safe_load((KNOWLEDGE_DIR / "faults.yaml").read_text(encoding="utf-8"))

    models = tuple(
        AppleModel(
            key=m["key"],
            name=m["name"],
            family=m["family"],
            a_numbers=tuple(m.get("a_numbers", [])),
            years=tuple(m["years"]),
            chip=m["chip"],
            working=tuple(m["working"]),
            donor=tuple(m["donor"]),
            aliases=tuple(compile_folded(a) for a in m.get("aliases", [])),
            known_issues=tuple(m.get("known_issues", [])),
            ram=m.get("ram", "varies"),
            storage=m.get("storage", "varies"),
            storage_by_a=tuple((m.get("storage_by_a") or {}).items()),
            fanless=bool(m.get("fanless", False)),
            base=tuple(m["base"]) if m.get("base") else None,
        )
        for m in models_doc["models"]
    )
    faults = {
        f["key"]: Fault(
            key=f["key"],
            name=f["name"],
            difficulty=f["difficulty"],
            parts_ratio=tuple(f["parts_ratio"]),
            labor_hours=float(f["labor_hours"]),
            success=float(f["success"]),
            patterns=tuple(compile_folded(p) for p in f["patterns"]),
        )
        for f in faults_doc["faults"]
    }
    return Catalog(models=models, faults=faults, family_defaults=models_doc["defaults"])
