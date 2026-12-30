# Suivi, accusé de réception, collègues en suivi, vérification à l'ouverture, copies

Date : 30/12/2026. Validé dans la conversation par Elvis (les points marqués « choix de Claude » restent à confirmer en relisant).

## Pourquoi

Les entreprises clientes envoient surtout des documents dont il faut **prouver la réception** (pièces de justice, notifications RH). Elles veulent :
savoir où en est chaque destinataire, imposer la façon de signer, associer des collègues et des responsables, et être sûres que seul le destinataire ouvre le document.

## Ce qui existe déjà (ne pas refaire)

- Statut par signataire (En attente, Envoyé, Ouvert, Signé, Refusé), pages lues et journal : sur la fiche du document.
- Choix lire ou signer directement, laissé au signataire, noté dans la preuve.
- Code par email avant de signer (niveau avancé).
- Destinataires « Reçoit une copie » (`role = cc`), qui reçoivent les copies finales.
- Lien copiable et bouton WhatsApp après l'envoi.

## Ce qu'on construit

### 1. Suivi sur le tableau de bord
- Chaque ligne affiche une pastille par signataire, couleur selon l'état (envoyé, ouvert non signé, signé), avec une infobulle : « Awa : ouvert le 12/12 à 10 h, non signé ».
- Nouveau filtre « Ouverts, non signés ».
- L'API de liste renvoie, pour chaque document, la liste courte des signataires (nom, statut, date d'ouverture, date de signature). La date d'ouverture vient de l'événement `opened`.

### 2. Mode de signature, choisi par l'expéditeur
Nouveau champ `Document.mode` : `approval` (défaut), `read_required`, `receipt`.

| Mode | Parcours du signataire | Mention sur le PDF |
|---|---|---|
| `approval` « Lu et approuvé » | Comme aujourd'hui : lire ou signer directement | « Lu et approuvé » |
| `read_required` « Lecture obligatoire » | Signer n'apparaît qu'après avoir vu toutes les pages ; le serveur refuse la signature sinon (422) | « Lu et approuvé » |
| `receipt` « Accusé de réception » | Signe d'abord, sans ouvrir ; le document s'ouvre ensuite en lecture | « Reçu le JJ/MM/AAAA à HH h MM » |

- En mode `receipt` : pas de bouton « Refuser » et pas de case « Lu et approuvé ». Le document est terminé dès que tous ont accusé réception. Pas de réserves ni de contestation : ce n'est pas le rôle de l'application (décision d'Elvis).
- Le certificat et le journal nomment le mode.
- Choix dans l'assistant, étape Signataires, sous forme de trois cartes radio avec une phrase d'explication chacune.

### 3. Collègues en suivi (facultatif)
- Nouvelle table `document_watchers (tenant_id, document_id, user_id)`.
- Facultatif : à l'envoi, un sélecteur « Mettre des collègues en suivi (facultatif) » liste les membres actifs (hors expéditeur).
- Ajout et retrait aussi depuis la fiche du document, par l'expéditeur ou un administrateur.
- Un collègue en suivi voit le document dans sa liste (filtre « Je suis en suivi ») et sa fiche, télécharge les PDF. Il ne peut ni annuler, ni relancer, ni supprimer, ni modifier.
- Emails aux collègues en suivi : à chaque signature, et quand tout est signé (avec les copies finales).

### 4. Vérification avant d'ouvrir le document
Nouveau champ `Signer.channel` : `email` ou `link` (lien partagé, par exemple WhatsApp).

- `email` : invitation par email (comme aujourd'hui). En niveau avancé, le code à 6 chiffres est envoyé **avant d'afficher le document**. Le code vérifié vaut pour la signature : pas de deuxième code.
- `link` : pas d'email envoyé, l'email devient facultatif, le **téléphone devient obligatoire**. En niveau avancé, à l'ouverture, on demande « Confirmez votre numéro de téléphone » ; il doit correspondre à celui saisi par l'expéditeur (comparaison des chiffres seulement, indicatif +225 accepté ou non). 5 essais maximum, puis le lien est bloqué et l'expéditeur doit le renvoyer.
- Tant que la vérification n'est pas faite, l'API ne renvoie ni le PDF ni le nombre de pages : seulement le titre, l'expéditeur, l'entreprise et l'adresse ou le numéro masqués.
- La vérification est mémorisée pour ce lien par un cookie de session signé (12 h), et enregistrée dans le journal (`identity_verified`, avec la méthode).
- **SMS plus tard** : la vérification passe par une interface `Verifier` (méthodes `email_code`, `phone_match`, puis `sms_code`) pour qu'ajouter un fournisseur SMS ne touche qu'un fichier.
- Niveau simple : le lien suffit, comme aujourd'hui (choix de Claude : « simple » veut dire sans vérification).
- Limite assumée : la confirmation du numéro prouve qu'on connaît le numéro, pas qu'on possède le téléphone. Le code par SMS corrigera ce point.

### 5. Personnes en copie, prévenues
- À l'envoi : « Marie Konan vous a mis en copie de « Contrat de travail », envoyé à Awa Traoré. » Sans lien vers le document.
- À la fin : les copies finales, comme aujourd'hui.
- Pas d'email en cas de refus (décision d'Elvis).
- Une personne en copie a toujours un email (choix de Claude : une copie sans email ne sert à rien).

## Données et migrations
Migration `0005` :
- `documents.mode text not null default 'approval'`
- `signers.channel text not null default 'email'`, `signers.email` devient nullable, `signers.verify_attempts int default 0`, `signers.verified_at timestamptz null`
- table `document_watchers` avec RLS comme les autres tables, contrainte unique `(document_id, user_id)`.

Unicité des emails à l'envoi : seulement entre destinataires qui en ont un. Les signataires `link` sans email reçoivent leurs copies finales en téléchargeant depuis l'écran de fin (choix de Claude).

## Hors périmètre
SMS et WhatsApp automatiques (fournisseur payant), contestation après réception, notifications dans l'application.

## Tests
- Backend : chaque mode (dont refus de signature avant lecture complète en `read_required`), PDF caché avant vérification, code email puis signature sans second code, numéro correct et faux, blocage après 5 essais, droits d'un collègue en suivi (lecture oui, annulation non), emails aux copies à l'envoi.
- Frontend : cartes de mode dans l'assistant, sélecteur de collègues, écran de vérification, pastilles et filtre du tableau de bord.
- E2E : parcours accusé de réception par lien avec confirmation du numéro.
