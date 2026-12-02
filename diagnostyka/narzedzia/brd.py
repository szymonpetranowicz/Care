"""Narzędzie do plików boardview .brd (format kodowany, np. 820-00850-A.brd).

Użycie:
  python brd.py PLIK.brd czesc R3169 C3101       # strona płyty (A/B) i sieci na pinach
  python brd.py PLIK.brd siec PP1V8_G3S PPBUS_G3H # elementy na sieci, z podziałem na strony

Strona A = typ 5 w pliku (strona z U3100 na 820-00850),
strona B = typ 10 (strona widoczna po zdjęciu dolnej pokrywy A1989: F7000, U3200, RE032).
Sieć GND jest pomijana w wypisywaniu sąsiadów, bo ma tysiące elementów.
"""
import collections
import sys


def dekoduj(path):
    data = open(path, "rb").read()
    if data[:4] == b"\x23\xe2\x63\x28":  # zakodowany BRD
        data = bytes(
            c if c in (0x0D, 0x0A, 0x00) else (~(((c >> 6) & 3) | (c << 2))) & 0xFF
            for c in data
        )
    return data.decode("latin1").splitlines()


def wczytaj(path):
    L = dekoduj(path)
    i = next(k for k, l in enumerate(L) if l.startswith("Parts:"))
    j = next(k for k, l in enumerate(L) if l.startswith("Pins:"))
    n = next(k for k, l in enumerate(L) if l.startswith("Nails:"))
    parts = [l.split() for l in L[i + 1 : j] if l.strip()]
    pins = [l.split() for l in L[j + 1 : n] if l.strip()]
    strona, owner, prev = {}, [], 0
    for p in parts:
        strona[p[0]] = "A" if p[1] == "5" else "B" if p[1] == "10" else p[1]
        end = int(p[2])
        owner += [p[0]] * (end - prev)
        prev = end
    piny = collections.defaultdict(list)
    siec = collections.defaultdict(set)
    for k, pp in enumerate(pins):
        if len(pp) >= 5 and k < len(owner):
            piny[owner[k]].append(pp[4])
            siec[pp[4]].add(owner[k])
    return strona, piny, siec


def main():
    if len(sys.argv) < 4 or sys.argv[2] not in ("czesc", "siec"):
        print(__doc__)
        sys.exit(1)
    strona, piny, siec = wczytaj(sys.argv[1])
    if sys.argv[2] == "czesc":
        for c in sys.argv[3:]:
            print(f"{c}: strona {strona.get(c, 'BRAK')}, sieci: {piny.get(c, [])}")
    else:
        for s in sys.argv[3:]:
            el = sorted(siec.get(s, []))
            a = [e for e in el if strona.get(e) == "A"]
            b = [e for e in el if strona.get(e) == "B"]
            print(f"{s}: {len(el)} el.\n  A: {' '.join(a[:30])}\n  B: {' '.join(b[:30])}")


if __name__ == "__main__":
    main()
