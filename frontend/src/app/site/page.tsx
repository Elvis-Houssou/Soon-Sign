import { Icon } from "@/components/Icon";
import { SoonSymbol } from "@/components/Logo";
import { HeroDemo } from "./HeroDemo";
import { SiteMotion } from "./SiteMotion";
import { WhiteLabel } from "./WhiteLabel";

const PLANS = [
  { name: "Starter", price: "25 000", per: true, who: "Pour les petites équipes.", cta: "Commencer l'essai",
    items: ["3 utilisateurs", "50 documents par mois", "Votre logo et votre couleur", "5 Go de coffre-fort"] },
  { name: "Business", price: "75 000", per: true, who: "Pour les entreprises et les agences.", cta: "Commencer l'essai", main: true,
    items: ["Utilisateurs illimités", "500 documents par mois", "Votre propre domaine et vos emails", "Codes par SMS, envoi WhatsApp", "50 Go de coffre-fort"] },
  { name: "Entreprise", price: "Sur devis", per: false, who: "Banques, assurances, administrations.", cta: "Nous contacter",
    items: ["Volumes sur mesure", "Connexion à vos logiciels (API)", "Vérification d'identité", "Sans mention Soon Sign"] },
];

const FAQ = [
  ["La signature électronique est-elle valable en Côte d'Ivoire ?", "Oui. La loi n° 2013-546 relative aux transactions électroniques reconnaît la signature électronique. Soon Sign conserve, pour chaque document, les éléments qui permettent de prouver qui a signé, quand, et que le document n'a pas été modifié."],
  ["Mes signataires doivent-ils créer un compte ?", "Non. Ils ouvrent le lien reçu par email ou WhatsApp, lisent le document s'ils le souhaitent, puis signent avec le doigt ou la souris."],
  ["Où sont stockés mes documents ?", "Dans votre coffre-fort Soon Sign, chiffrés, avec une sauvegarde quotidienne dans un second emplacement. Vous pouvez tout exporter à tout moment."],
];

const PROOFS = ["Identité confirmée par un code envoyé au signataire", "Date, heure, adresse IP et appareil de chaque action",
  "Pages réellement lues, ou choix de signer sans lire", "Document scellé : la moindre modification est détectée",
  "Toutes les versions conservées, de l'original au document final"];

export default function Site() {
  const contact = process.env.NEXT_PUBLIC_CONTACT_EMAIL;
  return (
    <div className="site">
      <SiteMotion />
      <noscript><style>{".site *{visibility:visible!important}"}</style></noscript>
      <div className="nav-bar">
        <header className="wrap nav-top">
          <a className="brand" href="#"><SoonSymbol size={36} />soon sign</a>
          <nav aria-label="Sections"><a href="#comment">Comment ça marche</a><a href="#preuve">La preuve</a><a href="#tarifs">Tarifs</a><a className="btn" href="#demo">Demander une démo</a></nav>
        </header>
        <div className="scroll-progress" aria-hidden="true" />
      </div>
      <div className="wrap">
        <section className="hero">
          <div>
            <h1>Faites signer vos documents, même depuis un téléphone.</h1>
            <p className="lead">Scannez, envoyez par email ou WhatsApp, recevez le document signé avec « Lu et approuvé » et une preuve solide. Aux couleurs de votre entreprise.</p>
            <div className="cta"><a className="btn lg" href="#demo">Demander une démo</a><a className="btn lg ghost" href="#comment">Voir comment ça marche</a></div>
          </div>
          <HeroDemo />
        </section>
      </div>

      <section className="block" id="comment"><div className="wrap">
        <h2>Trois étapes, aucun papier à imprimer</h2>
        <ol className="how" aria-label="Les trois étapes">
          <li><h3>Scannez ou importez</h3><p>Photographiez le document avec votre téléphone, ou importez un PDF ou un fichier Word.</p></li>
          <li><h3>Envoyez</h3><p>Ajoutez les signataires. Ils reçoivent un lien par email, ou vous le partagez sur WhatsApp. Pas de compte à créer pour eux.</p></li>
          <li><h3>Recevez le document signé</h3><p>Chacun lit, ou signe directement. La signature et « Lu et approuvé » se placent en bas de la dernière page. Tout est rangé dans votre coffre-fort.</p></li>
        </ol>
      </div></section>

      <section className="block" id="preuve"><div className="wrap">
        <h2>Une signature qui tient en cas de litige</h2>
        <p className="sub">Pour chaque document, Soon Sign constitue un dossier de preuve et l&apos;archive avec le document signé pendant 10 ans.</p>
        <div className="proof-grid">
          <ul className="proof-list">{PROOFS.map((p) => <li key={p}><Icon name="check" /><span>{p}</span></li>)}</ul>
          <div className="cert" aria-label="Exemple de certificat de preuve">
            <h3><Icon name="shield" />Certificat de preuve</h3>
            <dl>
              <dt>Document</dt><dd>Contrat de prestation 2027</dd>
              <dt>Signataire</dt><dd>Koffi Yao, k••••@gmail.com</dd>
              <dt>Vérification</dt><dd>Code par email, validé à 14:31:52</dd>
              <dt>Lecture</dt><dd>4 pages sur 4, 6 min 12 s</dd>
              <dt>Signature</dt><dd>08/12/2026 à 14:32:07 (GMT)</dd>
              <dt>Appareil</dt><dd>Android, Chrome, 102.xx.xx.17</dd>
              <dt>Empreinte</dt><dd><code>SHA-256 9f2c…a41e</code></dd>
            </dl>
          </div>
        </div>
      </div></section>

      <section className="block"><div className="wrap">
        <h2>Votre plateforme, à votre nom</h2>
        <WhiteLabel />
      </div></section>

      <section className="block" id="tarifs"><div className="wrap">
        <h2>Des tarifs pensés pour les entreprises ivoiriennes</h2>
        <p className="sub">Paiement par mobile money ou par carte. 30 jours d&apos;essai, sans engagement.</p>
        <div className="plans">
          {PLANS.map((p) => (
            <div key={p.name} className={p.main ? "plan main" : "plan"}>
              <h3>{p.name}</h3>
              <p className="price">{p.price}{p.per && <small> FCFA / mois</small>}</p>
              <p className="muted small">{p.who}</p>
              <ul>{p.items.map((i) => <li key={i}><Icon name="check" />{i}</li>)}</ul>
              <a className={p.main ? "btn" : "btn ghost"} href="#demo">{p.cta}</a>
            </div>
          ))}
        </div>
      </div></section>

      <section className="block"><div className="wrap">
        <h2>Questions fréquentes</h2>
        <div className="faq">{FAQ.map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}</div>
      </div></section>

      <div className="wrap" id="demo">
        <div className="end">
          <h2>Voyons ensemble vos documents à faire signer.</h2>
          {contact && <a className="btn lg" href={`mailto:${contact}`} aria-label="Écrire à l'équipe Soon Sign">Demander une démo</a>}
        </div>
        <footer><span>Soon Sign, une plateforme Soon. Abidjan, Côte d&apos;Ivoire.</span></footer>
      </div>
    </div>
  );
}
