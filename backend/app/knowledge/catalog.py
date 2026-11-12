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

    @property
    def is_intel(self) -> bool:
        return self.chip.startswith("intel")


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
    ) -> AppleModel | None:
        """Dopasowanie po cechach, gdy brak numeru A i aliasu. Zwraca model tylko przy jednoznaczności."""
        if not family or not year:
            return None
        candidates = [m for m in self.models if m.family == family and m.years[0] <= year <= m.years[1]]
        if chip:
            is_intel = chip.startswith("intel")
            candidates = [m for m in candidates if m.is_intel == is_intel] or candidates
            if not is_intel:
                exact = [m for m in candidates if m.chip == chip]
                candidates = exact or candidates
        if screen_inches:
            size = f'{screen_inches:g}"'
            candidates = [m for m in candidates if size in m.name] or candidates
        return candidates[0] if len(candidates) == 1 else None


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
