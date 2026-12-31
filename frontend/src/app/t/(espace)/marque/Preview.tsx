import { Icon } from "@/components/Icon";
import { Logo } from "@/components/Logo";
import type { Brand } from "@/lib/types";

/** What a client of the organisation sees: the email, then the page it opens. Follows every setting of the page. */
export function Preview({ brand, sender, host, focus }: { brand: Brand; sender: string; host: string; focus: string }) {
  return (
    <aside className="pv" aria-label="Aperçu en direct" style={{ "--brand": brand.color } as React.CSSProperties} data-focus={focus}>
      <h2>Ce que voit votre client</h2>
      <div className="mail">
        <div className="from">
          <Logo tenant={brand} size={34} />
          <div><b>{brand.app_name}</b><span key={sender} className="fresh">{sender}</span></div>
        </div>
        <div className="mt">{brand.app_name}</div>
        <div className="mb"><p>Aïcha Kouassi vous invite à signer «&nbsp;Contrat de prestation 2027&nbsp;»</p><span className="btn">Ouvrir le document</span></div>
      </div>
      <div className="phone">
        <div className="urlbar"><Icon name="lock" size={12} /><span key={host} className="fresh">{host}</span></div>
        <div className="hd"><Logo tenant={brand} size={24} /><span>{brand.app_name}</span></div>
        <div className="bd"><div className="sheet" aria-hidden="true"><i /><i /><i /><i /><i /></div></div>
        <div className="act"><span className="btn">Signer le document</span></div>
      </div>
    </aside>
  );
}
