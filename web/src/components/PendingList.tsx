import { useCallback, useEffect, useState } from "react";
import { api, type PendingItem } from "../api";
import { age, money } from "../labels";
import { SOURCES } from "../filters";

/**
 * Ogłoszenia zauważone przez rozszerzenie na otwieranych listach wyników, których jeszcze nie ma w Care.
 * Otwarcie linku → ogłoszenie trafia do Care (automatycznie albo przyciskiem) i znika z tej listy.
 */
export function PendingList({ onCount }: { onCount: (n: number) => void }) {
  const [items, setItems] = useState<PendingItem[]>([]);
  const [damagedOnly, setDamagedOnly] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    try {
      const [shown, all] = await Promise.all([api.pending(damagedOnly), api.pending(false)]);
      setItems(shown.items);
      onCount(all.total);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoaded(true);
    }
  }, [damagedOnly, onCount]);

  useEffect(() => {
    load();
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, [load]);

  const dismiss = async (id: number) => {
    setItems((list) => list.filter((i) => i.id !== id));
    await api.dismissPending(id).catch((e) => setError((e as Error).message));
    load();
  };

  const dismissAll = async () => {
    if (!window.confirm(`Ukryć wszystkie ${items.length} pozycje z tej listy?`)) return;
    await api.dismissAllPending(damagedOnly).catch((e) => setError((e as Error).message));
    load();
  };

  return (
    <div className="pending">
      <p className="muted small">
        Maki z list wyników, które przeglądałeś na OLX / Allegro, a których nie ma jeszcze w Care. Otwórz
        ogłoszenie – rozszerzenie je doda (automatycznie lub przyciskiem) i zniknie stąd.
      </p>
      <div className="pending-bar">
        <label className="inline-check">
          <input type="checkbox" checked={damagedOnly} onChange={(e) => setDamagedOnly(e.target.checked)} />
          tylko z oznakami usterki w tytule
        </label>
        <div className="actions tight">
          <a
            className={`button primary ${items.length ? "" : "disabled"}`}
            href={items.length ? queueLink(items[0].url, damagedOnly) : undefined}
            target="_blank"
            rel="noreferrer"
            title="Otwiera pierwsze ogłoszenie; na stronie ogłoszenia przycisk „Następne →” przechodzi dalej"
          >
            Przeglądaj kolejkę →
          </a>
          <a
            className={`button ${items.length ? "" : "disabled"}`}
            href={items.length ? `${queueLink(items[0].url, damagedOnly)}-b` : undefined}
            target="_blank"
            rel="noreferrer"
            title="Otwiera 10 pierwszych ogłoszeń z kolejki w kartach (potrzebne rozszerzenie Care)"
          >
            Otwórz 10 →
          </a>
          <button className="ghost" disabled={!items.length} onClick={dismissAll}>
            Ukryj wszystkie
          </button>
        </div>
      </div>
      {error && <div className="banner error">{error}</div>}
      {loaded && items.length === 0 ? (
        <p className="muted pad">
          Nic nowego. Otwórz w przeglądarce listę wyników (np. zapisane wyszukiwanie „macbook uszkodzony”) –
          rozszerzenie zbierze nowe ogłoszenia.
        </p>
      ) : (
        <ul className="listing-list">
          {items.map((p) => (
            <li key={p.id} className="pending-row">
              <a
                className="listing-row unseen"
                href={queueLink(p.url, damagedOnly)}
                target="_blank"
                rel="noreferrer"
              >
                <div className="row-main">
                  {p.photo ? (
                    <img className="thumb" src={p.photo} alt="" loading="lazy" referrerPolicy="no-referrer" />
                  ) : (
                    <div className="thumb empty-thumb" />
                  )}
                  <div className="row-body">
                    <div className="row-top">
                      <span className="row-title">{p.title}</span>
                      <span className="row-price">{money(p.price_pln)}</span>
                    </div>
                    <div className="row-meta">
                      {p.damaged && <span className="badge seen-changed">usterka?</span>}
                      <span className="muted">{SOURCES[p.source] ?? p.source}</span>
                      {p.location && <span className="muted">· {p.location}</span>}
                      <span className="muted">
                        · {p.posted_at ? `dodane ${age(p.posted_at)}` : `zauważone ${age(p.first_seen_at)}`}
                      </span>
                    </div>
                  </div>
                </div>
              </a>
              <button className="ghost small-btn pending-x" title="Ukryj" onClick={() => dismiss(p.id)}>
                ✕
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Znacznik #care-queue włącza w rozszerzeniu pasek „Następne →” (-d: tylko z oznakami usterki). */
function queueLink(url: string, damagedOnly: boolean): string {
  return `${url}#care-queue${damagedOnly ? "-d" : ""}`;
}
