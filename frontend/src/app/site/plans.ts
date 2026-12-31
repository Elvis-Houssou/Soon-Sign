export type PlanId = "starter" | "business" | "enterprise";

/** Prices follow backend/app/billing.py; the advantages open on what they mean. */
export const PLANS: { id: PlanId; name: string; price: string; per: boolean; who: string; cta: string; main?: boolean; size: string[];
  includes: string[]; items: [title: string, detail: string][] }[] = [
  { id: "starter", name: "Starter", price: "25 000", per: true, who: "Pour les petites équipes.", cta: "Commencer l'essai",
    size: ["3 utilisateurs", "50 documents par mois", "5 Go de coffre-fort"], includes: [],
    items: [
      ["Signature avec preuve", "Chaque document signé est livré avec un certificat : qui a signé, quand, et depuis quel appareil. La moindre modification est détectée."],
      ["Scan, PDF et Word", "Prenez le document en photo avec votre téléphone, ou importez un fichier. Remettez les pages dans l'ordre avant l'envoi."],
      ["Votre logo et votre couleur", "Vos signataires voient le nom et les couleurs de votre entreprise, dans les emails comme sur la page de signature."],
    ] },
  { id: "business", name: "Business", price: "75 000", per: true, who: "Pour les entreprises et les agences.", cta: "Commencer l'essai", main: true,
    size: ["Utilisateurs illimités", "500 documents par mois", "50 Go de coffre-fort"], includes: ["Starter"],
    items: [
      ["Votre propre adresse", "Votre espace s'ouvre sur une adresse à vous, comme signe.votre-entreprise.com."],
      ["Vos emails à votre nom", "Les invitations partent de votre adresse email, et les réponses vous reviennent."],
      ["Codes par SMS ou WhatsApp", "Le signataire prouve son identité avec un code reçu sur son téléphone, en plus du code par email si vous le souhaitez."],
      ["Partage du lien par WhatsApp", "Vous envoyez le lien de signature dans une conversation WhatsApp, sans passer par l'email."],
    ] },
  { id: "enterprise", name: "Entreprise", price: "Sur devis", per: false, who: "Banques, assurances, administrations.", cta: "Demander un devis",
    size: ["Utilisateurs illimités", "Volumes sur mesure", "Coffre-fort sur mesure"], includes: ["Starter", "Business"],
    items: [
      ["Connexion à vos logiciels", "Vos outils envoient les documents à signer et récupèrent les documents signés, par API."],
      ["Vérification d'identité", "Un contrôle d'identité renforcé, défini avec vous selon vos obligations."],
      ["Sans mention Soon Sign", "Seul le nom de votre entreprise apparaît."],
    ] },
];
