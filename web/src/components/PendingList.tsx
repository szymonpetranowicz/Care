import { useCallback, useEffect, useRef, useState } from "react";
import { api, type MailStatus, type PendingFilter, type PendingItem } from "../api";
import { age, date, money } from "../labels";
import { SOURCES } from "../filters";

const FILTERS: [PendingFilter, string][] = [
  ["damaged", "z oznakami usterki"],
  ["deals", "okazje (sprawne poniżej rynku)"],
  ["working", "sprawne (bez oznak usterki)"],
  ["all", "wszystkie MacBooki"],
  ["everything", "wszystko (bez filtrów)"],
];
const SUFFIX: Record<PendingFilter, string> = { all: "", damaged: "-d", deals: "-o", working: "-w", everything: "-a" };

/** Znacznik #care-queue włącza w rozszerzeniu pasek „Następne →” (-d usterki, -o okazje). */
function queueLink(url: string, filter: PendingFilter): string {
  return `${url}#care-queue${SUFFIX[filter]}`;
}

/**
 * Ogłoszenia zauważone na listach wyników (rozszerzenie) i w mailach z powiadomieniami, których nie ma jeszcze
 * w Care. Otwarcie linku → ogłoszenie trafia do Care (automatycznie albo przyciskiem) i znika z tej listy.
 */
export function PendingList({ onCount }: { onCount: (n: number) => void }) {
  const [items, setItems] = useState<PendingItem[]>([]);
  const [filter, setFilter] = useState<PendingFilter>("damaged");
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [counts, setCounts] = useState<Partial<Record<string, number>>>({});

  const load = useCallback(async () => {
    try {
      const [shown, c] = await Promise.all([api.pending(filter), api.pendingCounts()]);
      setItems(shown.items);
      setCounts(c);
      onCount(c.all);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoaded(true);
    }
  }, [filter, onCount]);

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
    await api.dismissAllPending(filter).catch((e) => setError((e as Error).message));
    load();
  };

  return (
    <div className="pending">
      <p className="muted small">
        Maki z list wyników na OLX / Allegro i z maili z powiadomieniami, których nie ma jeszcze w Care. Otwórz
        ogłoszenie – rozszerzenie je doda (automatycznie lub przyciskiem) i zniknie stąd.
      </p>
      <MailPanel onChecked={load} />
      <div className="pending-bar">
        <select value={filter} onChange={(e) => setFilter(e.target.value as PendingFilter)}>
          {FILTERS.map(([v, l]) => (
            <option key={v} value={v}>
              {l} ({counts[v] ?? "…"})
            </option>
          ))}
        </select>
        <div className="actions tight">
          <a
            className={`button primary ${items.length ? "" : "disabled"}`}
            href={items.length ? queueLink(items[0].url, filter) : undefined}
            target="_blank"
            rel="noreferrer"
            title="Otwiera pierwsze ogłoszenie; na stronie ogłoszenia przycisk „Następne →” przechodzi dalej"
          >
            Przeglądaj kolejkę →
          </a>
          <a
            className={`button ${items.length ? "" : "disabled"}`}
            href={items.length ? `${queueLink(items[0].url, filter)}-b` : undefined}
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
      {filter === "everything" && counts.everything != null && (
        <p className="muted small pending-note">
          W tym: MacBooki {counts.all} · części {counts.parts} · inne (poza filtrami) {counts.other}
        </p>
      )}
      {filter === "deals" && (
        <p className="muted small pending-note">
          Sprawne egzemplarze wystawione wyraźnie poniżej realnej ceny sprzedaży (z rynku albo katalogu) – zysk z
          odsprzedaży po odjęciu wysyłki. Sprawdź opis: „sprawny” w tytule nie zawsze znaczy sprawny.
        </p>
      )}
      {error && <div className="banner error">{error}</div>}
      {loaded && items.length === 0 ? (
        <p className="muted pad">
          Nic nowego. Otwórz w przeglądarce listę wyników albo włącz powiadomienia mailowe – nowe ogłoszenia
          pojawią się tutaj.
        </p>
      ) : (
        <ul className="listing-list">
          {items.map((p) => (
            <li key={p.id} className="pending-row">
              <a className="listing-row unseen" href={queueLink(p.url, filter)} target="_blank" rel="noreferrer">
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
                      {p.deal && p.deal_margin != null && (
                        <span className="badge v-buy" title="Szacowany zysk z odsprzedaży sprawnego egzemplarza">
                          okazja +{money(p.deal_margin)}
                        </span>
                      )}
                      {p.damaged && <span className="badge seen-changed">usterka?</span>}
                      {p.kind === "part" && <span className="badge">część</span>}
                      {p.excluded_reason && (
                        <span className="badge" title="Normalnie odfiltrowane – widoczne tylko w trybie „wszystko”">
                          {p.excluded_reason}
                        </span>
                      )}
                      <span className="muted">{SOURCES[p.source] ?? p.source}</span>
                      {p.origin === "email" && <span className="muted">· z maila</span>}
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

/** Stan poczty z powiadomieniami: ostatnie maile, ręczne sprawdzenie, wgranie .eml do testu. */
function MailPanel({ onChecked }: { onChecked: () => void }) {
  const [status, setStatus] = useState<MailStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.mailStatus().then(setStatus).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const run = async (action: () => Promise<Record<string, unknown>>) => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await action();
      setMsg(
        r.duplicate
          ? "Ten mail był już przetworzony."
          : `Gotowe: ofert w mailach ${r.offers ?? r.processed ?? 0}, nowych w kolejce ${r.new ?? 0}, okazji ${r.deals ?? 0}, cen rynkowych ${r.market ?? 0}, części ${r.parts ?? 0}.`,
      );
      load();
      onChecked();
    } catch (e) {
      setMsg((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (!status) return null;
  const last = status.recent[0];
  return (
    <details className="mail-panel">
      <summary className="small">
        Poczta: {status.enabled ? `włączona (${status.account}, co ${status.poll_minutes} min)` : "wyłączona"}
        {last && ` · ostatni mail: ${date(last.processed_at, true)}`}
      </summary>
      {!status.enabled && (
        <p className="muted small">
          Ustaw w <code>.env</code>: IMAP_ENABLED=true, IMAP_USER, IMAP_PASSWORD (w Gmailu „hasło aplikacji”), potem{" "}
          <code>docker compose up -d mail api</code>. Na OLX / Allegro włącz powiadomienia e-mail dla obserwowanych
          wyszukiwań.
        </p>
      )}
      <div className="actions tight">
        <button disabled={busy || !status.enabled} onClick={() => run(() => api.mailCheck())}>
          {busy ? "Sprawdzam…" : "Sprawdź pocztę teraz"}
        </button>
        <button disabled={busy} onClick={() => file.current?.click()} title="Test bez IMAP: wgraj zapisany mail">
          Wgraj mail (.eml)
        </button>
        <input
          ref={file}
          type="file"
          accept=".eml,message/rfc822"
          hidden
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) run(() => api.mailImportEml(f));
            e.target.value = "";
          }}
        />
      </div>
      {msg && <p className="small">{msg}</p>}
      {status.recent.length > 0 && (
        <ul className="mail-recent small">
          {status.recent.map((m, i) => (
            <li key={i}>
              <span className="muted">{date(m.processed_at, true)}</span> {m.subject || "(bez tematu)"} –{" "}
              {m.offers} ofert, {m.new} nowych{m.deals ? `, ${m.deals} okazji` : ""}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
