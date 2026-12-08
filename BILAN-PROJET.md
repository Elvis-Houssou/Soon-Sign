# Bilan du projet « Soon Sign » : scan + signature électronique en marque blanche

> Document d'analyse, mis à jour le 8 décembre 2026. Nom retenu : **Soon Sign**, plateforme de Soon (filiale).

---

## 1. Le produit en une phrase

Une plateforme **SaaS B2B en marque blanche** qui permet à une entreprise de **scanner ou importer un document**, de l'**envoyer par email ou par lien** à une ou plusieurs personnes, qui pourront **le lire (ou passer la lecture), cocher « Lu et approuvé » et signer**. La signature s'appose automatiquement **en bas de la dernière page** (ou à un endroit défini), et un **certificat de preuve** est généré.

Chaque entreprise cliente a **sa propre version** : son nom, son logo, ses couleurs, son domaine, ses emails.
Exemple : la plateforme s'appelle *Soon Sign* → vendue à « Les Métis », elle devient **« Les Métis Sign »**, sur `sign.lesmetis.com`, avec les emails envoyés par `noreply@lesmetis.com`.

---

## 2. Ce que ça implique vraiment (les 5 gros sujets)

| Sujet | Pourquoi c'est important | Niveau de difficulté |
|---|---|---|
| **Valeur juridique de la signature** | C'est ce que les entreprises achètent : une preuve opposable en cas de litige. Sans dossier de preuve solide, c'est juste une image collée sur un PDF. | Élevé |
| **Multi-entreprises (multi-tenant) + marque blanche** | Chaque client doit voir *sa* plateforme et ne jamais voir les données d'un autre. | Moyen-élevé |
| **Manipulation PDF** (affichage, apposition, scellement) | Cœur technique : afficher, feuilleter, poser la signature au bon endroit, verrouiller le fichier. | Moyen |
| **Scan depuis le téléphone** | Détection des bords, redressement, netteté, multi-pages, poids du fichier. | Moyen |
| **Sécurité & confidentialité** | Contrats, pièces d'identité, documents RH : fuite = mort du produit. | Élevé |

### 2.1 Le point juridique (à lire en premier)

- **Trois niveaux de signature électronique** (modèle européen eIDAS, repris par beaucoup de législations africaines, dont l'espace OHADA/UEMOA) :
  1. **Simple** : clic + nom + traçabilité. Suffisant pour la majorité des documents courants (bons de commande, devis, PV, documents RH internes, contrats commerciaux simples).
  2. **Avancée** : signataire identifié de façon fiable (OTP SMS/email + vérification), lien unique signataire ↔ document, toute modification détectable. **C'est la cible réaliste pour la V1/V2.**
  3. **Qualifiée** : certificat délivré par un prestataire agréé, avec vérification d'identité en face à face ou vidéo. Nécessite un partenaire certifié, pas à construire soi-même.
- **« Lu et approuvé » n'a pas de valeur juridique propre** (en droit français notamment). Ce qui compte, c'est la preuve du consentement. **Mais les clients y tiennent culturellement → on le garde** comme mention visible + case à cocher, et on l'enregistre dans le dossier de preuve.
- **Le vrai atout du produit, c'est le dossier de preuve** :
  - empreinte numérique (hash SHA-256) du document avant et après signature ;
  - date/heure horodatée, adresse IP, appareil/navigateur ;
  - email + code OTP vérifié (et/ou SMS) ;
  - **pages réellement consultées et temps passé** (et le fait qu'il a choisi de « passer la lecture »), ce qui est un vrai plus ;
  - document final **scellé** (signature numérique PDF, format PAdES) : toute modification ultérieure est visible dans Adobe Reader ;
  - **certificat de preuve** en PDF annexé (récapitulatif de tout ça).
- **Marché cible : Côte d'Ivoire.** Textes à faire valider par un juriste ivoirien :
  - **Loi n° 2013-546** relative aux transactions électroniques : reconnaissance de l'écrit et de la signature électroniques ;
  - **Loi n° 2013-450** sur la protection des données à caractère personnel : déclaration ou autorisation auprès de l'**ARTCI**, conditions de transfert des données hors du pays (selon l'hébergement retenu) ;
  - régime des prestataires de services de confiance, sous l'autorité de l'ARTCI (utile pour la signature qualifiée en V3) ;
  - durée de conservation légale des documents signés.

---

## 3. Les acteurs (rôles)

| Rôle | Qui | Ce qu'il fait |
|---|---|---|
| **Super-admin** | Toi (l'éditeur) | Crée les entreprises clientes, gère les abonnements, la marque blanche, le support. |
| **Admin entreprise** | Le responsable chez le client | Configure son logo/couleurs/domaine, invite ses collaborateurs, voit tous les documents, factures. |
| **Membre / Agent** | Employés du client | Scanne, envoie, suit ses documents. |
| **Signataire externe** | Client final, partenaire, agence | **Sans compte**. Reçoit un lien, lit, signe. |
| **Observateur / copie** (optionnel) | RH, juriste… | Reçoit le document signé, ne signe pas. |

---

## 4. Le parcours principal

```
EXPÉDITEUR                                         SIGNATAIRE
──────────                                         ──────────
1. Scanner (caméra) ou importer (PDF, image, Word)
2. Recadrer / réordonner / supprimer des pages
3. Ajouter les signataires (nom, email, téléphone)
4. Choisir : signature auto en bas de la dernière page
   OU placer les zones (glisser-déposer)
5. Message + date limite → ENVOYER ─────────────►  6. Reçoit email / SMS / WhatsApp / lien
                                                   7. Ouvre (code OTP si activé)
                                                   8. Feuillette le document (zoom, pages)
                                                      ou clique « Passer et signer »
                                                   9. Coche « Lu et approuvé »
                                                  10. Signe : dessin au doigt / tapé / image
                                                  11. Confirme → signature posée sur le PDF
12. Notification « Signé » ◄─────────────────────  13. Reçoit sa copie signée par email
14. Télécharge PDF signé + certificat de preuve
```

**États d'un document** : Brouillon → Envoyé → Ouvert → Consulté → Signé partiellement → **Terminé** (ou Refusé / Expiré / Annulé).

---

## 5. Fonctionnalités, par priorité

### 5.1 MVP : ce qu'il faut pour vendre au 1er client

**Documents**
- Import PDF / JPG / PNG ; conversion Word → PDF.
- **Scan caméra** depuis le navigateur mobile (pas besoin d'app) : détection des bords, redressement, filtre « document » noir & blanc, multi-pages, compression.
- Réorganiser / supprimer / pivoter les pages.

**Envoi**
- Un ou plusieurs signataires ; ordre **parallèle** ou **séquentiel**.
- Envoi par **email** + **lien copiable** (à coller dans WhatsApp, etc.).
- **Signature automatique en bas de la dernière page** (zone par défaut), ou **placement manuel** des zones par glisser-déposer.
- Date d'expiration, message personnalisé, **relance** manuelle et automatique.

**Côté signataire (le moment le plus important de l'expérience)**
- Visionneuse PDF fluide sur mobile : feuilleter, zoomer, compteur de pages.
- Bouton **« Passer et signer »** (sa décision est enregistrée).
- Case **« Lu et approuvé »** + mention ajoutée sur le document à côté de la signature, avec date, lieu (optionnel) et nom.
- Signature **dessinée**, **tapée** (police manuscrite) ou **image importée**.
- Vérification par **code OTP email**.
- **Refuser** avec un motif.
- Copie signée envoyée automatiquement.

**Preuve & sécurité**
- Dossier de preuve complet (§2.1) + certificat PDF.
- Scellement PAdES du PDF final.
- Liens à jeton unique, longs et imprévisibles, avec expiration.
- Stockage chiffré, HTTPS partout.

**Marque blanche (minimum vendable)**
- Nom de l'application, logo, couleur principale, favicon.
- Sous-domaine : `lesmetis.soonsign.ci`.
- Nom d'expéditeur dans les emails (« Les Métis Sign »).

**Tableau de bord**
- Liste des documents avec statut, filtres, recherche.
- Historique / journal d'activité par document.

**Administration**
- Super-admin : créer une entreprise, activer/désactiver, choisir son plan.
- Admin entreprise : inviter/retirer des membres, paramètres de marque.

### 5.2 V2 : ce qui fait monter en gamme et en prix

- **Domaine personnalisé** (`sign.lesmetis.com`) avec certificat SSL automatique.
- **Emails envoyés depuis le domaine du client** (configuration SPF/DKIM guidée).
- **OTP par SMS** et **envoi par WhatsApp** (énorme en Afrique de l'Ouest).
- **Modèles** de documents réutilisables (contrat type avec zones déjà placées).
- **Champs à remplir** par le signataire : date, texte, case à cocher, initiales (paraphe) sur chaque page.
- **Paraphe automatique** sur chaque page (pratique courante dans les contrats francophones).
- **Détection automatique** de la zone « Signature : ____ » dans le texte du PDF pour y poser la signature.
- Envoi en masse (un document → 200 employés, ex. règlement intérieur).
- Équipes / services / agences au sein d'une entreprise, avec permissions.
- Application installable (**PWA**) aux couleurs du client.
- Statistiques : délai moyen de signature, taux de signature.
- Multilingue (FR/EN pour commencer).

### 5.3 V3 : entreprises plus grosses

- **API + webhooks** (pour que l'ERP/CRM du client envoie des documents tout seul).
- Intégrations : Google Drive, OneDrive, Dropbox.
- **Vérification d'identité** (photo de la pièce + selfie) → signature avancée renforcée.
- **Signature qualifiée** via un prestataire certifié partenaire.
- OCR (texte recherchable dans les scans) et classement automatique.
- SSO entreprise (Google Workspace, Microsoft 365).
- Archivage à valeur probante longue durée, rétention configurable.
- Signature en présentiel sur tablette (au guichet de l'agence).
- Hébergement dédié pour les gros clients (banques, assurances).

### 5.4 Coffre-fort documentaire : rien ne se perd (MVP, demandé par Elvis)

Tous les documents, scans et preuves sont **conservés sur la plateforme** et mis à jour automatiquement après chaque signature.

**Ce qui est stocké pour chaque document (le « dossier »)**
| Élément | Quand | Modifiable ? |
|---|---|---|
| Scan / fichier **original** importé | À l'import | Jamais |
| Version envoyée (après recadrage et réorganisation) | À l'envoi | Jamais |
| Version après **chaque signature** (signataire 1, 2…) | À chaque signature | Jamais (nouvelle version à chaque fois) |
| **Version finale scellée** | Quand tous ont signé | Jamais |
| **Certificat de preuve** PDF | Quand tous ont signé | Jamais |
| Journal d'événements (envoi, ouverture, pages lues, OTP, signature, refus) | En continu | Ajout seulement |

**Organisation**
- **Dossiers et sous-dossiers** par entreprise (ex. RH > Contrats 2026), plus des étiquettes.
- Rattachement d'un document à un **client / partenaire / agence** pour retrouver tout son historique.
- Recherche par nom, signataire, statut, date, dossier.
- Droits d'accès : chaque membre voit ses documents, l'admin voit tout, avec partage possible par dossier.

**Garanties anti-perte**
- **Versions immuables** : une signature crée une nouvelle version et ne remplace jamais l'ancienne.
- **Empreinte (hash) de chaque fichier** stockée en base, avec vérification périodique que le fichier n'a pas été altéré.
- **Corbeille** avec délai (30 jours). Suppression définitive réservée à l'admin, journalisée et **impossible sur un document signé** pendant la durée de conservation (par défaut **10 ans**).
- Stockage R2 avec **versioning d'objets** et verrouillage en écriture (« object lock ») pour les documents signés.
- **Sauvegardes** : base Neon (restauration à un instant précis) + copie quotidienne des fichiers dans un second emplacement.
- **Export** à tout moment : un dossier ou tout le compte en ZIP (PDF signés + certificats + journal CSV), pour que le client ne soit jamais prisonnier.
- **Durée de conservation** : **10 ans par défaut** (usage courant pour les documents commerciaux et comptables, notamment dans l'espace OHADA), réglable par entreprise. À confirmer avec le juriste ivoirien.

**Quotas** : l'espace de stockage fait partie des plans (§8) ; au-delà, achat d'espace supplémentaire.

---

## 6. La marque blanche en détail

Comment une même plateforme devient « Les Métis Sign » :

| Élément personnalisable | MVP | V2 |
|---|---|---|
| Nom de l'application | ✅ | |
| Logo, favicon | ✅ | |
| Couleur principale (+ secondaire) | ✅ | |
| Sous-domaine `client.soonsign.ci` | ✅ | |
| Nom d'expéditeur des emails | ✅ | |
| Domaine propre `sign.client.com` | | ✅ |
| Emails depuis le domaine du client | | ✅ |
| Textes / mentions légales personnalisés | | ✅ |
| Police de caractères | | ✅ |
| App installable aux couleurs du client (PWA) | | ✅ |
| Masquer totalement « Propulsé par Soon Sign » | | ✅ (plan premium) |

**Principe technique** : une seule application, une seule base de données. À chaque requête, on reconnaît l'entreprise à partir du domaine, on charge sa « fiche de marque » et on applique ses couleurs via des variables CSS. Les données de chaque entreprise sont **cloisonnées au niveau de la base** (règles de sécurité par ligne), pas seulement dans le code. Ajouter un client = remplir un formulaire, aucun redéploiement.

---

## 7. Stack technique (décidée le 8/12/2026)

**Décisions d'Elvis** : base **Neon (PostgreSQL)**, back-end **Python + FastAPI**. Le reste est ma proposition.

| Couche | Choix | Pourquoi |
|---|---|---|
| Back-end / API | **Python + FastAPI** ✅ *décidé* | Python est excellent pour le PDF et l'image : c'est un vrai avantage ici. |
| Base de données | **Neon PostgreSQL** ✅ *décidé* | Postgres serverless, branches de base pour tester. |
| Cloisonnement des entreprises | **Row-Level Security Postgres** : FastAPI fait `SET app.tenant_id = …` à chaque requête, les règles RLS filtrent tout | Fonctionne sur Neon comme sur n'importe quel Postgres. Une erreur de code ne peut pas fuiter les données d'un autre client. |
| Authentification | Gérée **dans FastAPI** : mots de passe hachés (argon2), jetons JWT courts + cookie de rafraîchissement, OTP email/SMS pour les signataires | Neon ne fait que la base. Les signataires n'ont pas de compte, donc une auth maison simple est la plus adaptée. |
| Stockage des fichiers | **Cloudflare R2** (compatible S3), chiffré, liens signés temporaires | Neon n'a pas de stockage de fichiers. R2 n'a pas de frais de sortie. |
| Front-end | **Next.js + TypeScript** (mon choix) | Reconnaît l'entreprise selon le sous-domaine, bon support de Motion et GSAP. |
| Interface | **Tailwind CSS** + **shadcn/ui** | Thème piloté par variables CSS, idéal pour la marque blanche. |
| Animations | **Motion** (micro-interactions) + **GSAP** (séquences : apparition de la signature, succès, landing) | Comme demandé. |
| Affichage PDF (navigateur) | **PDF.js** | Standard, fonctionne sur mobile. |
| Apposer signature + mention | **pypdf + reportlab** (Python) | Écrit la signature, « Lu et approuvé », le nom et la date sur le PDF. |
| Scellement PAdES + horodatage | **pyHanko** (Python) | Bibliothèque de référence : signature PDF, horodatage, validation long terme. |
| Amélioration des scans | Détection des bords dans le navigateur (**OpenCV.js**) + nettoyage côté serveur (**OpenCV Python**) | Le téléphone cadre, le serveur nettoie et compresse. |
| Tâches de fond | **arq** ou **Celery** + Redis | Emails, relances, génération des PDF. |
| Emails | **Resend** ou **Postmark** | Bonne délivrabilité, domaines par client. |
| SMS / WhatsApp | Fournisseur local ivoirien ou Twilio / API WhatsApp Business | V2. |
| Hébergement | Front sur Vercel ; API sur Railway, Render ou Fly.io ; Neon région UE (Francfort) | Simple, avec domaines personnalisés automatisés. À revoir si l'ARTCI exige un hébergement local. |
| Paiement des abonnements | **Mobile money** (CinetPay, FedaPay, Wave) + carte | Indispensable en Côte d'Ivoire. |

**Mobile** : on commence en **web responsive + PWA**. Une vraie app (React Native) seulement si un client l'exige.

### 7.1 Niveau de signature : ma recommandation

Proposer les deux niveaux et laisser l'**expéditeur choisir pour chaque document**, avec un réglage par défaut au niveau de l'entreprise :

| Niveau | Contrôle du signataire | Usage type | Coût |
|---|---|---|---|
| **Simple** | Lien unique reçu par email | Documents internes, PV, bons, accusés de réception | Gratuit |
| **Avancée** (*par défaut*) | Lien + **code OTP** (email au MVP, SMS en V2), document scellé | Contrats, devis, engagements | Coût du SMS si utilisé |

Les deux produisent le même dossier de preuve. La signature avancée ajoute la vérification d'identité par code. La signature qualifiée arrivera en V3, via un prestataire agréé par l'ARTCI.

---

## 8. Modèle économique (pistes)

| Plan | Pour qui | Contenu | Prix indicatif à tester |
|---|---|---|---|
| **Starter** | PME | 3 utilisateurs, ~50 envois/mois, sous-domaine, logo + couleurs | Abonnement mensuel bas |
| **Business** | Entreprises moyennes, agences | Utilisateurs illimités, ~500 envois, domaine propre, SMS/WhatsApp, modèles | Abonnement + dépassement par envoi |
| **Entreprise** | Banques, assurances, administrations | API, SSO, identité vérifiée, hébergement dédié, sans mention « Soon Sign » | Sur devis + **frais d'installation** |

Revenus complémentaires : **frais de mise en place marque blanche** (one-shot), packs de SMS, signatures qualifiées refacturées, formation.

**Concurrents** : DocuSign, Yousign, Dropbox Sign, Universign, Docusign/Adobe Sign.
**Ta différence possible** : prix adapté au marché local, **marque blanche complète** (rare chez eux ou très cher), français natif, **WhatsApp + mobile money**, scan intégré, support de proximité, mention « Lu et approuvé » et paraphe conformes aux habitudes locales.

---

## 9. Comment démarrer (feuille de route)

**Phase 0 : valider (2-3 semaines)**
- Trouver **1 à 3 entreprises pilotes** et noter leurs documents réels (types, volumes, qui signe).
- Consulter un juriste sur le niveau de signature visé dans le pays cible.
- Choisir le nom et réserver le domaine.

**Phase 1 : maquettes (1-2 semaines)**
- Direction artistique de la marque *Soon Sign* + preuve que le thème change par client.
- Écrans à maquetter (avec Motion/GSAP pour les moments clés) :
  1. Landing page commerciale
  2. Connexion / tableau de bord
  3. Scan / import + recadrage
  4. Ajout des signataires + placement de la signature
  5. **Page signataire** (lecture → « Lu et approuvé » → signature) : *l'écran qui vend le produit*
  6. Écran de succès animé
  7. Paramètres de marque (aperçu en direct du changement de couleurs/logo)
  8. Console super-admin
- Démonstration : la même maquette affichée en « Soon Sign » puis en « Les Métis Sign ».

**Phase 2 : MVP (estimé à 6-10 semaines pour une équipe classique, nettement moins avec Claude qui développe sous la supervision d'Elvis)**
1. Socle : auth, entreprises, membres, thème dynamique.
2. Import PDF + visionneuse + envoi par email/lien.
3. Page signataire + apposition de la signature + OTP email.
4. Dossier de preuve + scellement + certificat.
5. Scan caméra.
6. Tableau de bord, relances, notifications.
7. Console super-admin.

**Phase 3 : pilote (4 semaines)** : déploiement chez les clients pilotes, corrections, mesures (délai de signature, abandons).

**Phase 4 : V2 et commercialisation.**

---

## 10. Risques et points d'attention

| Risque | Parade |
|---|---|
| Valeur juridique contestée | Dossier de preuve solide + scellement + avis juridique local. |
| Fuite de données entre entreprises | Cloisonnement au niveau base de données + tests automatiques dédiés. |
| Lien de signature intercepté | Jeton unique + expiration + OTP. |
| Emails en spam (surtout avec domaines clients) | Fournisseur spécialisé + SPF/DKIM/DMARC configurés par client. |
| Scans illisibles | Filtres + contrôle de netteté + aperçu avant envoi. |
| Coûts SMS | Les facturer en packs, privilégier OTP email / WhatsApp. |
| Trop de fonctionnalités avant le 1er client | Tenir le MVP du §5.1, le reste attend un client qui le demande. |

---

## 11. Décisions prises et questions ouvertes

**Décidé** (8/12/2026) :
- marché de départ : **Côte d'Ivoire** ;
- stack : **Neon PostgreSQL + Python/FastAPI** (détails au §7) ;
- niveaux de signature : **simple et avancée**, au choix de l'expéditeur, avancée par défaut (§7.1) ;
- équipe : **Elvis supervise, Claude développe**. Le planning du §9 peut être resserré.
- plateforme portée par **Soon** (filiale), nom **Soon Sign**, sous-domaines de la forme `client.soonsign.ci` ;
- **coffre-fort documentaire** dans le MVP : originaux, versions signées, preuves, jamais rien de perdu (§5.4) ;
- le reste du bilan est validé par Elvis.

**Encore ouvert** :
1. ~~Nom définitif~~ → **Soon Sign** (décidé). Vérifier la marque OAPI et réserver `soonsign.ci` / `soonsign.com`.
2. Y a-t-il déjà une entreprise pilote, et dans quel secteur ?
3. L'ARTCI impose-t-elle un hébergement des données en Côte d'Ivoire ? (à confirmer avec le juriste)

---

## 12. Propositions de nom (plateforme de Soon)

Principe pour la marque blanche : le produit a son nom, chaque client a un **sous-domaine** et un nom affiché de la forme « [Client] Sign ».

| # | Nom | Idée | Sous-domaine client | Remarque |
|---|---|---|---|---|
| 1 | **Paraf** | Le paraphe, geste familier dans les contrats francophones | `lesmetis.paraf.ci` | Court, français, facile à retenir. **Mon préféré.** |
| 2 | **Soon Sign** | Signature de lien direct avec la maison mère | `lesmetis.soonsign.com` | Très clair, fait gamme (Soon Pay, Soon…). Moins distinctif. |
| 3 | **Signoon** | Sign + Soon fondus en un mot | `lesmetis.signoon.com` | Original, garde l'ADN Soon. Se prononce bien en français et en anglais. |
| 4 | **Griffe** | « La griffe » = la signature, le cachet | `lesmetis.griffe.ci` | Élégant, évoque l'autorité. Mot courant, donc plus dur à déposer. |
| 5 | **Approuvé** | Reprend la mention « Lu et approuvé » | `lesmetis.approuve.ci` | Le nom dit le produit. Accent gênant pour les domaines. |
| 6 | **Visa by Soon** | Le visa administratif, le « bon pour accord » | — | ⚠️ Conflit avec la marque Visa, à écarter. Cité pour mémoire. |
| 7 | **Sceau** / **Seel** | Le sceau qui authentifie | `lesmetis.seel.app` | Met en avant la sécurité et la preuve. |
| 8 | **Kalo** | Court, sonore, sans sens figé | `lesmetis.kalo.ci` | Nom « coquille vide » à remplir par la marque. Facile à déposer. |

**Avant de choisir** : vérifier la disponibilité de la marque (OAPI pour l'Afrique francophone, INPI si besoin en France) et des domaines `.ci` / `.com`. Je n'ai pas fait ces vérifications.
