import { type FormEvent, useState } from "react";
import { api } from "../api";
import type { ListingDetail } from "../types";

export function ImportForm({ onImported }: { onImported: (d: ListingDetail) => void }) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [url, setUrl] = useState("");
  const [posted, setPosted] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const d = await api.importListing({
        title: title.trim(),
        description: description.trim(),
        price_pln: price ? Number(price.replace(",", ".")) : null,
        url: url.trim() || null,
        posted_at: posted ? new Date(`${posted}T12:00`).toISOString() : null,
      });
      onImported(d);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="card import-form" onSubmit={submit}>
      <h2>Nowe ogłoszenie</h2>
      <div className="grid-2">
        <label>
          Tytuł
          <input required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="MacBook Air M1 zbity ekran" />
        </label>
        <label>
          Cena (zł)
          <input inputMode="decimal" value={price} onChange={(e) => setPrice(e.target.value)} placeholder="850" />
        </label>
      </div>
      <label>
        Data dodania ogłoszenia
        <input type="date" value={posted} onChange={(e) => setPosted(e.target.value)} />
      </label>
      <label>
        Link do ogłoszenia
        <input type="url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://www.olx.pl/d/oferta/..." />
      </label>
      <label>
        Opis (wklej całość, łącznie z parametrami)
        <textarea rows={7} value={description} onChange={(e) => setDescription(e.target.value)} />
      </label>
      {error && <div className="banner error">{error}</div>}
      <div className="actions">
        <button className="primary" disabled={busy || !title.trim()}>
          {busy ? "Analizuję… (do ~1 min przy pierwszym uruchomieniu LLM)" : "Dodaj i oceń"}
        </button>
      </div>
    </form>
  );
}
