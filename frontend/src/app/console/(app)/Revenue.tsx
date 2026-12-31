import { fcfa, monthName, type Finance } from "./types";

const short = new Intl.DateTimeFormat("fr-FR", { month: "short", timeZone: "UTC" });

/** Income and costs of each month, over a year: two bars a month, the figures on hover or focus, and the same in a table. */
export function Revenue({ history }: { history: Finance["history"] }) {
  const top = Math.max(...history.map((m) => Math.max(m.revenue, m.cost)));
  return (
    <section className="panel revenue" aria-labelledby="rev">
      <h2 id="rev">Revenus et dépenses</h2>
      {top <= 0 ? <p className="muted">Vos revenus et vos dépenses apparaîtront ici, mois par mois.</p> : <>
        <p className="legend"><span className="in">Revenus</span><span className="exp">Dépenses</span></p>
        <div className="chart">
          <span className="max" aria-hidden="true">{fcfa(top)}</span>
          <ul>
            {history.map((m) => (
              <li key={m.month} tabIndex={0} aria-label={`${monthName(m.month)} : revenus ${fcfa(m.revenue)}, dépenses ${fcfa(m.cost)}`}>
                <span className="tip" aria-hidden="true"><b>{monthName(m.month)}</b>Revenus : {fcfa(m.revenue)}<br />Dépenses : {fcfa(m.cost)}<br />Reste : {fcfa(m.margin)}</span>
                <span className="pair"><i style={{ "--v": m.revenue / top } as React.CSSProperties} /><i className="exp" style={{ "--v": m.cost / top } as React.CSSProperties} /></span>
                <small aria-hidden="true">{short.format(new Date(m.month)).replace(".", "")}</small>
              </li>
            ))}
          </ul>
        </div>
        <details><summary>Bilan des 12 mois</summary>
          <div className="wide"><table className="figures">
            <thead><tr><th scope="col">Mois</th><th scope="col">Revenus</th><th scope="col">Dépenses</th><th scope="col">Reste</th></tr></thead>
            <tbody>{history.toReversed().map((m) => (
              <tr key={m.month}><th scope="row">{monthName(m.month)}</th><td>{fcfa(m.revenue)}</td><td>{fcfa(m.cost)}</td><td className={m.margin < 0 ? "neg" : ""}>{fcfa(m.margin)}</td></tr>
            ))}</tbody>
            <tfoot><tr><th scope="row">Total</th>{(["revenue", "cost", "margin"] as const).map((k) => <td key={k}>{fcfa(history.reduce((s, m) => s + m[k], 0))}</td>)}</tr></tfoot>
          </table></div>
        </details>
      </>}
    </section>
  );
}
