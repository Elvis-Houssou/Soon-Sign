import { Icon } from "@/components/Icon";
import { toast } from "@/components/ui";
import type { DnsRecord } from "@/lib/types";

export async function copy(text: string, done: string) {
  try {
    await navigator.clipboard.writeText(text);
    toast(done);
  } catch {
    toast("Copie impossible. Sélectionnez le texte à la main.");
  }
}

export const recordsText = (records: DnsRecord[]) => records.map((r) =>
  `Type : ${r.type}\nNom : ${r.name}\nValeur : ${r.value}${r.priority != null ? `\nPriorité : ${r.priority}` : ""}\n`).join("\n");

/** The lines to add at the domain's registrar, each value one click away from the clipboard. */
export function DnsLines({ records }: { records: DnsRecord[] }) {
  return (
    <ul className="dns-lines">
      {records.map((r, i) => (
        <li key={i}>
          <dl>
            <div><dt>Type</dt><dd><code>{r.type}</code></dd></div>
            {([["Nom", r.name], ["Valeur", r.value]] as const).map(([k, v]) => (
              <div key={k}><dt>{k}</dt><dd><code>{v}</code>
                <button type="button" className="copy" aria-label={`Copier : ${k.toLowerCase()} de la ligne ${i + 1}`} onClick={() => copy(v, `${k === "Nom" ? "Nom copié" : "Valeur copiée"}`)}><Icon name="copy" size={15} />Copier</button></dd></div>
            ))}
            {r.priority != null && <div><dt>Priorité</dt><dd><code>{r.priority}</code></dd></div>}
          </dl>
        </li>
      ))}
    </ul>
  );
}

export type Step = { title: string; state: "done" | "now" | "later"; children?: React.ReactNode };

/** Numbered path: finished steps are ticked, later ones show their title only. */
export function Steps({ steps }: { steps: Step[] }) {
  const current = steps.findIndex((s) => s.state === "now");
  return (
    <ol className="path">
      {steps.map((s, i) => (
        <li key={s.title} className={s.state} aria-current={i === current ? "step" : undefined}>
          <span className="mark" aria-hidden="true">{s.state === "done" ? <Icon name="check" size={16} /> : i + 1}</span>
          <div><b>{s.title}</b>{s.state === "done" && <span className="sr"> (fait)</span>}
            {s.state === "now" && s.children && <div className="body">{s.children}</div>}</div>
        </li>
      ))}
    </ol>
  );
}

export function Registrar({ domain }: { domain: string }) {
  return (
    <details className="help">
      <summary>Où trouver ces réglages ?</summary>
      <p>{domain} a été acheté chez un vendeur, par exemple OVH, LWS ou GoDaddy. Connectez-vous à votre compte chez ce vendeur, choisissez {domain}, puis ouvrez la page « Zone DNS ».</p>
    </details>
  );
}
