---
model: MacBook Pro 13" (A2338) – M1 2020 albo M2 2022, do ustalenia
plyta: do ustalenia (M1: 820-02020, M2: 820-02773)
objaw: po zalaniu wodą klawisze i gładzik rejestrują kilka kliknięć; Touch Bar działa
status: W TOKU – wymiana topcase, odzysk części, zabezpieczenie ekranu przed dustgate
otwarto: 2026-11-28
pliki: brak
tagi: zalanie, topcase, klawiatura, trackpad, Touch-ID, dustgate
---

# A2338 – zalanie, wymiana topcase

## Historia
- Mac zalany wodą. Sprzedawca oddał go do serwisu: wyczyszczony i uruchomiony.
- Serwis zalecił wymianę całego topcase. Nowy topcase jest na miejscu.
- 2026-11-28: wymieniony sam gładzik (bez topcase). **Po wymianie Mac nie włącza się.**
- Cel: przełożyć płytę na nowy topcase, odzyskać sprawne części ze starego, uszczelnić ekran przed dustgate.

## Pomiary
| Element | Wynik | Stan |
|---|---|---|
| Klawiatura | niektóre klawisze „klikają wielokrotnie”; test w TextEdit: **„1” daje „157”, „5” i „7” też dają „157”**. Inne grupy: **q-t-u, g-j, z-b-m**. Wzór: fizyczne kolumny 1, 5 i 7 są zwarte we wszystkich rzędach. „a” daje samo „a” (w środkowym rzędzie linia pierwszej kolumny inaczej poprowadzona; wniosek bez zmian), czyli klawisze-duchy (zwarcie linii matrycy), a nie odbicia styku | ❌ |
| Gładzik | wielokrotne kliknięcia | ❌ |
| Touch Bar | działa | ✅ |
| Gładzik – kliknięcia (oryginał) | poprawne wszędzie poza **prawym dolnym rogiem** (macOS 15 Sequoia): brak kliku i brak haptyki, dotyk działa | ❌ |
| Gładzik – ustawienie rogu (`TrackpadCornerSecondaryClick`) | 0, więc róg nie jest prawym przyciskiem; usterka rogu jest sprzętowa | ❌ |
| Gładzik – gesty | działają na całej powierzchni, także w prawym dolnym rogu | ✅ |
| Gładzik – czułość | subiektywnie bardzo czuły; Force Touch do sprawdzenia | ❓ |

## Testy
- Test krzyżowy gładzik × taśma (2026-11-28):

| Gładzik | Taśma | Start |
|---|---|---|
| stary | stara (wyczyszczona) | ✅ |
| stary | nowa | ❌ |
| nowy | stara | ❌ |

- Numery: oryginał **821-03949** (MFC 2022 2010 065; do potwierdzenia, czy z gładzika, czy z taśmy). Nowy gładzik **821-00716-A, FM 2017 01**: część z 2017 roku, więc z MacBooka Pro 2016/2017, nie z A2338. Numer nowej taśmy: do odczytania. Dla taśmy A2338 M1 sprzedawcy podają 821-02853-A (APN 923-05236). Data 2022 na oryginale sugeruje M2 (niepotwierdzone).
- Czyszczenie końcówki taśmy klawiatury: **bez zmian**, duchy 1-5-7 / q-t-u / g-j / z-b-m zostały.
- Nowy gładzik i taśma zareklamowane (2026-11-28). Po czyszczeniu starej taśmy klawisze nadal klikają wielokrotnie.
  Wniosek: obie nowe części są wadliwe albo do innego modelu. Do sprawdzenia oznaczenia i pomiary taśm.
- Po wymianie gładzika: brak startu. Do sprawdzenia: zasilacz, miernik USB-C, Touch Bar, wykrycie w DFU.

## Wnioski
- „1” → „157”: jedno naciśnięcie wyzwala inne klawisze, czyli przesłuch lub zwarcie między liniami matrycy klawiatury (typowe po zalaniu: przewodzący osad). Grupy 1-5-7 / q-t-u / g-j / z-b-m oznaczają zwarcie **trzech linii kolumn na całej długości**, a nie lokalny osad pod klawiszem. Najbardziej prawdopodobne miejsca: taśma lub złącze klawiatury (także po stronie gładzika, jeśli klawiatura wchodzi do niego) albo miejsce w membranie, gdzie te ścieżki biegną obok siebie.
- (Poprawione) Taśma klawiatury w A2338 idzie bezpośrednio do płyty, nie przez gładzik. Objawy klawiatury i gładzika są więc niezależne.

## Otwarte kroki
1. Ustalić wersję (M1/M2): numer seryjny albo numer płyty.
2. Przed demontażem: Diagnostyka Apple (D przy starcie), zapis mikrofonów, głośników, kamery, Wi-Fi/BT, portów i baterii (cykle, stan).
3. Po otwarciu: zdjęcia korozji na złączach gładzika, klawiatury, baterii i Touch Bara oraz na płycie.
4. Test krzyżowy: stary gładzik w nowym topcase i nowy gładzik ze starym (jeśli nowy topcase ma gładzik).
5. Przełożyć Touch ID ze starego topcase (sparowany z SoC).
6. Uszczelnić szczelinę zawiasu i taśm ekranu przed kurzem.
7. Po złożeniu: Repair Assistant / Diagnostyka Apple, test klawiatury (każdy klawisz), gładzika (siła, Force Touch), Touch ID, Touch Bara.

## Rozwiązanie
- (do uzupełnienia)

## Lekcje
- Taśma gładzika A2338 (wg instrukcji Apple dla M2 i iFixit): od strony **płyty** złącze wciskane, bez zatrzasku, pod osłoną na 2 śrubach T5, podważane pionowo; od strony **gładzika** ZIF z klapką (najpierw podnieść klapkę). Taśma **klawiatury wchodzi do płyty głównej** (nie do gładzika), przez złącze ZIF z klapką pod przezroczystą taśmą poliestrową. Jest jedną z 8 taśm w procedurze Apple: głośnik L, zasilanie podświetlenia, klawiatura, głośnik P, wentylator, podświetlenie P, podświetlenie L, mikrofon. Taśma klawiatury jest częścią topcase.
- (do uzupełnienia)
