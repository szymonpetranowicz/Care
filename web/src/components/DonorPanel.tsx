import { useEffect, useState } from "react";
import { api, type DonorMatch, type DonorsResponse, type InventoryPart } from "../api";
import { money, range, VERDICT } from "../labels";
import { profitClass } from "./ListingList";

interface Props {
  id: number;
  version: number; // zmienia się po przeliczeniu ogłoszenia → odśwież dopasowania
  onSelect: (id: number) => void;
}

export function DonorPanel({ id, version, onSelect }: Props) {
  const [data, setData] = useState<DonorsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .donors(id)
      .then((d) => !cancelled && (setData(d), setError(null)))
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, [id, version]);

  if (error) return <div className="pad muted">Dawcy: {error}</div>;
  if (!data) return <div className="pad muted">Szukam dawców…</div>;

  return (
    <div className="donors">
      <section>
        <h3>Potencjalni dawcy</h3>
        {!data.model_key ? (
          <p className="muted small">
            Najpierw trzeba ustalić model (np. w „Twoich uwagach”), żeby szukać dawców.
          </p>
        ) : data.needs.length === 0 ? (
          <p className="muted small">Nie wiadomo, jakich części potrzeba – brak rozpoznanych usterek.</p>
        ) : (
          <>
            <p className="muted small">Potrzebne: {data.needs.map((n) => n.name).join(", ")}</p>
            {data.donors.length === 0 ? (
              <p className="muted small">Brak pasujących egzemplarzy w bazie.</p>
            ) : (
              data.donors.map((m) => <MatchCard key={m.id} m={m} onSelect={onSelect} mode="donor" />)
            )}
            {data.part_offers.length > 0 && (
              <>
                <h4 className="sub">Ogłoszenia samych części</h4>
                {data.part_offers.map((o) => (
                  <button key={`${o.part}-${o.id}`} className="match" onClick={() => onSelect(o.id)}>
                    <div className="row-top">
                      <span className="row-title">{o.title}</span>
                      <span className="row-price">{money(o.price_pln)}</span>
                    </div>
                    <div className="small">
                      {o.part_name} · <span className={o.rank === 0 ? "pos" : o.rank >= 2 ? "warn" : "muted"}>{o.compat}</span>
                    </div>
                  </button>
                ))}
              </>
            )}
          </>
        )}
      </section>

      <section>
        <h3>Części do odzysku z tego egzemplarza</h3>
        {!data.model_key ? (
          <p className="muted small">Nieznany model – nie da się ustalić, które części są osobne.</p>
        ) : (
          <ul className="parts">
            {data.parts.map((p) => (
              <PartRow key={p.part} p={p} />
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3>Może być dawcą dla</h3>
        {data.recipients.length === 0 ? (
          <p className="muted small">Brak egzemplarzy w bazie, którym ten mógłby oddać części.</p>
        ) : (
          data.recipients.map((m) => <MatchCard key={m.id} m={m} onSelect={onSelect} mode="recipient" />)
        )}
      </section>

      <p className="muted small">
        Dopasowanie po modelu z katalogu. Zgodność części potwierdź numerem płyty / części przed zakupem.
      </p>
    </div>
  );
}

function MatchCard({
  m,
  onSelect,
  mode,
}: {
  m: DonorMatch;
  onSelect: (id: number) => void;
  mode: "donor" | "recipient";
}) {
  return (
    <button className="match" onClick={() => onSelect(m.id)}>
      <div className="row-top">
        <span className="row-title">{m.title}</span>
        <span className="row-price">{money(m.price_pln)}</span>
      </div>
      <div className="row-meta">
        {m.verdict && <span className={`badge v-${m.verdict}`}>{VERDICT[m.verdict]}</span>}
        <span className="small">
          {mode === "donor" ? "Da: " : "Przyda się: "}
          {m.covers.map((c) => c.name).join(", ")}
        </span>
      </div>
      {m.missing.length > 0 && (
        <div className="small muted">Nie pokrywa: {m.missing.map((c) => c.name).join(", ")}</div>
      )}
      {mode === "donor" && (
        <div className="small">
          Części osobno: {range(m.parts_value_min, m.parts_value_max)}
          <br />
          Bilans zakupu dawcy:{" "}
          <span className={profitClass(m.net_min, m.net_max)}>{range(m.net_min, m.net_max)}</span>
        </div>
      )}
      {m.warnings.length > 0 && (
        <ul className="match-warn">
          {m.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}
    </button>
  );
}

const STATUS: Record<InventoryPart["status"], string> = {
  ok: "sprawna",
  unknown: "stan nieznany",
  check: "do sprawdzenia",
  locked: "zablokowana",
  integrated: "wlutowana",
  damaged: "uszkodzona",
};

function PartRow({ p }: { p: InventoryPart }) {
  const memory = p.part === "ram" || p.part === "storage";
  return (
    <li className={`part st-${p.status} ${memory && p.status !== "integrated" ? "part-memory" : ""}`}>
      <div className="part-top">
        <span>{p.name}</span>
        <span className="part-status">{STATUS[p.status]}</span>
      </div>
      {(p.value_min != null || p.note) && (
        <div className="small muted">
          {p.value_min != null && <>~{range(p.value_min, p.value_max)}</>}
          {p.value_min != null && p.note && " · "}
          {p.note}
        </div>
      )}
    </li>
  );
}
