import { type FormEvent, useEffect, useState } from "react";
import { api, assetUrl, type PartHit, type PartsSearchResponse } from "../api";
import { money, range } from "../labels";
import type { CatalogModel } from "../types";

interface Props {
  onOpen: (id: number) => void;
}

/** "A1989 ekran" → ogłoszenia samych części, egzemplarze-dawcy z bazy i części z list wyników. */
export function PartsSearch({ onOpen }: Props) {
  const [q, setQ] = useState("");
  const [modelKey, setModelKey] = useState("");
  const [part, setPart] = useState("");
  const [models, setModels] = useState<CatalogModel[]>([]);
  const [parts, setParts] = useState<{ part: string; name: string }[]>([]);
  const [data, setData] = useState<PartsSearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.models().then(setModels).catch(() => {});
    api.partTypes().then(setParts).catch(() => {});
  }, []);

  const search = async (e?: FormEvent) => {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setData(await api.partsSearch({ q, model_key: modelKey || undefined, part: part || undefined }));
    } catch (err) {
      setData(null);
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const total = data ? data.offers.length + data.donors.length + data.pending.length : 0;

  return (
    <section className="card parts-search">
      <h3>Szukam części</h3>
      <form className="parts-form" onSubmit={search}>
        <input
          className="search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="np. A1989 ekran, A1466 bateria, air m1 płyta"
          autoFocus
        />
        <select value={modelKey} onChange={(e) => setModelKey(e.target.value)} title="Model (gdy nie wpisano numeru A)">
          <option value="">model z opisu</option>
          {models.map((m) => (
            <option key={m.key} value={m.key}>
              {m.name}
            </option>
          ))}
        </select>
        <select value={part} onChange={(e) => setPart(e.target.value)} title="Część (gdy nie wpisano)">
          <option value="">część z opisu</option>
          {parts.map((p) => (
            <option key={p.part} value={p.part}>
              {p.name}
            </option>
          ))}
        </select>
        <button className="primary" disabled={busy || (!q.trim() && (!modelKey || !part))}>
          {busy ? "Szukam…" : "Szukaj"}
        </button>
      </form>

      {error && <div className="banner error">{error}</div>}

      {data && (
        <>
          <p className="muted small">
            <strong className="text">
              {data.model_name} · {data.part_name}
            </strong>
            {data.a_numbers.length > 0 && <> · numery A modelu: {data.a_numbers.join(", ")}</>}
            {data.part_value_min != null && (
              <> · część kupiona osobno zwykle ~{range(data.part_value_min, data.part_value_max)}</>
            )}
          </p>
          {total === 0 && <p className="muted">Brak pasujących ogłoszeń w bazie.</p>}
          <HitGroup
            title="Ogłoszenia samych części"
            hits={data.offers}
            onOpen={onOpen}
            empty="Brak – przeglądaj wyniki np. „matryca A1932”, rozszerzenie je zapisze."
          />
          <HitGroup
            title="Egzemplarze w bazie, które mogą oddać tę część"
            hits={data.donors}
            onOpen={onOpen}
            empty="Brak egzemplarzy tego modelu ze sprawną tą częścią."
          />
          <HitGroup title="Z list wyników (jeszcze nieotwarte)" hits={data.pending} onOpen={onOpen} />
          <p className="muted small">
            Zgodność po modelu z katalogu. „Inny numer A” w obrębie modelu bywa niezgodny (np. A1706 z Touch Barem i
            A1708 bez) – potwierdź numer części.
          </p>
        </>
      )}
    </section>
  );
}

const STATUS_LABEL: Record<string, string> = { ok: "sprawna", unknown: "stan nieznany", check: "do sprawdzenia" };

function HitGroup({
  title,
  hits,
  onOpen,
  empty,
}: {
  title: string;
  hits: PartHit[];
  onOpen: (id: number) => void;
  empty?: string;
}) {
  if (!hits.length && !empty) return null;
  return (
    <div className="hit-group">
      <h4>
        {title} <span className="muted">({hits.length})</span>
      </h4>
      {!hits.length ? (
        <p className="muted small">{empty}</p>
      ) : (
        <ul className="hits">
          {hits.map((h) => (
            <li key={`${h.kind}-${h.id}`} className="hit">
              {h.photo ? (
                <img
                  className="thumb"
                  src={h.kind === "pending_part" ? h.photo : assetUrl(h.photo)}
                  alt=""
                  loading="lazy"
                  referrerPolicy="no-referrer"
                />
              ) : (
                <div className="thumb empty-thumb" />
              )}
              <div className="hit-body">
                <div className="row-top">
                  {h.kind === "pending_part" ? (
                    <a className="row-title" href={h.url ?? "#"} target="_blank" rel="noreferrer">
                      {h.title}
                    </a>
                  ) : (
                    <button className="link row-title" onClick={() => onOpen(h.id)}>
                      {h.title}
                    </button>
                  )}
                  <span className="row-price">{money(h.price_pln)}</span>
                </div>
                <div className="small">
                  <span className={h.rank === 0 ? "pos" : h.rank >= 2 ? "warn" : "muted"}>{h.compat}</span>
                  {h.part_status && <span className="muted"> · część: {STATUS_LABEL[h.part_status]}</span>}
                  {h.bought && <span className="badge">kupione – masz go</span>}
                </div>
                {h.note && <div className="muted small">{h.note}</div>}
                {h.url && h.kind !== "pending_part" && (
                  <a className="small" href={h.url} target="_blank" rel="noreferrer">
                    ogłoszenie ↗
                  </a>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
