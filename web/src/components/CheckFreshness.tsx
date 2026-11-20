import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

/**
 * "Sprawdź aktualność": otwiera najdawniej potwierdzone ogłoszenie, a rozszerzenie dootwiera 9 kolejnych.
 * W każdej karcie rozszerzenie samo stwierdza, czy ogłoszenie istnieje (otwiera użytkownik – jedno kliknięcie
 * na 10 kart, nic nie dzieje się w tle).
 */
export function CheckFreshness({ version }: { version: number }) {
  const [total, setTotal] = useState(0);
  const [first, setFirst] = useState<{ id: number; url: string } | null>(null);

  const load = useCallback(() => {
    api
      .checkQueue(1)
      .then((d) => {
        setTotal(d.total);
        setFirst(d.items[0] ?? null);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    load();
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, [load, version]);

  if (!first) return null;
  return (
    <div className="check-bar">
      <a
        className="button"
        href={`${first.url}#care-check-${first.id}-b`}
        target="_blank"
        rel="noreferrer"
        title="Otwiera 10 najdawniej sprawdzanych ogłoszeń; rozszerzenie oznaczy zakończone jako „zniknęło”"
      >
        Sprawdź aktualność ({Math.min(total, 10)} z {total})
      </a>
    </div>
  );
}
