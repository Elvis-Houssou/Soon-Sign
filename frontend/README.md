# Soon Sign — frontend

Next.js 16 (App Router), React 19, TypeScript. Un seul serveur sert trois sites, choisis selon l'hôte de la requête (`src/proxy.ts`) :

| Hôte (développement) | Hôte (production) | Contenu |
|---|---|---|
| `localhost:3000` | `soonsign.com` | Page d'accueil |
| `{slug}.localhost:3000` | `{slug}.soonsign.com` | Espace d'une entreprise : connexion, tableau de bord, documents, coffre-fort, équipe, marque, page de signature `/s/{jeton}` |
| `console.localhost:3000` | `console.soonsign.com` | Console Soon : entreprises clientes |

Les navigateurs résolvent `*.localhost` vers la machine locale : aucune modification du fichier hosts n'est nécessaire.

## Prérequis

- Node.js 20 ou plus récent, npm
- Le backend (`../backend`) et sa base PostgreSQL de développement (conteneur Docker, migrations Alembic appliquées)

## Configuration

Copiez `.env.example` vers `.env.local` :

| Variable | Rôle |
|---|---|
| `SS_API_URL` | Adresse de l'API FastAPI, côté serveur uniquement (défaut `http://127.0.0.1:8000`) |
| `SS_PLATFORM_DOMAIN` | Domaine de la plateforme (défaut `soonsign.com`) ; sert à reconnaître les hôtes |
| `NEXT_PUBLIC_CONTACT_EMAIL` | Adresse du bouton « Demander une démo » de la page d'accueil ; le bouton est masqué si elle est vide |

## Lancer en développement

```bash
# 1. API (depuis backend/)
python -m uv run uvicorn app.main:create_app --factory --port 8000

# 2. Frontend (depuis frontend/)
npm install
npm run dev
```

Ensuite, ouvrez `http://{slug}.localhost:3000/connexion` pour une entreprise existante, ou `http://console.localhost:3000` pour la console. Un administrateur de console se crée avec `python -m app.console_admin create --email …` depuis `backend/`.

## Tests

```bash
npm test          # Vitest + Testing Library (jsdom)
npx tsc --noEmit  # types
npm run lint
```

### Parcours de bout en bout

`npm run e2e` lance Playwright. Le fichier `e2e/global-setup.ts` crée une entreprise de test neuve avec `e2e/seed.py` (base de développement du backend). Les serveurs API et Next déjà lancés sont réutilisés ; sinon Playwright les démarre.

Le test parcourt tout le cycle : connexion, import d'un PDF de 2 pages, inversion des pages, un signataire, envoi, signature sur un téléphone, puis le document « Terminé » et son téléchargement.

Navigateur : `npx playwright install chromium`, ou un navigateur déjà installé avec `PW_CHANNEL=msedge npm run e2e` (ou `chrome`).

## Production : `/api`

En développement, Next relaie `/api/*` vers l'API (`src/app/api/[...path]/route.ts`). **En production, le reverse proxy doit envoyer `/api` directement à uvicorn.** Sinon, l'adresse IP enregistrée dans le dossier de preuve de chaque signature serait celle du serveur Next, et non celle du signataire.
