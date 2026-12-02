# Baza diagnostyczna napraw

Każda naprawa to jeden plik `MODEL-PŁYTA-objaw.md` z nagłówkiem (model, płyta, objaw, status, tagi) i stałymi sekcjami:
**Historia → Pomiary → Testy → Wnioski → Otwarte kroki → Rozwiązanie → Lekcje**.

Pomiary zapisuj w tabelach: punkt, strona płyty, sieć, wynik, stan. Po zakończeniu naprawy uzupełnij sekcję
**Rozwiązanie** (co wymieniono i co ostatecznie było przyczyną) i zmień status na `NAPRAWIONE` albo `NIENAPRAWIALNE`.
Sekcja **Lekcje** ma być ogólna, żeby przydała się przy innych płytach.

## Narzędzia (`narzedzia/`)
- `brd.py`: dekoduje boardview `.brd`, pokazuje stronę płyty i sieci elementu albo elementy na danej sieci.
- `schemat.py`: wyszukuje elementy i sieci w schemacie PDF, renderuje strony i wycinki.

Przykład:
```bash
python -E -P diagnostyka/narzedzia/brd.py "schematy/820-00850-A/820-00850-A.brd" siec PP5V_G3S
python -E -P diagnostyka/narzedzia/schemat.py "schematy/820-00850-A/820-00850 schematic diagram.pdf" szukaj F7000
```

## Przypadki
| Plik | Model / płyta | Objaw | Status |
|---|---|---|---|
| [A1989-820-00850-brak-ladowania.md](A1989-820-00850-brak-ladowania.md) | A1989 / 820-00850 | nie startuje, 5 V na portach | W TOKU |
| [A2338-topcase-zalanie.md](A2338-topcase-zalanie.md) | A2338 / do ustalenia | zalanie, wielokrotne kliknięcia klawiatury i gładzika | W TOKU |
