import { Icon } from "@/components/Icon";
import { addMonth, monthName, today, type Finance } from "./types";

export function MonthPicker({ finance, onChange }: { finance: Finance; onChange: (month: string) => void }) {
  const month = finance.month;
  return (
    <div className="month" role="group" aria-label="Mois affiché">
      <button type="button" className="btn quiet" aria-label="Mois précédent" disabled={month <= finance.first_month} onClick={() => onChange(addMonth(month, -1))}><Icon name="chevron" size={16} /></button>
      <b aria-live="polite">{monthName(month)}</b>
      <button type="button" className="btn quiet nx" aria-label="Mois suivant" disabled={month.slice(0, 7) >= today().slice(0, 7)} onClick={() => onChange(addMonth(month, 1))}><Icon name="chevron" size={16} /></button>
    </div>
  );
}
