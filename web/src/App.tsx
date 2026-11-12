import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { ImportForm } from "./components/ImportForm";
import { ListingDetailView } from "./components/ListingDetail";
import { ListingList } from "./components/ListingList";
import { VERDICT } from "./labels";
import type { ListingSummary, Verdict } from "./types";

export interface Names {
  model: (key: string | null) => string;
  fault: (key: string) => string;
}

const FILTERS: (Verdict | "all")[] = ["all", "buy", "maybe", "ask", "donor", "skip"];

function idFromHash(): number | null {
  const m = window.location.hash.match(/^#\/listing\/(\d+)/);
  return m ? Number(m[1]) : null;
}

export function App() {
  const [items, setItems] = useState<ListingSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Verdict | "all">("all");
  const [selected, setSelected] = useState<number | null>(idFromHash);
  const [showImport, setShowImport] = useState(false);
  const [models, setModels] = useState<Record<string, string>>({});
  const [faults, setFaults] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    try {
      const data = await api.listings();
      setItems(data.items);
      setError(null);
    } catch (e) {
      setError(`Nie można połączyć się z API: ${(e as Error).message}`);
    }
  }, []);

  useEffect(() => {
    refresh();
    api.models().then((m) => setModels(Object.fromEntries(m.map((x) => [x.key, x.name])))).catch(() => {});
    api.faults().then((f) => setFaults(Object.fromEntries(f.map((x) => [x.key, x.name])))).catch(() => {});
    const onHash = () => setSelected(idFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [refresh]);

  const names: Names = useMemo(
    () => ({
      model: (key) => (key ? (models[key] ?? key) : "Nieznany model"),
      fault: (key) => faults[key] ?? key,
    }),
    [models, faults],
  );

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: items.length };
    for (const i of items) if (i.verdict) c[i.verdict] = (c[i.verdict] ?? 0) + 1;
    return c;
  }, [items]);

  const visible = filter === "all" ? items : items.filter((i) => i.verdict === filter);

  const open = (id: number | null) => {
    window.location.hash = id ? `#/listing/${id}` : "";
    setSelected(id);
  };

  return (
    <div className={`app ${selected ? "has-selection" : ""}`}>
      <header className="topbar">
        <h1>
          I'll take care <span className="muted">· naprawy Apple</span>
        </h1>
        <button className="primary" onClick={() => setShowImport((v) => !v)}>
          {showImport ? "Zamknij" : "+ Dodaj ogłoszenie"}
        </button>
      </header>

      {showImport && (
        <ImportForm
          onImported={(d) => {
            setShowImport(false);
            refresh();
            open(d.id);
          }}
        />
      )}

      {error && <div className="banner error">{error}</div>}

      <main className="layout">
        <section className="list-pane">
          <nav className="filters">
            {FILTERS.map((f) => (
              <button key={f} className={`chip ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
                {f === "all" ? "Wszystkie" : VERDICT[f]}
                <span className="count">{counts[f] ?? 0}</span>
              </button>
            ))}
          </nav>
          <ListingList items={visible} selected={selected} onSelect={open} names={names} />
        </section>

        <section className="detail-pane">
          {selected ? (
            <ListingDetailView id={selected} names={names} onBack={() => open(null)} onChanged={refresh} />
          ) : (
            <div className="empty">
              <p>Wybierz ogłoszenie z listy albo dodaj nowe.</p>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
