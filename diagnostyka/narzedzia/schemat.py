"""Przeszukiwanie i renderowanie schematów PDF (wymaga: pip install --user pymupdf).

Użycie:
  python schemat.py PLIK.pdf szukaj F7000 PPBUS_G3H     # na których stronach występuje
  python schemat.py PLIK.pdf strona 67 WYJSCIE.png        # cała strona jako obraz
  python schemat.py PLIK.pdf wycinek R3169 KATALOG        # powiększony fragment wokół elementu

Uwaga: uruchamiać z `python -E -P` (nie `-I`), bo pymupdf jest w site-packages użytkownika.
"""
import sys

import pymupdf


def main():
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    d = pymupdf.open(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == "szukaj":
        for q in sys.argv[3:]:
            print(q, "->", [i + 1 for i in range(d.page_count) if q in d[i].get_text()])
    elif cmd == "strona":
        d[int(sys.argv[3]) - 1].get_pixmap(dpi=110).save(sys.argv[4])
    elif cmd == "wycinek":
        q, out = sys.argv[3], sys.argv[4]
        for n in range(d.page_count):
            p = d[n]
            for w in p.get_text("words"):
                if w[4] == q:
                    r = pymupdf.Rect(w[:4])
                    clip = pymupdf.Rect(r.x0 - 250, r.y0 - 130, r.x1 + 250, r.y1 + 140) & p.rect
                    f = f"{out}/{q}_s{n + 1}.png"
                    p.get_pixmap(dpi=250, clip=clip).save(f)
                    print(f)


if __name__ == "__main__":
    main()
