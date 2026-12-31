import { STAMP } from "./zone";

/** The block stamp.py::stamp will print, with sample values, scaled the same way inside its zone. */
export function StampPreview({ name, receipt }: { name: string; receipt: boolean }) {
  const [w, h] = STAMP, mid = w / 2;
  const today = new Date();
  const fit = (size: number, width: number) => Math.min(size, width / (Math.max(1, name.length) * 0.5));
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" height="100%" aria-hidden="true" textAnchor="middle" fontFamily="'Times New Roman', Times, serif" fontWeight={400} fill="#0B1440">
      <rect x={1} y={1} width={w - 2} height={h - 2} rx={6} fill="none" stroke="#1B2FB3" />
      <text x={mid} y={26} fontSize={17} fontWeight={700} fontStyle="italic">{receipt ? `« Reçu le ${today.toLocaleDateString("fr-FR")} »` : "« Lu et approuvé »"}</text>
      <path d={`M${mid - 40} 35Q${mid} 32.5 ${mid + 42} 34`} fill="none" stroke="#1B2FB3" strokeWidth={0.8} strokeLinecap="round" />
      <text x={mid} y={51} fontSize={10}>Fait à <tspan fontWeight={700}>…</tspan>{receipt ? ", à … h …" : `, le ${today.toLocaleDateString("fr-FR", { dateStyle: "long" })}`}</text>
      <text x={mid} y={92} fontSize={fit(34, 210)} fontFamily="var(--font-script)" fill="#1B2FB3">{name}</text>
      <path d={`M${mid - 48} 96H${mid + 48}`} stroke="#0B1440" strokeWidth={0.6} />
      <text x={mid} y={109} fontSize={fit(10.5, 164)} fontWeight={700}>{name}</text>
    </svg>
  );
}
