# Suivi, accusé de réception, vérification à l'ouverture : plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Ajouter le suivi sur le tableau de bord, trois modes de signature (dont l'accusé de réception), des collègues en suivi facultatifs, une vérification d'identité avant l'ouverture, et les emails aux personnes en copie.

**Architecture:** Une migration ajoute `documents.mode`, `signers.channel`, `signers.verify_attempts`, rend `signers.email` nullable et crée `document_watchers`. La vérification passe par `app/services/verify.py` et un cookie signé par signataire. Le frontend modifie l'assistant (étape Signataires), la page de signature, le tableau de bord et la fiche.

**Tech Stack:** FastAPI, SQLAlchemy async, Alembic, PostgreSQL RLS, pytest ; Next.js 16, React 19, Vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-30-suivi-reception-verification-design.md`

## Global Constraints
- Textes de l'interface en français, ton de l'application existante, mêmes composants (`.btn`, `.badge`, `.card`, `Dialog`, `toast`).
- Toute nouvelle table : `tenant_id` + RLS identique aux autres (voir `migrations/versions/0001_initial.py`).
- Les événements sont immuables : ajout seulement.
- Niveau `simple` : aucune vérification à l'ouverture. Niveau `advanced` : vérification obligatoire avant titre complet, PDF, pages lues, signature.
- Canal `email` : vérification par code email (6 chiffres, mêmes limites que l'OTP actuel). Canal `link` : confirmation du numéro, 5 essais, puis 429 jusqu'à une relance de l'expéditeur.
- Mode `receipt` : pas de refus (409), mention « Reçu le JJ/MM/AAAA à HH h MM », signature possible sans lecture.
- Mode `read_required` : 422 « Lisez toutes les pages avant de signer » si une page n'a pas été vue.
- Collègues en suivi : lecture seule (liste, fiche, téléchargement). Écritures (annuler, relancer, corbeille, déplacer) : expéditeur ou admin uniquement.
- Copies (`cc`) : email obligatoire ; email à l'envoi (sans lien) et à la fin ; rien en cas de refus.
- Commits en français, terminés par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus
1. Un lien avancé transféré à un tiers : aucun contenu du document (PDF, nombre de pages, pages lues) ne doit fuiter avant vérification.
2. Un collègue en suivi ne doit pouvoir faire aucune écriture, y compris par les routes du coffre-fort.
3. Accusé de réception d'un seul signataire : le document se termine à la signature ; le signataire doit encore pouvoir lire et télécharger son exemplaire.
4. Numéros saisis sous des formes différentes (+225 07…, 0022507…, espaces) doivent correspondre.
5. Signataire par lien sans email : aucun envoi d'email vers une adresse vide, à aucun moment (invitation, relance, fin).

---

### Task 1: Migration et modèles
**Files:** Create `backend/migrations/versions/0005_tracking.py` ; Modify `backend/app/models.py`.
**Produces:** `Document.mode: str` (`approval|read_required|receipt`), `Signer.channel: str` (`email|link`), `Signer.email: str | None`, `Signer.verify_attempts: int`, `DocumentWatcher(tenant_id, document_id, user_id)` unique `(document_id, user_id)`.
- [ ] Migration up/down, RLS sur `document_watchers`, grants comme les autres tables.
- [ ] Modèles synchronisés ; `pytest` complet vert.
- [ ] Commit « feat: modèle — mode, canal, collègues en suivi ».

### Task 2: Envoi (canal, mode, copies, collègues)
**Files:** `backend/app/routers/documents.py`, `backend/app/mailer.py`, `backend/tests/test_send.py`.
**Produces:** `SignerIn.channel: Literal["email","link"] = "email"`, `SignerIn.email: str | None`, `SendIn.mode`, `SendIn.watchers: list[UUID] = []`; gabarit `cc_notice`.
- [ ] Tests : link sans email accepté si téléphone ; link sans téléphone → 422 ; cc sans email → 422 ; emails uniques seulement parmi ceux renseignés ; pas d'invitation email pour `link` ; email `cc_notice` à l'envoi ; watcher hors équipe ou désactivé → 422 ; watchers enregistrés.
- [ ] Implémentation, tests verts, commit.

### Task 3: Vérification avant ouverture
**Files:** Create `backend/app/services/verify.py` ; Modify `backend/app/routers/signing.py`, `backend/app/services/signing.py`, `backend/tests/test_signing.py`.
**Produces:** `POST /api/sign/{token}/verify` body `{code?: str, phone?: str}` → 204 + cookie `ss_sv_<signer.id.hex>` (path `/api/sign`, httponly, samesite lax, 12 h) ; `GET /api/sign/{token}` renvoie `verification: {required: bool, method: "email_code"|"phone_match", target: str}` et omet `page_count` tant que non vérifié ; `normalize_phone(s) -> str`.
- [ ] Tests : avancé non vérifié → details sans page_count, `/pdf`, `/viewed`, `/sign` → 403 ; code email correct → cookie, puis signature sans `otp` ; numéro correct sous 3 formats ; 5 mauvais numéros → 429 ; relance remet les essais à 0 ; niveau simple → aucune vérification ; événement `identity_verified` ; `opened` seulement après vérification.
- [ ] Signataire déjà signé : `GET` et `/pdf` restent accessibles (lecture, version finale si terminé), le reste → 410.
- [ ] Implémentation, tests verts, commit.

### Task 4: Modes de signature
**Files:** `backend/app/services/signing.py`, `backend/app/services/stamp.py`, `backend/app/services/certificate.py`, tests.
**Produces:** `stamp(..., mention: str = "Lu et approuvé")` ; certificat : ligne « Mode », libellé `identity_verified`.
- [ ] Tests : `read_required` sans toutes les pages → 422 ; `receipt` → mention « Reçu le … » dans le PDF, refus → 409 ; certificat contient le mode et la vérification.
- [ ] Implémentation, tests verts, commit.

### Task 5: Collègues en suivi, liste, fiche
**Files:** `backend/app/routers/documents.py`, `backend/app/routers/vault.py`, `backend/app/routers/signing.py`, tests.
**Produces:** `visible(q, user, watching=False)` ; `visible_doc(lock=False)` inclut les documents suivis ; `GET/POST /api/documents/{id}/watchers`, `DELETE /api/documents/{id}/watchers/{user_id}` (expéditeur ou admin) ; liste : `filter=watching|opened_unsigned`, chaque item a `signers: [{full_name, status, opened_at, signed_at}]` et `watching: bool` ; fiche : `mode`, `channel` par signataire, `sign_url` pour les signataires `link` en attente (expéditeur/admin), `watchers: [{id, full_name}]`, `can_edit: bool`.
- [ ] Tests : le collègue voit liste et fiche, ne peut ni annuler ni relancer ni mettre en corbeille ni déplacer (404) ; emails aux collègues à chaque signature et à la fin ; filtres.
- [ ] Implémentation, tests verts, commit.

### Task 6: Assistant
**Files:** `frontend/src/app/t/(espace)/documents/nouveau/{draft.ts,StepSigners.tsx,StepRecap.tsx}`, tests.
- [ ] Par destinataire : « Envoi » Email / Lien (WhatsApp) ; téléphone obligatoire pour Lien, email facultatif ; copies : email obligatoire.
- [ ] Trois cartes de mode ; sélecteur « Mettre des collègues en suivi (facultatif) » (membres actifs via `/api/team`, sauf moi).
- [ ] Récap : mode, collègues ; envoi avec `mode`, `watchers`, `channel`.
- [ ] Tests, commit.

### Task 7: Page de signature
**Files:** `frontend/src/app/t/s/[token]/SignFlow.tsx`, `sign.test.tsx`, CSS.
- [ ] Écran de vérification (code email ou numéro) avant le document quand `verification.required`.
- [ ] Mode `receipt` : feuille de signature en premier (« Je confirme avoir reçu ce document »), pas de Refuser, puis lecture et téléchargement.
- [ ] Mode `read_required` : Signer désactivé tant que toutes les pages ne sont pas lues ; plus de « Passer et signer ».
- [ ] Plus d'étape code dans la feuille de signature. Écran de fin avec « Télécharger mon exemplaire ».
- [ ] Tests, commit.

### Task 8: Tableau de bord et fiche
**Files:** `frontend/src/components/DocumentTable.tsx`, `frontend/src/app/t/(espace)/Dashboard.tsx`, `documents/[id]/Detail.tsx`, `lib/types.ts`, `lib/status.ts`, tests, CSS.
- [ ] Pastilles par signataire avec infobulle ; filtres « Ouverts, non signés » et « Je suis en suivi ».
- [ ] Fiche : mode, canal, lien copiable / WhatsApp pour les signataires par lien, section « Collègues en suivi » (ajout/retrait si `can_edit`), actions masquées si `!can_edit`.
- [ ] Tests, commit.

### Task 9: Parcours de bout en bout
**Files:** `frontend/e2e/reception.spec.ts`.
- [ ] Accusé de réception par lien, niveau avancé : confirmation du numéro, signature, lecture, document terminé sur le tableau de bord.
- [ ] Commit.
