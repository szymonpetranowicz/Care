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
- **Konfiguracja** – ceny w katalogu dotyczą konfiguracji bazowej (`base: [RAM, dysk]`); każde podwojenie
  RAM to +8%, dysku +5% (limit −25% … +40%) – `backend/app/pricing.py`.
- **Ceny rynkowe** – przycisk „Sprawny – zapisz cenę” w rozszerzeniu zapisuje cenę sprawnego egzemplarza
  (przeliczoną do konfiguracji bazowej). Od 3 cen dla modelu wycena korzysta z rynku (kwartyle) zamiast katalogu.
- **Analiza zdjęć** – lokalny model wizyjny (`qwen2.5vl:7b`) odczytuje numer A ze spodu obudowy i wskazuje
  widoczne uszkodzenia. Uruchamiana przyciskiem „Analizuj zdjęcia” w karcie ogłoszenia.
- **Statusy** – aktywne / kupione (zostają w bazie jako dawcy części) / archiwum; ogłoszenie można też usunąć.

## Uruchomienie

```bash
cp .env.example .env              # ustaw hasło do bazy
docker compose up -d --build      # db + ollama + api
docker compose exec ollama ollama pull qwen3:14b
docker compose exec ollama ollama pull qwen2.5vl:7b   # analiza zdjęć (opcjonalnie)
```

- UI: http://localhost:8080 (w sieci lokalnej: `http://<ip-komputera>:8080`) – API pod `/api`
- API + dokumentacja bezpośrednio: http://localhost:8000/docs (**tylko z tego komputera**, `API_BIND=127.0.0.1`)
- Cykliczny scraper (domyślnie wyłączony): `docker compose --profile scraper up -d`

### Hasło w sieci lokalnej

Ustaw `CARE_PASSWORD` (i opcjonalnie `CARE_USER`, domyślnie `care`) w `.env` i zrestartuj `web`
(`docker compose up -d web`). Cały UI i API przez port 8080 wymagają wtedy logowania (HTTP Basic).
To samo hasło wpisz w ustawieniach rozszerzenia. Puste `CARE_PASSWORD` = dostęp bez hasła.
Uwaga: HTTP Basic bez HTTPS chroni przed przypadkowym dostępem w domowej sieci, nie przed podsłuchem.

### Kopie zapasowe

Kontener `backup` co 24 h zapisuje zrzut bazy do `backups/db/care-<data>.dump` (trzyma 14 dni,
`BACKUP_KEEP_DAYS`) i dokopiowuje nowe zdjęcia do `backups/photos/`. Folder `backups/` warto
synchronizować na inny dysk / do chmury.

```bash
docker compose exec backup sh /backup.sh once                      # kopia teraz
docker compose exec backup pg_restore --clean --if-exists -d care /backups/db/care-RRRR-MM-DD_GGMM.dump
```
Przywrócenie zdjęć: skopiuj zawartość `backups/photos/` do wolumenu `photos` (np. `docker compose cp`).

### Rozszerzenie Chrome „I'll take care”

Na stronie ogłoszenia OLX / Allegro / Allegro Lokalnie pojawia się przycisk **I'll take care**. Rozszerzenie
czyta to, co widzisz na stronie (dane strukturalne schema.org, meta OpenGraph, heurystyki DOM), pokazuje
edytowalny podgląd i wysyła go do Care. Wynik oceny i pytanie do sprzedającego pojawiają się od razu w panelu.

Instalacja: `chrome://extensions` → włącz „Tryb dewelopera” → „Załaduj rozpakowane” → wskaż folder `extension/`.
Adres API ustawisz po kliknięciu ikony rozszerzenia (domyślnie `http://localhost:8080/api`).

**Automatyczne dodawanie** (ustawienia rozszerzenia, domyślnie wyłączone): przy otwarciu ogłoszenia
rozszerzenie samo wysyła je do Care – ale nowe ogłoszenie trafia do bazy tylko, jeśli wygląda na uszkodzony
komputer Apple (rodzina w tytule + oznaki usterki) i nie jest skupem. Znane ogłoszenia są odświeżane
(cena, data), a analiza LLM uruchamia się tylko przy zmianie treści. Wynik pokazuje znacznik obok przycisku.
Rozszerzenie czyta wyłącznie stronę otwartą przez użytkownika – nie otwiera ogłoszeń samo.

**Nowe w wynikach** (domyślnie włączone): na otwartej liście wyników wyszukiwania rozszerzenie odczytuje
widoczne kafelki (tytuł, cena, miniatura, link – także dociągane przy przewijaniu) i wysyła Maki, których nie ma
jeszcze w Care, do kolejki „Nowe w wynikach” (`/pending`). Skup i inne marki są pomijane. Otwarcie ogłoszenia
z kolejki dodaje je do Care i usuwa z kolejki.

**Aktualność ogłoszeń:** otwarte zakończone ogłoszenie (komunikat „nie jest już dostępne”, „oferta zakończona”…)
rozszerzenie oznacza w Care jako „zniknęło” (archiwum). Ogłoszenia widoczne na listach wyników są potwierdzane
jako aktualne. Przycisk „Sprawdź aktualność” w aplikacji otwiera 10 najdawniej potwierdzonych ogłoszeń
(`#care-check-<id>`), a rozszerzenie w każdej karcie samo stwierdza, czy ogłoszenie istnieje.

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
| GET | `/listings?status=active&sort=profit` | lista ogłoszeń (`status`: active / bought / archived / all) |
| GET | `/listings/{id}` | szczegóły: urządzenie, oceny, pytania, historia cen |
| POST | `/listings/import` | ręczne dodanie ogłoszenia (tytuł, opis, cena, url) |
| PATCH | `/listings/{id}` | status: `active`, `bought`, `archived` |
| DELETE | `/listings/{id}` | trwałe usunięcie (ze zdjęciami) |
| POST | `/listings/{id}/vision` | analiza zdjęć modelem wizyjnym → ponowna ocena |
| GET/POST | `/reference-prices` | ceny sprawnych egzemplarzy (kalibracja wycen) |
| POST | `/listings/{id}/answers` | wklejona odpowiedź sprzedającego → ponowna ocena |
| PUT | `/listings/{id}/notes` | uwagi kupującego (korekty, ważniejsze od opisu) → ponowna ocena |
| GET | `/listings/{id}/donors` | dawcy części z bazy dla egzemplarza + komu on sam może być dawcą |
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
3. ~~Ceny referencyjne sprawnych egzemplarzy~~, ~~korekta za konfigurację~~, ~~analiza zdjęć~~
4. Macierz kompatybilności części + wyszukiwanie dawców
5. Model ML na danych z `outcomes` (gdy będzie ~100+ rekordów)
6. Asystent naprawy (RAG na pgvector)
7. Kolejne źródła (Allegro, Vinted, Aukro, eBay), zdjęcia w S3/MinIO

## Powiadomienia mailowe (OLX / Allegro)

Kontener `mail` co 15 min czyta skrzynkę przez IMAP (**tylko odczyt** – maile nie są oznaczane, nic nie jest
wysyłane ani usuwane), wyłącznie wiadomości od nadawców z `IMAP_SENDERS`. Z maili z obserwowanych wyszukiwań
wyciąga linki, tytuły i ceny ofert i przepuszcza je przez te same filtry co listy wyników:
uszkodzone → kolejka „Nowe”, sprawne → ceny rynkowe, sprawne wyraźnie poniżej rynku → **okazje**, części →
wyszukiwarka części. Konfiguracja w `.env` (`IMAP_ENABLED`, `IMAP_USER`, `IMAP_PASSWORD` – w Gmailu hasło
aplikacji). Test bez IMAP: w zakładce „Nowe” → „Poczta” → „Wgraj mail (.eml)”.

**Okazje**: sprawny egzemplarz (model pewny z tytułu), dla którego realna cena sprzedaży (rynek albo katalog,
z korektą za RAM/dysk) minus cena minus wysyłka ≥ `MIN_PROFIT_PLN`.

## Zużycie pamięci

Modele działają na GPU (qwen3:14b ≈ 9,3 GB VRAM), w RAM-ie zostaje ok. 1,5 GB. Ollama ładuje jeden model
naraz i zwalnia go po 2 min bezczynności (`OLLAMA_KEEP_ALIVE`). Kontenery mają limity pamięci
(`docker-compose.yml`). Docker Desktop na Windows domyślnie rezerwuje do połowy RAM i nie oddaje cache plików –
limit i oddawanie pamięci ustawia `%USERPROFILE%\.wslconfig` (`memory=12GB`, `autoMemoryReclaim=dropCache`),
aktywny po `wsl --shutdown` i ponownym uruchomieniu Docker Desktop.
