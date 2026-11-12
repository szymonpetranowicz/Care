# I'll take care

Wyszukiwanie i ocena uszkodzonego sprzętu Apple pod kątem opłacalności i trudności naprawy.

## Jak to działa

```
źródło (OLX / ręczny import) → ekstrakcja (reguły + lokalny LLM) → ocena → szkic pytań do sprzedającego
                                         ↑                                         │
                                         └──── odpowiedź sprzedającego (wklejona) ◄┘
                                                         │
                                  wynik transakcji (outcomes) → dane do przyszłego modelu ML
```

- **Ekstrakcja** – reguły (zawsze działają, obsługują negacje i brak polskich znaków) scalone z lokalnym
  LLM (Ollama, `qwen3:14b`). LLM nie może nadpisać jednoznacznych wzorców (numer A) ani „odblokować”
  blokady wykrytej przez reguły.
- **Ocena** – `backend/app/scoring/engine.py`. Przedział oczekiwanego zysku:
  `P(sukces) × cena_sprzedaży + (1−P) × wartość_dawcy − zakup − wysyłka − części − robocizna`.
  Werdykty: `buy`, `maybe`, `ask` (brakuje kluczowych danych), `donor`, `skip`.
- **Trudność** – `low`/`medium` = wymiana modułów, `high` = płyta / lutowanie, `blocked` = iCloud/MDM.
- **Baza wiedzy** – `backend/app/knowledge/models.yaml` (modele, numery A, widełki cen) i `faults.yaml`
  (usterki, wzorce, trudność, koszty). **Ceny są wstępne – do kalibracji.**
- **Pytania do sprzedającego** są tylko szkicami. Aplikacja niczego nie wysyła sama.

## Uruchomienie

```bash
cp .env.example .env              # ustaw hasło do bazy
docker compose up -d --build      # db + ollama + api
docker compose exec ollama ollama pull qwen3:14b
```

- API + dokumentacja: http://localhost:8000/docs (w sieci lokalnej: `http://<ip-komputera>:8000/docs`)
- Cykliczny scraper (domyślnie wyłączony): `docker compose --profile scraper up -d`

- UI: http://localhost:8080 (w sieci lokalnej: `http://<ip-komputera>:8080`)

### Rozszerzenie Chrome „I'll take care”

Na stronie ogłoszenia OLX / Allegro / Allegro Lokalnie pojawia się przycisk **I'll take care**. Rozszerzenie
czyta to, co widzisz na stronie (dane strukturalne schema.org, meta OpenGraph, heurystyki DOM), pokazuje
edytowalny podgląd i wysyła go do Care. Wynik oceny i pytanie do sprzedającego pojawiają się od razu w panelu.

Instalacja: `chrome://extensions` → włącz „Tryb dewelopera” → „Załaduj rozpakowane” → wskaż folder `extension/`.
Adres API ustawisz po kliknięciu ikony rozszerzenia (domyślnie `http://localhost:8080/api`).

Jeśli opis nie wczyta się automatycznie: zaznacz go myszką na stronie i kliknij przycisk ponownie.

Zdjęcia: rozszerzenie pobiera je w przeglądarce i wysyła plikami do Care (wolumen `photos`, deduplikacja
po SHA-256, max 30 na ogłoszenie, 10 MB na plik). Tylko jeśli przeglądarka nie zdoła pobrać zdjęcia,
Care pobiera je jednorazowo z linku. Ponowne kliknięcie na tym samym ogłoszeniu uzupełnia brakujące zdjęcia.

> Allegro wycofało wyszukiwanie ofert (`GET /offers/listing`) z publicznego API w 2026 r., a Allegro Lokalnie
> nie ma publicznego API – dlatego oba serwisy obsługuje rozszerzenie, a nie adapter API.

### Rozwój lokalny (bez kontenera API)

```bash
cd backend
python -m venv .venv && .venv/Scripts/pip install -e ".[dev]"
.venv/Scripts/pytest
# Na Windows używaj 127.0.0.1 zamiast localhost (localhost → IPv6 → zawieszone połączenie)
DATABASE_URL=postgresql+psycopg://care:<hasło>@127.0.0.1:5432/care .venv/Scripts/alembic upgrade head
```

## Najważniejsze endpointy

| Metoda | Ścieżka | Opis |
|---|---|---|
| GET | `/listings?verdict=buy` | lista ogłoszeń posortowana po potencjalnym zysku |
| GET | `/listings/{id}` | szczegóły: urządzenie, oceny, pytania, historia cen |
| POST | `/listings/import` | ręczne dodanie ogłoszenia (tytuł, opis, cena, url) |
| POST | `/listings/{id}/answers` | wklejona odpowiedź sprzedającego → ponowna ocena |
| PUT | `/listings/{id}/notes` | uwagi kupującego (korekty, ważniejsze od opisu) → ponowna ocena |
| PATCH | `/questions/{id}` | status pytania (`sent`, `dismissed`, …) |
| PUT | `/listings/{id}/outcome` | rzeczywisty wynik zakupu/naprawy |
| POST | `/scrape/run` | jednorazowy przebieg scrapera |

## Struktura

```
backend/app/
  scrapers/     adaptery źródeł (OLX); nowe źródło = nowa klasa SourceAdapter
  extraction/   rules.py (regex + negacje), llm.py (Ollama, structured output, merge)
  knowledge/    katalog modeli i usterek (YAML)
  scoring/      ocena opłacalności i trudności
  questions/    szkice wiadomości do sprzedającego
  pipeline.py   ingest → process; main.py (FastAPI); worker.py (cykliczny scraper)
```

## Plan

1. ~~Backend: ingest, ekstrakcja, ocena, pytania, pętla zwrotna~~
2. UI (React) – lista, karta egzemplarza, kopiowanie pytań, wpisywanie odpowiedzi i wyników
3. Kalibracja cen na realnych ogłoszeniach; ceny referencyjne sprawnych egzemplarzy
4. Macierz kompatybilności części + wyszukiwanie dawców
5. Model ML na danych z `outcomes` (gdy będzie ~100+ rekordów)
6. Asystent naprawy (RAG na pgvector)
7. Kolejne źródła (Allegro, Vinted, Aukro, eBay), zdjęcia w S3/MinIO
