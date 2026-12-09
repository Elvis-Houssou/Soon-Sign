# Soon Sign — Frontend MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Next.js web app of Soon Sign: the company workspace (dashboard, new document, document detail, vault, team, brand), the public signer page, the Soon console and the marketing home page, on top of the existing FastAPI backend.

**Architecture:** One Next.js app (App Router, TypeScript) in `frontend/`, served on the same host as the API. A host-routing file sorts each request by host: `console.*` → `/console/*`, `{slug}.soonsign.ci` / `{slug}.localhost` → `/t/*`, anything else → `/site/*` (internal rewrites; public URLs never show the prefix). The browser only calls same-origin `/api/*`; in development a Next route handler forwards those calls to FastAPI with the original `Host` and cookies (the backend picks the tenant from `Host`). Server components read branding and the current user through the same forwarder, so the brand colour is in the first HTML.

**Tech Stack:** Next.js (latest stable, App Router, `src/`), React, TypeScript strict, plain CSS ported from the maquettes (no Tailwind, no component kit), GSAP for the few orchestrated animations, `pdfjs-dist` for page rendering, Vitest + Testing Library + jsdom for unit/component tests, Playwright for one end-to-end run. Node 22, npm.

**Spec:** `BILAN-PROJET.md` (§3 rôles, §4 parcours, §5.1 MVP, §5.4 coffre-fort, §6 marque blanche, §7 stack). Visual source of truth: `maquettes/*.html` + `maquettes/styles.css` + `maquettes/app.js` (open them in a browser). API source of truth: `backend/app/routers/*.py` — response shapes are exactly what each route returns.

## Global Constraints

- All UI copy in French, sentence case, vocabulary of the maquettes. Errors show the backend's French `detail` as is; a network failure shows « Connexion impossible. Vérifiez votre réseau et réessayez. »
- Document status labels: draft « Brouillon », sent « Envoyé » (or « Signé partiellement » when ≥1 signer signed), completed « Terminé », refused « Refusé », expired « Expiré », cancelled « Annulé »; badge classes `b-brouillon b-envoye b-partiel b-termine b-refuse b-expire` from `maquettes/styles.css` (cancelled uses `b-expire`). Signer statuses: pending « En attente », notified « Envoyé », opened « Ouvert », signed « Signé », refused « Refusé ».
- Dates shown in French, time zone `Africa/Abidjan` (e.g. « 9 déc. 2026, 14:05 »), via one helper.
- Only `--brand` changes per company. Tenant logo = `logo_url` when set, else the monogram circle from `maquettes/app.js` `logoHTML` (white `mono` on `color`); the Soon symbol SVG (`SYMBOL`) is used on site and console hosts.
- Fonts: Schibsted Grotesk (UI) and Mrs Saint Delafield (typed signature) through `next/font/google`, exposed as `--font` and `--script`.
- The browser calls only relative `/api/...` URLs with `credentials: "same-origin"`; no secret, no backend URL, no token ever reaches client code. Env: `SS_API_URL` (server only, default `http://127.0.0.1:8000`), `SS_PLATFORM_DOMAIN` (default `soonsign.ci`).
- Email links the backend sends must resolve: `/invitation/{token}`, `/reinitialiser/{token}`, `/s/{token}` on the tenant host.
- Layout works from 360 px wide; the signer page is designed mobile first. Visible keyboard focus, every input labelled, `prefers-reduced-motion` disables GSAP animations.
- Every mutating button is disabled while its request is pending (no double send, double sign, double invite).
- A 401 from any `/api` call in the workspace sends the user to `/connexion?suite=<current path>`; after login they come back there (only same-origin paths starting with `/` and not `//` are accepted for `suite`).
- Tests: `npm test` (Vitest) green before every commit; never pipe test output through `tail`/`head` — redirect to a file if needed. Commit messages in French, prefix `feat:`/`fix:`/`test:`/`chore:`, ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Rulings made while planning (cost if wrong)

- R1 — No Tailwind / shadcn/ui: the maquettes' 110-line CSS is the approved design system and already themes by CSS variable. Cost: adding Tailwind later means converting class names.
- R2 — GSAP only (no Motion): toast, signature success and landing hero, as in the maquettes. Cost: none, Motion can be added for micro-interactions later.
- R3 — Scan = phone camera through `<input type="file" accept="image/*" capture="environment" multiple>`, then in-browser downscale (longest side 2000 px, JPEG 0.85) and optional « Noir et blanc » filter. Automatic edge detection / straightening (OpenCV.js) is not in this plan. Cost: crooked scans stay crooked until a later plan.
- R4 — « Modèles », « Paramètres » and the storage bar of the maquette sidebar are hidden: no backend for them in the MVP. Cost: none.
- R5 — The `/api` forwarder in Next is for development and simple hosting; in production (Plan 3) the reverse proxy sends `/api` straight to uvicorn, otherwise the evidence IP would be the Next server's. Cost: if Plan 3 forgets it, signature evidence records the wrong IP.

## Review Focus

1. Session expires while a user is mid-task (401 on a mutation) → redirect to `/connexion?suite=…`, then back. Test in Task 2.
2. Phone photos of 5–12 MB each, several pages → each is downscaled before upload, total stays small; a 413/415/422 from the backend appears in French next to the upload. Test in Task 4.
3. Signer opens a link that is cancelled, expired, already signed, refused, not yet their turn, or wrong (backend 4xx) → a clear end screen with the backend's message, never a broken viewer or spinner. Test in Task 8.
4. Signer on a slow phone with a long PDF → pages render lazily (only near the viewport) and « Passer et signer » works before all pages are loaded. Test in Task 8.
5. Double tap on « Envoyer », « Signer le document », « Inviter » → exactly one request. Tests in Tasks 5, 8, 9.

## File Structure

```
frontend/
  package.json  next.config.ts  tsconfig.json  vitest.config.ts  vitest.setup.ts  playwright.config.ts  .env.example
  src/
    proxy.ts                     host routing (named middleware.ts on Next < 16)
    styles/globals.css           port of maquettes/styles.css (without .mockbar)
    lib/host.ts                  hostKind()
    lib/backend.ts               server-only forwarder to FastAPI (node:http)
    lib/server.ts                server helpers: getTenant(), getMe(), getConsoleMe()
    lib/api.ts                   client fetch wrapper + ApiError
    lib/types.ts                 response types mirroring backend/app/routers
    lib/format.ts                formatDate(), formatDateTime()
    lib/status.ts                docStatus(), signerStatusLabel()
    lib/scan.ts                  prepareImage()
    lib/pdf.ts                   loadPdf(), renderPage()
    components/                  Icon, Logo, Badge, Toast, Dialog, Shell, PdfPage, SubmitButton
    app/layout.tsx               fonts + globals.css
    app/api/[...path]/route.ts   forwards /api/* to FastAPI
    app/t/layout.tsx             tenant branding (server)
    app/t/connexion/ …  app/t/invitation/[token]/ …  app/t/reinitialiser/[token]/ …
    app/t/(espace)/layout.tsx    Shell + server auth guard
    app/t/(espace)/page.tsx                       tableau de bord
    app/t/(espace)/documents/nouveau/page.tsx     nouveau document
    app/t/(espace)/documents/[id]/page.tsx        détail
    app/t/(espace)/coffre-fort/page.tsx
    app/t/(espace)/equipe/page.tsx
    app/t/(espace)/marque/page.tsx
    app/t/s/[token]/page.tsx     signer
    app/console/…                console
    app/site/page.tsx            accueil
  e2e/seed.py  e2e/parcours.spec.ts
```

---

### Task 1: Socle — scaffold, design system, host routing, API forwarder

**Files:**
- Create: everything under `frontend/` listed above except pages of later tasks; `src/app/t/layout.tsx`, `src/app/site/page.tsx` (placeholder « Soon Sign » with the symbol), `src/app/console/layout.tsx`.
- Test: `src/lib/host.test.ts`, `src/lib/backend.test.ts`, `src/components/Logo.test.tsx`

**Interfaces:**
- Produces:
  - `hostKind(host: string, platformDomain: string): { kind: "console" } | { kind: "tenant"; slug: string } | { kind: "site" }` — strips the port; `console.<domain>` and `console.localhost` → console; `<slug>.<domain>` / `<slug>.localhost` with one label not in `app api console www mail admin` → tenant; else site (same rules as `backend/app/tenancy.py::_slug_from_host`).
  - `forward(opts: { host: string; method: string; path: string; headers: Record<string,string>; body?: ReadableStream | Buffer | string }): Promise<{ status: number; headers: Record<string, string | string[]>; body: ReadableStream }>` in `lib/backend.ts` (`import "server-only"`), using `node:http` so the `Host` header is the caller's.
  - `backendJson<T>(path: string): Promise<{ status: number; data: T | null }>` in `lib/server.ts`, reading host and cookie from `headers()` and calling `forward`.
  - `getTenant(): Promise<Tenant | null>` (GET `/api/tenant`), `getMe(): Promise<Me | null>` (GET `/api/auth/me`, null on 401).
  - `<Icon name="home|doc|vault|team|brand|plus|check|down|cam|up|folder|search|shield|x|lock" />` (paths from `maquettes/app.js` `I`), `<Logo tenant={...} />`, `<SoonSymbol />`.
  - `types.ts`: `Tenant = { name; app_name; color; mono; logo_url: string | null; slug }`, `Me = { id; email; full_name; role: "admin" | "member" }`.

- [ ] **Step 1: Scaffold.** `npx create-next-app@latest frontend --ts --eslint --app --src-dir --no-tailwind --import-alias "@/*" --use-npm`; add `pdfjs-dist gsap server-only` and dev deps `vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/user-event @testing-library/jest-dom @playwright/test`. Scripts: `"test": "vitest run"`, `"e2e": "playwright test"`. Delete the template's demo content.
- [ ] **Step 2: Write failing tests.**

```ts
// host.test.ts
expect(hostKind("lesmetis.soonsign.ci", "soonsign.ci")).toEqual({ kind: "tenant", slug: "lesmetis" });
expect(hostKind("lesmetis.localhost:3000", "soonsign.ci")).toEqual({ kind: "tenant", slug: "lesmetis" });
expect(hostKind("console.localhost:3000", "soonsign.ci")).toEqual({ kind: "console" });
expect(hostKind("console.soonsign.ci", "soonsign.ci")).toEqual({ kind: "console" });
for (const h of ["soonsign.ci", "app.soonsign.ci", "www.soonsign.ci", "localhost:3000", "a.b.soonsign.ci", "evil.com"])
  expect(hostKind(h, "soonsign.ci")).toEqual({ kind: "site" });
// backend.test.ts — start a node:http server on port 0 that echoes method, url, headers.host, headers.cookie,
// body, and answers with two set-cookie headers; set SS_API_URL to it, then:
const r = await forward({ host: "lesmetis.localhost:3000", method: "POST", path: "/api/x?y=1",
  headers: { cookie: "ss_session=abc", "content-type": "application/json" }, body: '{"a":1}' });
// echoed host === "lesmetis.localhost:3000", url "/api/x?y=1", cookie passed, body '{"a":1}'
// r.headers["set-cookie"] is an array of both cookies; r.status as sent
// Logo.test.tsx: logo_url set → <img src=logo_url alt=app_name>; null → svg text content === mono, circle fill === color
```

- [ ] **Step 3: Run** `npm test` → fails (modules missing).
- [ ] **Step 4: Implement** `host.ts`, `backend.ts`, `server.ts`, `Logo`, `Icon`; `app/api/[...path]/route.ts` exporting GET/POST/PATCH/DELETE that call `forward` with the request's host, method, path+query, headers minus hop-by-hop (`connection`, `content-length` when streaming, `transfer-encoding`) and the body stream (`duplex: "half"` where needed), returning every response header including each `set-cookie`, `content-disposition` and `location` (no redirect following). `proxy.ts`: skip `/api`, `/_next`, static files; rewrite by `hostKind` to `/console…`, `/t…`, `/site…`. `globals.css` = `maquettes/styles.css` without the mockbar rules and without the Google Fonts `@import` (fonts come from `next/font`). `app/t/layout.tsx`: `getTenant()`; null → `notFound()`; sets `style={{"--brand": tenant.color}}` on a wrapper, `<title>` = `app_name`, favicon = logo or monogram.
- [ ] **Step 5: Run** `npm test` → PASS; `npm run build` → succeeds; with the backend running, `http://<existing slug>.localhost:3000/api/tenant` returns that tenant's JSON.
- [ ] **Step 6: Commit** `feat: socle du frontend (Next.js, routage par hôte, relais /api)`.

---

### Task 2: Client API, connexion and the workspace shell

**Files:**
- Create: `src/lib/api.ts`, `src/lib/format.ts`, `src/lib/status.ts`, `src/components/{Toast,Dialog,SubmitButton,Shell,Badge}.tsx`, `src/app/t/connexion/page.tsx` (+ client form), `src/app/t/invitation/[token]/page.tsx`, `src/app/t/reinitialiser/[token]/page.tsx`, `src/app/t/(espace)/layout.tsx`
- Test: `src/lib/api.test.ts`, `src/lib/format.test.ts`, `src/lib/status.test.ts`, `src/app/t/connexion/connexion.test.tsx`, `src/components/Shell.test.tsx`

**Interfaces:**
- Consumes: `getMe`, `getTenant`, `Icon`, `Logo` (Task 1).
- Produces:
  - `class ApiError extends Error { status: number }`; `api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T>` — sends JSON when `json` is given, returns parsed JSON or `undefined` on 204; non-2xx → `ApiError(status, detail)` where `detail` is the backend's string `detail`, or the first message of a 422 list, or « Une erreur est survenue. »; network failure → `ApiError(0, "Connexion impossible. Vérifiez votre réseau et réessayez.")`; 401 on any path except `/api/auth/*` → `window.location.assign("/connexion?suite=" + encodeURIComponent(location.pathname + location.search))` then throws.
  - `safeNext(raw: string | null): string` — returns raw if it starts with `/` and not `//`, else `/`.
  - `formatDate(iso)`, `formatDateTime(iso)` — `Intl.DateTimeFormat("fr-FR", { timeZone: "Africa/Abidjan", … })`.
  - `docStatus(status: string, signersDone: number): { label: string; cls: string }`, `signerStatusLabel(s: string): string`.
  - `useToast(): (msg: string) => void` (GSAP fade as in `maquettes/app.js` `toast`, `role="status"`), `<Dialog open onClose title>` on native `<dialog>`, `<SubmitButton pending>` (disabled + `aria-busy` while pending).
  - `<Shell me tenant>`: sidebar of `maquettes/app.js` `renderSide` with links `/` Tableau de bord, `/coffre-fort` Coffre-fort, `/equipe` Équipe and `/marque` Marque (both admin only), « Nouveau document » → `/documents/nouveau`, user block (initials, name, « Administrateur·rice » / « Membre »), « Se déconnecter » (POST `/api/auth/logout` → `/connexion`). `aria-current="page"` on the active link.

- [ ] **Step 1: Write failing tests.**

```ts
// api.test.ts (mock global fetch)
await expect(api("/api/x")).rejects.toMatchObject({ status: 409, message: "Annulez d'abord l'envoi du document." }); // body {detail:"…"}
await expect(api("/api/x")).rejects.toMatchObject({ status: 422, message: "field required" }); // body {detail:[{msg:"field required"}]}
// fetch rejects → status 0, message "Connexion impossible. Vérifiez votre réseau et réessayez."
// 401 on /api/documents → location.assign called with "/connexion?suite=%2Fcoffre-fort%3Fdossier%3D1" (location set to /coffre-fort?dossier=1)
// 401 on /api/auth/login → no redirect, rejects with status 401
// 204 → resolves undefined; json option → body JSON.stringify'd + content-type application/json
expect(safeNext("/documents/1")).toBe("/documents/1");
for (const bad of ["//evil.com", "https://evil.com", null, ""]) expect(safeNext(bad)).toBe("/");
// format.test.ts
expect(formatDateTime("2026-12-09T14:05:00Z")).toBe("9 déc. 2026, 14:05");
// status.test.ts
expect(docStatus("sent", 0)).toEqual({ label: "Envoyé", cls: "b-envoye" });
expect(docStatus("sent", 1)).toEqual({ label: "Signé partiellement", cls: "b-partiel" });
expect(docStatus("cancelled", 0)).toEqual({ label: "Annulé", cls: "b-expire" });
// connexion.test.tsx (vi.mock("@/lib/api")): submit → api("/api/auth/login",{method:"POST",json:{email,password}}) then router.replace(safeNext(suite));
// 401 → shows "Email ou mot de passe incorrect." (backend detail); button disabled while pending; forgot link opens a form that POSTs /api/auth/forgot
// and always shows "Si un compte existe pour cette adresse, un email vient d'être envoyé."
// Shell.test.tsx: member → no Équipe/Marque links; admin → both; active link has aria-current="page"
```

- [ ] **Step 2: Run** `npm test` → FAIL.
- [ ] **Step 3: Implement.** Connexion page per `maquettes/connexion.html`. Invitation and réinitialiser pages: one form (password + confirmation, min 10 characters, must match) → POST `/api/auth/set-password {token, password}` → `/connexion` with toast « Mot de passe enregistré. Connectez-vous. »; the backend's error on a used/expired token is shown with a link « Demander un nouveau lien » to the forgot form. `(espace)/layout.tsx` (server): `getMe()` null → `redirect("/connexion?suite=…")` using the request path; else render `<Shell>`.
- [ ] **Step 4: Run** `npm test` → PASS.
- [ ] **Step 5: Commit** `feat: connexion, mot de passe et coquille de l'espace`.

---

### Task 3: Tableau de bord

**Files:**
- Create: `src/app/t/(espace)/page.tsx`, `src/app/t/(espace)/DocumentTable.tsx`
- Test: `src/app/t/(espace)/dashboard.test.tsx`

**Interfaces:**
- Consumes: `api`, `docStatus`, `formatDateTime`, `Badge` (Task 2). API: GET `/api/documents/stats` → `{pending, completed_this_month, avg_sign_minutes: number|null}`; GET `/api/documents?status=&q=&folder_id=&page=` → `{items: DocItem[]}` (see `list_documents`; check the router for any `total`/paging fields and type them).
- Produces: `<DocumentTable query={{status?, q?, folder_id?}} />` (reused by Task 6), `DocItem` in `types.ts`.

- [ ] **Step 1: Write failing test.** Stats cards show « En attente » `pending`, « Terminés ce mois » `completed_this_month`, « Délai moyen de signature » formatted (`45` → « 45 min », `135` → « 2 h 15 », `null` → « — »). Filter tabs Tous / En attente / Terminés / Brouillons call the list with `status` unset / `sent` / `completed` / `draft`; search input debounced 300 ms sets `q`; row shows title, ref, badge from `docStatus(status, signers_done)`, « 1/2 signés », date; clicking a row navigates to `/documents/{id}`. Empty list → « Aucun document pour l'instant. » + « Nouveau document » button. Greeting « Bonjour {first name} ».
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** per `maquettes/tableau-de-bord.html` (pagination: « Charger plus » calls `page+1` when the page came back full; if the router exposes no page size, use its constant). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: tableau de bord`.

---

### Task 4: Nouveau document — scan, import and pages

**Files:**
- Create: `src/lib/scan.ts`, `src/lib/pdf.ts`, `src/components/PdfPage.tsx`, `src/app/t/(espace)/documents/nouveau/page.tsx`, `…/nouveau/StepSource.tsx`, `…/nouveau/StepPages.tsx`
- Test: `src/lib/scan.test.ts`, `…/nouveau/source.test.tsx`, `…/nouveau/pages.test.tsx`

**Interfaces:**
- Consumes: `api`, `SubmitButton`, `useToast`.
- Produces:
  - `prepareImage(file: File, opts: { bw: boolean }): Promise<Blob>` — draws into a canvas with the longest side ≤ 2000 px (never upscales), grayscale + contrast when `bw`, exports `image/jpeg` quality 0.85; PDFs and DOCX pass through untouched (only images go through it).
  - `loadPdf(src: string | ArrayBuffer): Promise<PDFDocumentProxy>` (worker from `pdfjs-dist/build/pdf.worker.min.mjs` via `new URL(…, import.meta.url)`), `renderPage(pdf, n: number, canvas: HTMLCanvasElement, width: number): Promise<void>`.
  - `<PdfPage pdf page width lazy?>` — renders only when within 1 viewport of the screen (IntersectionObserver) when `lazy`.
  - Wizard state shared by Tasks 4–5 in `nouveau/page.tsx`: `{ step: 1|2|3|4, doc?: { id: string; page_count: number }, pdfUrl?: string, title: string, folderId?: string }`.
  - The document PDF for preview: GET `/api/documents/{id}` → latest version id (`versions` last) → `/api/versions/{vid}/download` (follow the redirect in fetch, read as ArrayBuffer).

- [ ] **Step 1: Write failing tests.** `scan.test.ts` (stub canvas/`createImageBitmap`): 4000×3000 → canvas 2000×1500; 800×600 → 800×600; `bw:true` applies the grayscale filter; output type `image/jpeg`. `source.test.tsx`: « Prendre en photo » input has `accept="image/*"` and `capture="environment"` and `multiple`; « Importer un fichier » accepts `.pdf,.docx,image/jpeg,image/png`; title required (« Donnez un titre au document. »); on continue, images are passed through `prepareImage` and POSTed as multipart `title`, `files[]` (field name `files`), optional `folder_id` to `/api/documents`; a 415 from the backend shows its `detail` under the dropzone and stays on step 1; button disabled while uploading. `pages.test.tsx`: thumbnails for `page_count` pages; « Monter / Descendre », « Pivoter » (90° steps), « Supprimer » (disabled when one page left); « Continuer » with no change makes no request; with changes POSTs `/api/documents/{id}/pages {order:[…1-based], rotate:{page: 90|180|270}}` with only non-zero rotations and only pages still present, then reloads the PDF.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** per `maquettes/nouveau.html` steps 1–2 (« Depuis le coffre-fort » of the maquette is out of scope; hide it). « Noir et blanc » toggle applies to the camera photos only. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: nouveau document — scan, import, pages`.

---

### Task 5: Nouveau document — signataires, options, placement, envoi

**Files:**
- Create: `…/nouveau/StepSigners.tsx`, `…/nouveau/StepPlacement.tsx`, `…/nouveau/StepRecap.tsx`
- Test: `…/nouveau/signers.test.tsx`, `…/nouveau/placement.test.tsx`, `…/nouveau/recap.test.tsx`

**Interfaces:**
- Consumes: wizard state, `PdfPage`, `loadPdf` (Task 4); GET `/api/folders` → `{items}` or list (see `list_folders`); POST `/api/documents/{id}/send` body = backend `SendIn` (`signers[{full_name,email,phone?,role:"signer"|"cc",field?:{page,x,y,w,h}}]`, `signature_level:"simple"|"advanced"` default advanced, `placement:"auto"|"manual"`, `sequential`, `initials_each_page`, `message ≤2000`, `expires_at: YYYY-MM-DD | null`, `folder_id | null`) → `{id, status, signers:[{…, sign_url}]}`.
- Produces: `toField(rect: {left,top,width,height}, page: {width,height}, pageNo: number): {page,x,y,w,h}` in `StepPlacement.tsx` — fractions of the displayed page, top-left origin, clamped so `x+w ≤ 1` and `y+h ≤ 1`, rounded to 4 decimals.

- [ ] **Step 1: Write failing tests.** Signers: at least one row; « Ajouter un signataire »; each row name, email, optional phone, role « Signe » / « Reçoit une copie »; client checks mirror the backend (email format, unique emails « Chaque destinataire doit avoir une adresse email différente », at least one signer « Ajoutez au moins un signataire. »); drag handle or « Monter/Descendre » to set order, shown only when « Dans l'ordre » is chosen. Options: « Dans l'ordre » / « Tous en même temps », « Simple » / « Avancée » (default Avancée, hint « Code envoyé par email au signataire »), « Parapher chaque page », message (counter /2000), « À signer avant le » (min = tomorrow), « Classer dans le coffre-fort » (folder select). Placement: « Signature automatique en bas de la dernière page » (default) vs « Placer les signatures » → last page rendered, one draggable/resizable box per signer (keyboard: arrow keys move 1 %), page selector; `toField({left:50,top:700,width:200,height:80},{width:600,height:848},3)` → `{page:3,x:0.0833,y:0.8255,w:0.3333,h:0.0943}`; a box dragged past the edge is clamped. Recap: summary, « Envoyer » POSTs exactly once even on double click; success shows « Document envoyé » and one « Lien de signature » row per signer with « Copier » (clipboard + toast « Lien copié ») and a WhatsApp share link `https://wa.me/?text=` + encoded message with the URL; backend 422 detail shown and the user stays on the recap.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** per `maquettes/nouveau.html` steps 3–4. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: nouveau document — signataires, placement, envoi`.

---

### Task 6: Détail d'un document

**Files:**
- Create: `src/app/t/(espace)/documents/[id]/page.tsx`, `…/[id]/Journal.tsx`
- Test: `…/[id]/detail.test.tsx`

**Interfaces:**
- Consumes: GET `/api/documents/{id}` (shape in `document_detail`), POST `…/remind`, POST `…/cancel`, DELETE `/api/documents/{id}` (trash, or purge when already in trash — read `trash_or_purge`), POST `…/restore`, `/api/versions/{vid}/download`; `docStatus`, `signerStatusLabel`, `formatDateTime`, `Dialog`.
- Produces: `eventLabel(e: DocEvent, signers: DocSigner[]): string` in `Journal.tsx`; `DocDetail`, `DocSigner`, `DocVersion`, `DocEvent` in `types.ts`.

- [ ] **Step 1: Write failing test.** Header: title, ref, badge, « Envoyé le », « Conservé jusqu'au {retention_until} » when set. Signers list with status, `signed_at`, refusal reason, « {pages_viewed} pages lues »  (signing links are only returned by the send call, so this page offers « Relancer », not « Copier le lien »). Versions list (label, date, « Télécharger », sha256 first 12 chars in a `title`); when completed, two primary buttons « Télécharger le document signé » (kind `final`) and « Certificat de preuve » (kind `certificate`). Journal: one line per event, `eventLabel` for at least `created sent opened page_viewed otp_sent otp_verified signed refused completed cancelled expired reminded trashed restored` (French sentences with the signer's name and IP, e.g. `signed` → « Awa Koné a signé — IP 41.202.1.1 »; unknown type → the raw type). Actions by status: sent → « Relancer » (toast « Relance envoyée ») and « Annuler l'envoi » (Dialog confirm); draft/cancelled/refused/expired/completed → « Mettre à la corbeille »; trashed → « Restaurer » and, for admins, « Supprimer définitivement » (Dialog with « Cette action est définitive. »); every action refetches; backend 409 detail shown in a toast.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (layout: maquette `coffre-fort.html` document panel). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: détail du document, journal et actions`.

---

### Task 7: Coffre-fort

**Files:**
- Create: `src/app/t/(espace)/coffre-fort/page.tsx`, `…/coffre-fort/FolderTree.tsx`
- Test: `…/coffre-fort/vault.test.tsx`

**Interfaces:**
- Consumes: `/api/folders` GET/POST/PATCH/DELETE (`{name, parent_id}`), `/api/folders/{id}/export` (ZIP download), `DocumentTable` (Task 3) with `folder_id` / `status:"trash"` / `q`.
- Produces: `Folder = {id; name; parent_id: string | null}` in `types.ts`; `buildTree(folders: Folder[]): FolderNode[]` (children sorted by name, `localeCompare("fr")`).

- [ ] **Step 1: Write failing test.** `buildTree` nests by `parent_id` and sorts « Contrats » before « Fournisseurs »; selecting a folder lists its documents (`folder_id`), « Tous les documents » lists all, « Corbeille » lists `status=trash` with the note « Les documents restent 30 jours dans la corbeille. »; « Nouveau dossier » (name prompt in Dialog, inside the selected folder), « Renommer », « Supprimer » (backend 409 detail shown when not empty); « Exporter le dossier » is a link to `/api/folders/{id}/export` (download attribute) and is hidden on « Tous » and « Corbeille »; search field filters with `q`. The URL keeps the selection (`/coffre-fort?dossier={id}` / `?vue=corbeille`).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** per `maquettes/coffre-fort.html`. **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: coffre-fort (dossiers, corbeille, export)`.

---

### Task 8: Page du signataire

**Files:**
- Create: `src/app/t/s/[token]/page.tsx`, `…/SignFlow.tsx`, `…/SignaturePad.tsx`
- Test: `…/sign.test.tsx`, `…/pad.test.tsx`

**Interfaces:**
- Consumes: `/api/sign/{token}` GET (shape in `signing.details`), `/pdf`, POST `/viewed {page}`, POST `/otp`, POST `/sign` (`SignIn`: `approved`, `full_name`, `place`, exactly one of `signature_png_b64` (base64 PNG, no `data:` prefix) or `typed_name`, `otp` when advanced) → `{status, document_status}`, POST `/refuse {reason}`. `PdfPage` lazy, `loadPdf`. The page lives outside `(espace)`: no shell, no auth; branding from the GET response.
- Produces: `<SignaturePad onChange(pngB64: string | null)>` (pointer events, works with finger; « Effacer »; null when empty), `trimToB64(canvas): string`.

- [ ] **Step 1: Write failing tests.** Loading GET fails with 4xx → end screen with the backend `detail` and the tenant-neutral title « Ce lien n'est plus valide » (404/410) or the detail alone (409/403); no viewer rendered. Happy path: header with tenant logo/name, « {sender} vous invite à signer « {title} » »; viewer with page counter « Page 2 sur 5 », « Page suivante », pinch/zoom buttons « Agrandir / Réduire »; each page first shown 1 s in view POSTs `/viewed` once; « Passer et signer » jumps to the sign panel at any time (before pages finished loading). Sign panel: checkbox « Lu et approuvé » required, « Dessiner » / « Écrire » / « Importer » tabs (typed preview in `--script` font; « Importer » takes a JPG/PNG image of a signature, draws it on a canvas and sends it as `signature_png_b64`), « Nom complet » prefilled with `signer.full_name`, « Fait à » required; advanced → « Continuer » POSTs `/otp` then shows « Confirmez avec le code reçu » (6 digits, `inputmode="numeric"`, `autocomplete="one-time-code"`, « Renvoyer le code » disabled 60 s with countdown); backend 400/429 detail shown under the code field. « Signer le document » sends one request even on double tap; success → « Document signé » screen (GSAP check animation unless reduced motion) with « Vous recevrez votre copie signée par email. ». « Refuser » → Dialog with required « Motif du refus » → POST `/refuse` → « Vous avez refusé de signer ce document. ». `pad.test.tsx`: empty pad → onChange(null); after a stroke → base64 string without `data:` prefix.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** per `maquettes/signataire.html` (mobile first). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: page de signature`.

---

### Task 9: Équipe et marque (admin)

**Files:**
- Create: `src/app/t/(espace)/equipe/page.tsx`, `src/app/t/(espace)/marque/page.tsx`
- Test: `…/equipe/team.test.tsx`, `…/marque/brand.test.tsx`

**Interfaces:**
- Consumes: GET `/api/team`, POST `/api/team/invite {email, full_name, role}`, DELETE `/api/team/{id}`; PATCH `/api/branding {app_name?, color?, mono?}`, POST `/api/branding/logo` (multipart `file`, PNG/SVG); `Logo`; `me` from the layout (members get `notFound()` on both pages).
- Produces: nothing new.

- [ ] **Step 1: Write failing tests.** Team: table name, email, role, status (« Actif », « Invitation envoyée », « Désactivé » — map from the `team` route fields); « Inviter » Dialog (email, nom, rôle) → one POST even on double click, toast « Invitation envoyée à {email} »; « Retirer » on another user → Dialog « {name} ne pourra plus se connecter. Ses documents restent dans le coffre-fort. » → DELETE; no « Retirer » on oneself. Brand: fields app name (2–60), initials (1–3), colour (swatches + hex input `#RRGGBB`), logo upload; live preview pane (sidebar + signer button as in `maquettes/marque.html`) updates `--brand` locally before saving; « Enregistrer la marque » PATCHes only changed fields, then `router.refresh()` so the server layout picks the new colour; backend 422 (e.g. contrast) detail shown under the field.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: équipe et marque`.

---

### Task 10: Console Soon

**Files:**
- Create: `src/app/console/connexion/page.tsx`, `src/app/console/page.tsx`, `src/app/console/TenantForm.tsx`
- Test: `src/app/console/console.test.tsx`

**Interfaces:**
- Consumes: `/api/console/login` (204, cookie), `/logout`, GET `/tenants`, POST `/tenants` (`TenantIn`: name, slug, app_name?, color, plan, admin_email, admin_name, trial), PATCH `/tenants/{id}` (`status`, `plan`, `retention_years` 10–50), POST `/tenants/{id}/resend-invite {email?}`. Read `Plan` values in `backend/app/routers/console.py`. Console layout guard: server `backendJson("/api/console/tenants")` 401 → `/connexion`.
- Produces: `slugify(name: string): string` — lowercase, accents removed, non-alphanumerics → `-`, trimmed, max 40.

- [ ] **Step 1: Write failing test.** `slugify("Les Métis & Fils")` → `"les-metis-fils"`. Table per `maquettes/admin.html`: name, address `{slug}.soonsign.ci`, plan, status badge, created date. « Nouvelle entreprise » form: slug prefilled from name (editable), colour, plan, admin email/name, « Essai » toggle → POST; 409/422 detail shown; success toast « Espace créé. Invitation envoyée à {email}. ». Row menu: « Suspendre » / « Réactiver » (Dialog for suspend: « Ses utilisateurs et signataires n'auront plus accès. »), change plan, « Durée de conservation » (10–50 ans), « Renvoyer l'invitation » (optional new email).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (console uses the Soon brand `#1B2FB3`). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: console Soon`.

---

### Task 11: Page d'accueil

**Files:**
- Modify: `src/app/site/page.tsx`
- Test: `src/app/site/site.test.tsx`

**Interfaces:**
- Consumes: `SoonSymbol`, GSAP.

- [ ] **Step 1: Write failing test.** Renders the h1 « Faites signer vos documents, même depuis un téléphone. », the three steps, the plans Starter / Business / Entreprise, the FAQ as `<details>`, and a contact call to action `mailto:` (address from env `NEXT_PUBLIC_CONTACT_EMAIL`, hidden when unset). No GSAP call when `prefers-reduced-motion`.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** by porting `maquettes/accueil.html` (copy and layout as is; one hero animation). **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: page d'accueil`.

---

### Task 12: Parcours de bout en bout (Playwright)

**Files:**
- Create: `frontend/e2e/seed.py`, `frontend/e2e/parcours.spec.ts`, `frontend/playwright.config.ts`, `frontend/README.md`
- Test: `frontend/e2e/parcours.spec.ts`

**Interfaces:**
- Consumes: the backend (dev DB on port 5434, `uvicorn app.main:create_app --factory --port 8000` from `backend/`), `backend/app/models.py`, `hash_password`.
- Produces: `seed.py` run as `python -m uv run --project ../backend python e2e/seed.py` — creates tenant `e2e{unix time}` (active) with admin `admin@e2e.test` / a generated password through the owner DB URL; prints `{"slug": …, "email": …, "password": …}` as JSON.

- [ ] **Step 1: Write the test.** `globalSetup` runs `seed.py`, stores the JSON; `webServer` starts the backend and `npm run dev`. One test, Chromium, mobile viewport for the signer part: login on `http://{slug}.localhost:3000/connexion` → « Nouveau document » → import `backend/tests/fixtures/` 2-page PDF (pick the existing one) → title → reorder (swap pages) → one signer `awa@e2e.test`, level « Simple » → « Envoyer » → read the « Lien de signature » → open it → « Passer et signer » → tick « Lu et approuvé » → « Écrire » the name → « Fait à » « Abidjan » → « Signer le document » → « Document signé » → back as admin on `/` the document shows « Terminé » → detail page offers « Télécharger le document signé » and the download returns `application/pdf`.
- [ ] **Step 2: Run** `npm run e2e` with the dev DB up → PASS (fix any real defect found in the owning task's code, with its unit test).
- [ ] **Step 3: Write `frontend/README.md`**: prerequisites, `.env.example` values, how to start backend + frontend, the `{slug}.localhost:3000` / `console.localhost:3000` hosts, `npm test`, `npm run e2e`, and R5 (production must route `/api` to uvicorn directly).
- [ ] **Step 4: Commit** `test: parcours complet de bout en bout`.
