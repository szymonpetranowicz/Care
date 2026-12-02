---
model: MacBook Pro 13" 2018, 4x Thunderbolt 3 (A1989, EMC 3214)
plyta: 820-00850-A (kod J132 / X941)
objaw: nie startuje, nie ładuje, nie działa z zasilacza
status: W TOKU – czeka na taśmę baterii do Maca-wzorca
otwarto: 2026-11-22
pliki: schematy/820-00850-A/ (schemat PDF + 820-00850-A.brd)
tagi: stuck-5V, CD3215, T2, G3S, DFU
---

# A1989 / 820-00850 – brak ładowania i brak startu po zwarciu

## Historia
- Mac wyłączył się w trakcie rozmowy FaceTime na ładowarce i od tej pory nie startuje. Nie był zalany.
- Pierwszy serwis znalazł zwarcie i je usunął. Mac na chwilę wystartował, ale nie ładował i nie działał z zasilacza.
- Diagnoza serwisu: do wymiany kontrolery USB-C CD3215 („CDK”), wyłącznie z płyty-dawcy, bo mają firmware. Serwis nie miał dawcy.
- Obecnie Mac nie startuje wcale.

## Pomiary
Strona A to strona z U3100 i C3101. Strona B to strona widoczna po zdjęciu pokrywy: F7000, U3200, RE032.

### Napięcia (bateria podłączona, zasilacz Apple)
| Punkt | Strona | Sieć | Wynik | Stan |
|---|---|---|---|---|
| F7000 | B | PPBUS_G3H | 12,4 V | ✅ |
| R6900 / C6900 | B | PPVIN_G3H_P3V3G3HRTC | 12,4 V | ✅ |
| R6907 | B | CHGR_EN_MVR | 5,13 V | ✅ |
| C6914, R6934 | B | PP3V3_G3H_RTC(_REG_R) | 3,39 V | ✅ |
| CB400 | B | PP3V3_G3H_RTC | 3,39 V (pierwszy pomiar 0 V był błędem sondy) | ✅ |
| C3219 | B | PP1V8_SLPS2R | 1,8 V | ✅ |
| C7847 | B | PP1V1_SLPS2R | 1,1 V | ✅ |
| C7670 | B | PP3V3_G3H | 3,3 V | ✅ |
| C7607 | B | PP5V_G3S | **0 V** | ❌ / ❓ |
| C6400 | B | PP1V8_G3S | **0 V** | ❌ / ❓ |
| C3101 | A | PP20V_USBC_XA_VBUS (U3100) | **5 V** | ❌ |
| C3201 | B | PP20V_USBC_XB_VBUS (U3200) | **5 V** | ❌ |
| C3208 / C3204 / C3205 | B | LDO U3200 | 3,3 / 1,1 / 1,8 V | ✅ |
| RE032 (FORCE_DFU) | B | SOC_FORCE_DFU / PP1V8_SLPS2R | ~0 V / 1,8 V | ✅ stan spoczynkowy |

### Rezystancja do masy (bez baterii i zasilacza)
| Punkt | Sieć | Uszkodzony | Sprawny wzorzec (ten sam model) |
|---|---|---|---|
| C7607 | PP5V_G3S | ~300 kΩ (pływa, ładowanie kondensatorów) | taki sam |
| C6400 | PP1V8_G3S | ~200 Ω | taki sam |

### Testy
- Reset SMC: nie wykonano, bo Mac nie startuje.
- DFU Revive (host: drugi A1989 na zasilaczu, bez baterii, macOS 15.7 i Apple Configurator):
  - kombinacja klawiszy na kilku portach: **brak DFU**,
  - wymuszenie sprzętowe przez RE032 (połączenie SOC_FORCE_DFU z 1,8 V przy starcie): **brak DFU**,
  - na hoście pojawił się komunikat o błędzie Thunderbolt lub poborze mocy z portu.

### Porównanie ze sprawnym A1989 (2026-11-24; wyłączony, bateria, bez zasilacza)
| Punkt | Sieć | Sprawny | Uszkodzony |
|---|---|---|---|
| C7607 | PP5V_G3S | 0 V | 0 V |
| C6400 | PP1V8_G3S | 0 V | 0 V |

Wniosek: 0 V na G3S u wyłączonego Maca jest **normalne**. Trop T2/PMU przez brak G3S był błędny.

- 2026-11-24: ponowna próba DFU (klawisze oraz RE032 z ponownym podłączeniem baterii): **brak DFU**.

### PMU_ONOFF_L na RE030 (przycisk PWR_BTN, strona B), 2026-11-24, taśma i bateria podłączone
| Warunek | Wynik |
|---|---|
| bez zasilacza | **0 V**: płyta nie ma zasilania z baterii |
| z zasilaczem (5 V) | 3,3 V (normalny stan spoczynkowy) |

Bez zasilacza, bateria i taśma podłączone: **C6960 (PPVBAT_G3H_CONN) = 0 V, F7000 (PPBUS_G3H) = 0 V**. Na złączu baterii nie ma napięcia.

### Podanie napięcia na PPBUS (zasilacz lab., F7000, strona B), 2026-11-24
- Bez baterii (taśma odpięta od płyty), bez zasilacza Apple: 12,6 V, krótko limit 0,1 A (ładowanie kondensatorów), potem **85 mA** stabilnie, napięcie 12,6 V. Brak twardego zwarcia na PPBUS.
- Ograniczenie 3 A, wciśnięty RE030 (PWR_BTN): **brak reakcji**, prąd bez zmian.
- Próba kontrolna na **sprawnym** A1989 w tych samych warunkach: **też nie startuje**. Test nie rozstrzyga niczego. A1989 nie startuje z samego PPBUS bez baterii i bez zasilacza.

Hipoteza: PPBUS 12,4 V pochodziło z 5 V przez ISL9240 (buck-boost), a nie z baterii. Bateria może być wyłączona przez zabezpieczenie po głębokim rozładowaniu.

### Kontrolery USB-C na płycie (z boardview)
Na płycie są **4 kontrolery CD3215**, po jednym na port:
| Kontroler | Strona | VBUS (punkt pomiaru) | Wynik |
|---|---|---|---|
| U3100 (XA) | A | C3101 | 5 V ❌ |
| U3200 (XB) | B | C3201 | 5 V ❌ |
| UB300 (TA) | A | CB513 / CB514 (strona B) | **niezmierzone** |
| UB400 (TB) | B | CB401 / CB560 (strona B) | **niezmierzone** |

Do sprawdzenia: porty obsługiwane przez UB300 i UB400. Jeśli **wszystkie 4** stoją na 5 V, bardziej prawdopodobna jest wspólna przyczyna niż 4 uszkodzone układy naraz. Wystarczy jeden działający kontroler, żeby Mac ładował.

## Wnioski na teraz
- Zasilanie G3H i czuwanie T2 (SLPS2R) jest w porządku. Linie G3S wyglądają tak samo jak na sprawnej płycie.
- Jedyna potwierdzona różnica względem sprawnej płyty: **oba kontrolery USB-C stoją na 5 V** (sprawna płyta negocjuje 20 V), a do tego brak DFU.
- Najbardziej prawdopodobne znów stają się **CD3215 (U3100/U3200)**, czyli diagnoza serwisu.

## Otwarte kroki
1. [?] Sprawdzić, czy kabel i port hosta przesyłają dane (telefon lub dysk, potem `ioreg -p IOUSB`). Wynik nie został potwierdzony.
2. [x] Porównać G3S na sprawnym A1989: 0 V, czyli normalne.
3. [ ] Porównać kolejne punkty (stan wyłączony, bateria i zasilacz podłączone) między płytami, żeby znaleźć inne różnice.
4. [ ] Jeśli potrzebna strona A (wyjęcie płyty): R7691 (P5VG3S_EN), R8220 (P1V8G3S_EN), R8007 (PMU_ACTIVE_READY), R3041/R3042 (I2C_UPC_X_SDA2/SCL2), C3108/C3104/C3105 (LDO U3100), C4470 (PP1V1_SLPS2R), C7905 (PP0V8_SLPS2R).

## Lekcje (do bazy wiedzy)
- **820-00850 to A1989 (2018/2019 4×TB3), a nie A1708.** 820-01598 to A2159. Numer płyty sprawdzać na stronie tytułowej schematu (kod projektu J132).
- **Gdy schemat i boardview się różnią, ufać boardview.** Na schemacie R3169/R3269 wyglądają na podpięte do PP3V3_G3H_RTC, a w rzeczywistości to 100 kΩ do GND na PHV_INT. 0 V na nich jest normalne.
- Puste pady z oznaczeniem NOSTUFF (np. R2836, R2837) są fabrycznie puste. Sprawdzać to przed uznaniem elementu za zgubiony.
- Regulatory LDO w CD3215 mogą działać z samego VBUS 5 V. Ich obecność nie dowodzi zasilania czuwania płyty.
- Przetwornica PP3V3_G3H_RTC (U6903) jest włączana przez CHGR_EN_MVR z układu ładowania U7000 (ISL9240).
- A1989 bez taśmy baterii: wentylatory na maksimum i mocne zwolnienie procesora. Jako host do DFU działa, ale bardzo wolno.
- RE032 to fabryczny przycisk FORCE_DFU na stronie B (podaje PP1V8_SLPS2R na SOC_FORCE_DFU).
- **PP5V_G3S i PP1V8_G3S są na 0 V także na sprawnym, wyłączonym A1989.** Ich brak to nie usterka. Zanim uzna się linię za „brakującą”, trzeba ją porównać ze sprawną płytą w tym samym stanie.
- **A1989 nie uruchamia się po podaniu 12,6 V na PPBUS (F7000) bez baterii i bez zasilacza**, nawet sprawny, nawet po wciśnięciu RE030. Ta metoda nie nadaje się do testu startu tej płyty.
- 0,95 V na L8102 (PP0V95_S0_CPUVCCIO), limit 0,1 A: u nas bez efektu. W innym przypadku (relacja innej osoby) podanie napięcia na tę linię pomogło znaleźć uszkodzony **Q8102** (tranzystory mocy przetwornicy VCCIO, strona B, schemat s. 77). Pomiar u nas (bez zasilania, omy): Q8102 PPBUS_HS_CPU↔PVCCIO_PHASE „o” na obu płytach (do potwierdzenia: OL czy 0). L8102 do masy (oba pady): **44 Ω uszkodzony / 66 Ω sprawny** (do potwierdzenia przypisania). Brak twardego zwarcia. Do zrobienia: tryb diody. Zwykle podawanie napięcia na linie S0 to metoda szukania zwarcia (grzejący się element) na linii, która ma potwierdzone zwarcie. Podawanie napięcia na linie procesora bez sekwencji zasilania grozi jego uszkodzeniem.
- Każdy nowy test warto najpierw wykonać na sprawnej płycie (próba kontrolna). Bez tego nie wiadomo, czy brak reakcji oznacza usterkę.
- Pojedyncze 0 V na małym kondensatorze przy dobrych sąsiednich pomiarach to zwykle błąd sondy. Powtórzyć pomiar w innym punkcie tej samej sieci.
