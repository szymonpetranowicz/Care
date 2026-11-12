import { useEffect, useState } from "react";
import type { Outcome } from "../types";

interface Props {
  outcome: Outcome | null;
  price: number | null;
  busy: boolean;
  onSave: (o: Outcome) => Promise<boolean>;
}

const num = (v: string): number | null => (v.trim() === "" ? null : Number(v.replace(",", ".")));
const str = (v: number | null | undefined): string => (v == null ? "" : String(v));

/** Rzeczywisty wynik – z tych danych powstanie model ML, więc warto wypełniać rzetelnie. */
export function OutcomeForm({ outcome, price, busy, onSave }: Props) {
  const [bought, setBought] = useState(outcome?.bought ?? false);
  const [purchase, setPurchase] = useState(str(outcome?.purchase_price ?? price));
  const [parts, setParts] = useState(str(outcome?.parts_cost));
  const [hours, setHours] = useState(str(outcome?.hours_spent));
  const [repaired, setRepaired] = useState<"" | "yes" | "no">(
    outcome?.repaired == null ? "" : outcome.repaired ? "yes" : "no",
  );
  const [sold, setSold] = useState(str(outcome?.sold_price));
  const [soldAs, setSoldAs] = useState<Outcome["sold_as"]>(outcome?.sold_as ?? null);
  const [notes, setNotes] = useState(outcome?.notes ?? "");
  const [saved, setSaved] = useState(false);

  useEffect(() => setSaved(false), [bought, purchase, parts, hours, repaired, sold, soldAs, notes]);

  const save = async () => {
    const ok = await onSave({
      bought,
      purchase_price: num(purchase),
      actual_faults: outcome?.actual_faults ?? [],
      parts_cost: num(parts),
      hours_spent: num(hours),
      repaired: repaired === "" ? null : repaired === "yes",
      sold_price: num(sold),
      sold_as: soldAs,
      notes: notes.trim() || null,
    });
    setSaved(ok);
  };

  return (
    <section className="card">
      <details open={!!outcome}>
        <summary>
          <h3 className="inline">Wynik (kupiłem / naprawiłem / sprzedałem)</h3>
        </summary>
        <label className="check">
          <input type="checkbox" checked={bought} onChange={(e) => setBought(e.target.checked)} /> Kupiony
        </label>
        {bought && (
          <>
            <div className="grid-3">
              <label>
                Cena zakupu (zł)
                <input inputMode="decimal" value={purchase} onChange={(e) => setPurchase(e.target.value)} />
              </label>
              <label>
                Koszt części (zł)
                <input inputMode="decimal" value={parts} onChange={(e) => setParts(e.target.value)} />
              </label>
              <label>
                Czas pracy (h)
                <input inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value)} />
              </label>
              <label>
                Naprawiony
                <select value={repaired} onChange={(e) => setRepaired(e.target.value as "" | "yes" | "no")}>
                  <option value="">jeszcze nie wiem</option>
                  <option value="yes">tak</option>
                  <option value="no">nie</option>
                </select>
              </label>
              <label>
                Sprzedany za (zł)
                <input inputMode="decimal" value={sold} onChange={(e) => setSold(e.target.value)} />
              </label>
              <label>
                Sprzedany jako
                <select
                  value={soldAs ?? ""}
                  onChange={(e) => setSoldAs((e.target.value || null) as Outcome["sold_as"])}
                >
                  <option value="">–</option>
                  <option value="working">sprawny</option>
                  <option value="parts">na części</option>
                  <option value="kept">zostawiony</option>
                </select>
              </label>
            </div>
            <label>
              Notatki (co faktycznie było zepsute, co zaskoczyło)
              <textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
            </label>
          </>
        )}
        <div className="actions">
          <button className="primary" disabled={busy} onClick={save}>
            {busy ? "Zapisuję…" : saved ? "Zapisano ✓" : "Zapisz wynik"}
          </button>
        </div>
      </details>
    </section>
  );
}
