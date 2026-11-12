import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type SortKey } from "./api";
import { ImportForm } from "./components/ImportForm";
import { ListingDetailView } from "./components/ListingDetail";
import { FilterPanel } from "./components/FilterPanel";
import { ListingList } from "./components/ListingList";
import { applyFilters, type Filters, loadFilters, saveFilters } from "./filters";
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
  const [sort, setSort] = useState<SortKey>("profit");
  const [filters, setFiltersState] = useState<Filters>(loadFilters);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const setFilters = (f: Filters) => {
    setFiltersState(f);
    saveFilters(f);
  };
  const [selected, setSelected] = useState<number | null>(idFromHash);
  const [showImport, setShowImport] = useState(false);
  const [models, setModels] = useState<Record<string, string>>({});
  const [faults, setFaults] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    try {
      const data = await api.listings(sort);
      setItems(data.items);
      setError(null);
    } catch (e) {
      setError(`Nie można połączyć się z API: ${(e as Error).message}`);
    }
  }, [sort]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    api
      .models()
      .then((m) => setModels(Object.fromEntries(m.map((x) => [x.key, x.name]))))
      .catch(() => {});
    api
      .faults()
      .then((f) => setFaults(Object.fromEntries(f.map((x) => [x.key, x.name]))))
      .catch(() => {});
    const onHash = () => setSelected(idFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const names: Names = useMemo(
    () => ({
      model: (key) => (key ? (models[key] ?? key) : "Nieznany model"),
      fault: (key) => faults[key] ?? key,
    }),
    [models, faults],
  );

  // Filtry z panelu działają przed werdyktem, więc liczniki na chipach pokazują wynik po filtrowaniu.
  const filtered = useMemo(() => applyFilters(items, filters, names.model), [items, filters, names]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: filtered.length };
    for (const i of filtered) if (i.verdict) c[i.verdict] = (c[i.verdict] ?? 0) + 1;
    return c;
  }, [filtered]);

  const visible = filter === "all" ? filtered : filtered.filter((i) => i.verdict === filter);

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
          <FilterPanel
            value={filters}
            onChange={setFilters}
            open={filtersOpen}
            onToggle={() => setFiltersOpen((v) => !v)}
            shown={visible.length}
            total={items.length}
          />
          <nav className="filters">
            {FILTERS.map((f) => (
              <button key={f} className={`chip ${filter === f ? "active" : ""}`} onClick={() => setFilter(f)}>
                {f === "all" ? "Wszystkie" : VERDICT[f]}
                <span className="count">{counts[f] ?? 0}</span>
              </button>
            ))}
          </nav>
          <div className="sortbar">
            <label>
              Sortuj:
              <select value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
                <option value="profit">potencjalny zysk</option>
                <option value="posted">najnowsze ogłoszenia</option>
                <option value="seen">ostatnio dodane do Care</option>
              </select>
            </label>
          </div>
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
