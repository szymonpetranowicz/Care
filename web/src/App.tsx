import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type SortKey, type StatusView } from "./api";
import { ImportForm } from "./components/ImportForm";
import { ListingDetailView } from "./components/ListingDetail";
import { DonorPanel } from "./components/DonorPanel";
import { FilterPanel } from "./components/FilterPanel";
import { ListingList } from "./components/ListingList";
import { PendingList } from "./components/PendingList";
import { CheckFreshness } from "./components/CheckFreshness";
import { ReferencePrices } from "./components/ReferencePrices";
import { PartsSearch } from "./components/PartsSearch";
import { applyFilters, type Filters, loadFilters, saveFilters } from "./filters";
import { VERDICT } from "./labels";
import type { ListingSummary, Verdict } from "./types";

export interface Names {
  model: (key: string | null) => string;
  fault: (key: string) => string;
}

const FILTERS: (Verdict | "all")[] = ["all", "buy", "maybe", "ask", "donor", "skip"];
type View = StatusView | "pending";

const VIEWS: [StatusView, string][] = [
  ["active", "Aktywne"],
  ["favorites", "★ Ulubione"],
  ["bought", "Kupione"],
  ["archived", "Archiwum"],
];

const viewFromHash = (): View => (window.location.hash.startsWith("#/pending") ? "pending" : "active");

function idFromHash(): number | null {
  const m = window.location.hash.match(/^#\/listing\/(\d+)/);
  return m ? Number(m[1]) : null;
}

export function App() {
  const [items, setItems] = useState<ListingSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Verdict | "all">("all");
  const [sort, setSort] = useState<SortKey>("profit");
  const [view, setViewState] = useState<View>(viewFromHash);
  const [pendingCount, setPendingCount] = useState(0);
  const setView = (v: View) => {
    setViewState(v);
    if (v === "pending") window.location.hash = "#/pending";
    else if (window.location.hash.startsWith("#/pending")) window.location.hash = "";
  };
  const [showRefs, setShowRefs] = useState(false);
  const [showParts, setShowParts] = useState(false);
  const [filters, setFiltersState] = useState<Filters>(loadFilters);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [version, setVersion] = useState(0);
  const setFilters = (f: Filters) => {
    setFiltersState(f);
    saveFilters(f);
  };
  const [selected, setSelected] = useState<number | null>(idFromHash);
  const [showImport, setShowImport] = useState(false);
  const [models, setModels] = useState<Record<string, string>>({});
  const [faults, setFaults] = useState<Record<string, string>>({});

  const refreshPendingCount = useCallback(() => {
    api
      .pending()
      .then((d) => setPendingCount(d.total))
      .catch(() => {});
  }, []);

  const refresh = useCallback(async () => {
    refreshPendingCount();
    if (view === "pending") return;
    try {
      const data = await api.listings(sort, view);
      setItems(data.items);
      setError(null);
    } catch (e) {
      setError(`Nie można połączyć się z API: ${(e as Error).message}`);
    }
  }, [sort, view, refreshPendingCount]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Po powrocie z karty OLX/Allegro (rozszerzenie mogło coś dodać) – odśwież listę i licznik
  useEffect(() => {
    const onFocus = () => refresh();
    window.addEventListener("focus", onFocus);
    const timer = setInterval(refreshPendingCount, 60_000);
    return () => {
      window.removeEventListener("focus", onFocus);
      clearInterval(timer);
    };
  }, [refresh, refreshPendingCount]);

  useEffect(() => {
    api
      .models()
      .then((m) => setModels(Object.fromEntries(m.map((x) => [x.key, x.name]))))
      .catch(() => {});
    api
      .faults()
      .then((f) => setFaults(Object.fromEntries(f.map((x) => [x.key, x.name]))))
      .catch(() => {});
    const onHash = () => {
      setSelected(idFromHash());
      if (window.location.hash.startsWith("#/pending")) setViewState("pending");
    };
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

  // Otwarte ogłoszenie oznaczamy jako sprawdzone (w bazie – widać to też na innych urządzeniach)
  useEffect(() => {
    if (!selected) return;
    api
      .markViewed(selected)
      .then(({ viewed_at }) =>
        setItems((list) =>
          list.map((i) => (i.id === selected ? { ...i, viewed_at, changed_since_view: false } : i)),
        ),
      )
      .catch(() => {});
  }, [selected]);

  return (
    <div className={`app ${selected ? "has-selection" : ""}`}>
      <header className="topbar">
        <h1>
          I'll take care <span className="muted">· naprawy Apple</span>
        </h1>
        <div className="topbar-actions">
          <button className={showParts ? "active" : ""} onClick={() => setShowParts((v) => !v)}>
            {showParts ? "Zamknij szukanie" : "Szukam części"}
          </button>
          <button className={showRefs ? "active" : ""} onClick={() => setShowRefs((v) => !v)}>
            {showRefs ? "Zamknij ceny" : "Ceny rynkowe"}
          </button>
          <button className="primary" onClick={() => setShowImport((v) => !v)}>
            {showImport ? "Zamknij" : "+ Dodaj ogłoszenie"}
          </button>
        </div>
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

      {showParts && <PartsSearch onOpen={(id) => open(id)} />}

      {showRefs && <ReferencePrices />}

      {error && <div className="banner error">{error}</div>}

      <main className="layout">
        <section className="list-pane">
          <nav className="views">
            {VIEWS.map(([v, label]) => (
              <button key={v} className={`tab ${view === v ? "active" : ""}`} onClick={() => setView(v)}>
                {label}
              </button>
            ))}
            <button
              className={`tab ${view === "pending" ? "active" : ""}`}
              onClick={() => setView("pending")}
              title="Ogłoszenia z otwieranych list wyników, których jeszcze nie ma w Care"
            >
              Nowe{pendingCount > 0 && <span className="count">{pendingCount}</span>}
            </button>
          </nav>
          {view === "pending" ? (
            <PendingList onCount={setPendingCount} />
          ) : (
          <>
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
                <option value="easy">najłatwiejsze naprawy</option>
                <option value="posted">najnowsze ogłoszenia</option>
                <option value="seen">ostatnio dodane do Care</option>
              </select>
            </label>
          </div>
          {view === "active" && <CheckFreshness version={version} />}
          <ListingList
            items={visible}
            selected={selected}
            onSelect={open}
            names={names}
            onFavorite={async (id, fav) => {
              setItems((list) => list.map((i) => (i.id === id ? { ...i, favorite: fav } : i)));
              try {
                await api.setFavorite(id, fav);
                setVersion((v) => v + 1);
              } catch (e) {
                setError((e as Error).message);
              }
              refresh();
            }}
          />
          </>
          )}
        </section>

        <section className="main-pane">
          {selected ? (
            <>
              <div className="detail-pane">
                <ListingDetailView
                  id={selected}
                  names={names}
                  onBack={() => open(null)}
                  onChanged={() => {
                    refresh();
                    setVersion((v) => v + 1);
                  }}
                  onDeleted={() => {
                    refresh();
                    open(null);
                  }}
                />
              </div>
              <aside className="donor-pane">
                <DonorPanel id={selected} version={version} onSelect={open} />
              </aside>
            </>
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
