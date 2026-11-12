import { useCallback, useEffect, useState } from "react";
import { api, type ReferenceModel, type ReferencePrice } from "../api";
import { date, money, range } from "../labels";

/** Ceny sprawnych egzemplarzy zebrane przyciskiem „Sprawny – zapisz cenę” w rozszerzeniu. */
export function ReferencePrices() {
  const [models, setModels] = useState<ReferenceModel[]>([]);
  const [items, setItems] = useState<ReferencePrice[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.referencePrices();
      setModels(data.models);
      setItems(data.items);
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (id: number) => {
    await api.deleteReferencePrice(id).catch((e) => setError((e as Error).message));
    load();
  };

  return (
    <section className="card refs">
      <h3>Ceny rynkowe sprawnych egzemplarzy</h3>
      <p className="muted small">
        Najszybciej: otwórz w przeglądarce listę wyników dla <strong>sprawnych</strong> Maców (np. „macbook air
        m1”, „macbook pro 2019”) – rozszerzenie zapisze ceny z kafelków. Wyszukiwania „uszkodzony / na części” są
        pomijane. Pojedyncze ogłoszenie zapiszesz przyciskiem „Sprawny – zapisz cenę”. Ceny są przeliczane do
        konfiguracji bazowej; od 4 cen wycena bierze dolną połowę cen wystawienia (20–50%) minus 8% na negocjacje.
      </p>
      {error && <div className="banner error">{error}</div>}
      {models.length === 0 ? (
        <p className="muted">Brak zapisanych cen.</p>
      ) : (
        models.map((m) => (
          <div key={m.model_key} className="ref-model">
            <div className="row-top">
              <strong>{m.name}</strong>
              <span className={m.used ? "pos" : "muted"}>
                {m.used ? `rynek: ${range(m.min, m.max)}` : `${m.count}/4 cen`}
              </span>
            </div>
            <div className="muted small">
              Katalog: {m.catalog ? range(m.catalog[0], m.catalog[1]) : "–"}
              {m.base && ` · bazowo ${m.base[0]} GB / ${m.base[1]} GB`}
            </div>
            <ul className="ref-items">
              {items
                .filter((r) => r.model_key === m.model_key)
                .slice(0, 8)
                .map((r) => (
                  <li key={r.id}>
                    <span className="ref-title">
                      {r.url ? (
                        <a href={r.url} target="_blank" rel="noreferrer">
                          {r.title}
                        </a>
                      ) : (
                        r.title
                      )}
                      <span className="muted small">
                        {" · "}
                        {r.origin === "results" ? "z wyników" : "ręcznie"}
                        {" · "}
                        {[r.ram_gb && `${r.ram_gb} GB`, r.storage_gb && `${r.storage_gb} GB`]
                          .filter(Boolean)
                          .join(" / ") || "konfiguracja ?"}
                        {" · "}
                        {date(r.created_at)}
                      </span>
                    </span>
                    <span className="ref-price">
                      {money(r.price_pln)}
                      {r.base_price_pln !== r.price_pln && (
                        <span className="muted small"> (baz. {money(r.base_price_pln)})</span>
                      )}
                    </span>
                    <button className="ghost small-btn" title="Usuń" onClick={() => remove(r.id)}>
                      ✕
                    </button>
                  </li>
                ))}
            </ul>
            {items.filter((r) => r.model_key === m.model_key).length > 8 && (
              <p className="muted small">
                … i {items.filter((r) => r.model_key === m.model_key).length - 8} więcej
              </p>
            )}
          </div>
        ))
      )}
    </section>
  );
}
