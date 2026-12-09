# Soon Sign : back-end du MVP, plan de développement

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** une API FastAPI complète et testée qui gère les entreprises clientes cloisonnées, l'envoi de documents, la signature « Lu et approuvé » avec preuve, le scellement PDF et le coffre-fort documentaire.

**Architecture :** une seule application FastAPI multi-entreprises. L'entreprise est déduite du nom de domaine (`lesmetis.soonsign.ci`). Chaque requête ouvre une transaction PostgreSQL avec `SET LOCAL app.tenant_id`, et la sécurité par ligne (RLS) de Postgres filtre toutes les tables. Les fichiers vont dans un stockage compatible S3 (Cloudflare R2). Le traitement PDF (apposition, scellement, certificat) se fait en Python pur, dans des services sans état testables isolément.

**Tech Stack :** Python 3.12, FastAPI, SQLAlchemy 2 (async) + asyncpg, Alembic, PostgreSQL 16 (Neon en production, Docker en local), pydantic-settings, argon2-cffi, PyJWT, boto3, pypdf, reportlab, pyHanko, Pillow, pytest + pytest-asyncio + httpx.

**Spec :** [`BILAN-PROJET.md`](../../../BILAN-PROJET.md) (validé par Elvis le 8/12/2026). Maquettes de référence : [`maquettes/`](../../../maquettes/index.html).

**Plans suivants** (rédigés après celui-ci, chacun livrable seul) :
- Plan 2 : front-end Next.js (reprend les maquettes, consomme cette API).
- Plan 3 : mise en ligne (Neon, R2, Resend, domaines `*.soonsign.ci`, certificats TLS, sauvegardes).

## Global Constraints

- Nom affiché : « Soon Sign », toujours en deux mots. Domaine de la plateforme : `soonsign.ci`. Sous-domaine client : `<slug>.soonsign.ci`.
- Tout texte visible par un utilisateur (emails, PDF, messages d'erreur de l'API) est en **français**.
- Fuseau horaire des dates affichées : `Africa/Abidjan` (GMT). Format de date sur le cachet : `Abidjan, le 8 décembre 2026`.
- Formats acceptés à l'import : PDF, DOCX, JPG, PNG. Taille maximale : **25 Mo**.
- Niveaux de signature : `simple` et `advanced`. **`advanced` par défaut.** Le niveau avancé exige un code OTP à **6 chiffres** envoyé par email.
- Mention apposée : **« Lu et approuvé »**, couleur du cachet **#6E3FA3**. Encre de la signature : **#1B2FB3**.
- Emplacement par défaut : en bas de la **dernière page** ; plusieurs signataires côte à côte.
- Référence de document : `SS-AAAA-NNNNN` (ex. `SS-2026-04813`), compteur par année et par plateforme.
- Conservation par défaut : **10 ans** après la fin du document, réglable par entreprise. Corbeille : **30 jours**.
- Les versions de document et le journal d'événements sont **immuables** : la base refuse `UPDATE` et `DELETE` au rôle applicatif.
- Cloisonnement : le rôle de connexion de l'application (`soonsign_app`) n'a **pas** `BYPASSRLS` et toutes les tables d'entreprise ont `FORCE ROW LEVEL SECURITY`. Seule la console Soon utilise le rôle `soonsign_console` (avec `BYPASSRLS`).
- Pas de nouvelle dépendance hors de la liste « Tech Stack » sans raison écrite dans le commit.

## Review Focus

1. **PDF tourné ou de format inhabituel** (page paysage, `/Rotate 90`, format Letter) : la signature doit tomber en bas de la page *telle qu'on la voit*, jamais coupée ni à l'envers. Test dans la tâche 8.
2. **Double clic sur « Signer »** (deux requêtes `POST /sign` simultanées) : une seule signature, une seule nouvelle version. La deuxième requête reçoit `409`. Test dans la tâche 9.
3. **Lien de signature réutilisé** après signature, refus, expiration ou annulation : `410 Gone` avec un message clair, sans jamais afficher le document. Test dans la tâche 9.
4. **Code OTP deviné par essais successifs** : au 5ᵉ code faux, le code est invalidé et il faut en redemander un. Un code de plus de 10 minutes est refusé. Test dans la tâche 9.
5. **Session d'une entreprise utilisée sur le domaine d'une autre** (cookie de `lesmetis` envoyé à `kone.soonsign.ci`) : `401`, aucune donnée renvoyée. Test dans la tâche 4.

---

## Structure des fichiers

```
backend/
  pyproject.toml              dépendances, config pytest
  docker-compose.yml          Postgres 16 local pour dev et tests
  alembic.ini
  migrations/
    env.py
    versions/0001_initial.py  tables, rôles, RLS, droits d'immuabilité
  app/
    main.py                   create_app(), montage des routeurs
    config.py                 Settings (pydantic-settings)
    db.py                     moteurs, session par requête avec tenant
    models.py                 modèles SQLAlchemy
    tenancy.py                résolution de l'entreprise depuis Host
    security.py               mots de passe, JWT, jetons de lien, OTP
    storage.py                Storage (Local, S3/R2) + sha256
    mailer.py                 Mailer (console, Resend) + gabarits FR
    refs.py                   génération SS-AAAA-NNNNN
    frdates.py                format de date français
    services/
      convert.py              images -> PDF, DOCX -> PDF, nombre de pages
      stamp.py                apposition cachet + signature + ligne de preuve
      seal.py                 scellement PAdES (pyHanko)
      certificate.py          certificat de preuve PDF
      signing.py              orchestration d'une signature et de la clôture
    routers/
      auth.py                 connexion, invitation, mot de passe
      documents.py            création, envoi, liste, détail, relance
      signing.py              parcours public du signataire
      vault.py                dossiers, versions, corbeille, export
      branding.py             marque de l'entreprise
      console.py              console Soon (entreprises)
    jobs.py                   tâche quotidienne (relances, expiration, intégrité, purge)
  tests/
    conftest.py               base de test, client HTTP par entreprise, fabriques
    fixtures/                 PDF d'exemple (portrait, paysage, /Rotate 90), image, docx
    test_*.py                 un fichier par tâche
```

---

### Task 1 : socle du back-end

**Files :**
- Create : `backend/pyproject.toml`, `backend/docker-compose.yml`, `backend/app/main.py`, `backend/app/config.py`, `backend/tests/conftest.py`, `backend/tests/test_health.py`, `.gitignore`

**Interfaces :**
- Produces : `create_app(settings: Settings | None = None) -> FastAPI` ; `Settings` avec les champs `database_url: str` (rôle `soonsign_app`), `console_database_url: str` (rôle `soonsign_console`), `migrations_database_url: str` (propriétaire), `platform_domain: str = "soonsign.ci"`, `jwt_secret: str`, `storage_backend: Literal["local","s3"] = "local"`, `storage_dir: Path`, `s3_endpoint`, `s3_bucket`, `s3_key`, `s3_secret`, `mail_backend: Literal["console","resend"] = "console"`, `resend_api_key`, `seal_p12_path: Path`, `seal_p12_password: str`, `max_upload_mb: int = 25`, `default_retention_years: int = 10`, `trash_days: int = 30`, `otp_ttl_minutes: int = 10`, `otp_max_attempts: int = 5`, `session_hours: int = 12`.
- Produces (tests) : fixture `app` et fixture `client` (`httpx.AsyncClient` sur l'app ASGI).

- [ ] **Step 1 :** `git init` à la racine du projet. `.gitignore` : `.venv/`, `__pycache__/`, `.env`, `backend/var/`, `*.p12`.
- [ ] **Step 2 :** `pyproject.toml` (gestionnaire `uv`) avec les dépendances de la Tech Stack, plus `python-multipart` et `uvicorn`. `[tool.pytest.ini_options] asyncio_mode = "auto"`.
- [ ] **Step 3 :** `docker-compose.yml` : service `db` avec `postgres:16`, port `5434:5432` (5433 est pris par un autre projet), utilisateur `owner`.
- [ ] **Step 4 : écrire le test qui échoue**

```python
async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
```

- [ ] **Step 5 :** `uv run pytest tests/test_health.py -v`. Attendu : FAIL (404).
- [ ] **Step 6 :** implémenter `create_app` avec la route `GET /api/health`.
- [ ] **Step 7 :** `uv run pytest -v`. Attendu : PASS.
- [ ] **Step 8 :** commit `chore: socle FastAPI et configuration`.

---

### Task 2 : schéma, rôles et cloisonnement par RLS

**Files :**
- Create : `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/versions/0001_initial.py`, `backend/app/models.py`, `backend/app/db.py`, `backend/tests/test_isolation.py`
- Modify : `backend/tests/conftest.py` (base de test migrée une fois par session, tables vidées entre les tests)

**Interfaces :**
- Produces, modèles (UUID v4 en clé primaire, `created_at timestamptz default now()`) :
  - `Tenant(id, slug unique, name, app_name, color, mono, logo_key null, plan: 'starter'|'business'|'enterprise', status: 'trial'|'active'|'suspended', retention_years int default 10, trial_ends_at null)` : **pas de RLS** (lu par la résolution d'hôte).
  - `PlatformAdmin(id, email unique, password_hash)` : pas de RLS, accessible seulement par `soonsign_console`.
  - `User(id, tenant_id, email, full_name, password_hash null, role: 'admin'|'member', invite_token_hash null, invite_expires_at null)`, unique `(tenant_id, email)`.
  - `Folder(id, tenant_id, parent_id null, name)`.
  - `Document(id, tenant_id, folder_id null, ref unique, title, status: 'draft'|'sent'|'completed'|'refused'|'expired'|'cancelled', signature_level: 'simple'|'advanced', placement: 'auto'|'manual', sequential bool, initials_each_page bool, message text, expires_at null, created_by, sent_at null, completed_at null, deleted_at null, last_reminder_at null)`.
  - `DocumentVersion(id, tenant_id, document_id, seq int, kind: 'original'|'sent'|'signed'|'final'|'certificate', storage_key, sha256 char(64), page_count int, label text)`, unique `(document_id, seq)`.
  - `Signer(id, tenant_id, document_id, position int, full_name, email, phone null, role: 'signer'|'cc', status: 'pending'|'notified'|'opened'|'signed'|'refused', token_hash unique, otp_hash null, otp_expires_at null, otp_attempts int default 0, field_page null, field_x null, field_y null, field_w null, field_h null, pages_viewed int[] default '{}', signed_at null, refuse_reason null)`. Coordonnées du champ en fraction de page (0 à 1, origine en haut à gauche de la page affichée).
  - `Event(id, tenant_id, document_id, signer_id null, type text, ip inet null, user_agent text null, data jsonb default '{}')`.
  - `RefCounter(year int primary key, last int)` : pas de RLS.
- Produces, base : `get_session(tenant_id: UUID | None) -> AsyncIterator[AsyncSession]`. Ouvre une transaction et exécute `SELECT set_config('app.tenant_id', :tid, true)` quand `tenant_id` est fourni. `console_session() -> AsyncIterator[AsyncSession]` utilise le rôle console.

- [ ] **Step 1 : écrire les tests qui échouent** (`tests/test_isolation.py`, connexions directes avec le rôle `soonsign_app`)

```python
async def test_rls_hides_other_tenant_documents(make_tenant, make_document, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("kone")
    await make_document(a, title="Contrat A")
    async with app_session(b.id) as s:
        assert (await s.execute(select(Document))).scalars().all() == []

async def test_no_tenant_set_sees_nothing(make_tenant, make_document, app_session):
    await make_document(await make_tenant("lesmetis"))
    async with app_session(None) as s:
        assert (await s.execute(select(Document))).scalars().all() == []

async def test_cannot_insert_for_other_tenant(make_tenant, app_session):
    a, b = await make_tenant("lesmetis"), await make_tenant("kone")
    async with app_session(a.id) as s:
        s.add(Folder(tenant_id=b.id, name="Intrus"))
        with pytest.raises(DBAPIError):
            await s.flush()

async def test_versions_and_events_are_immutable(make_tenant, make_document, app_session):
    t = await make_tenant("lesmetis"); d = await make_document(t, with_version=True)
    async with app_session(t.id) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("UPDATE document_versions SET sha256 = repeat('0',64)"))
    async with app_session(t.id) as s:
        with pytest.raises(DBAPIError):
            await s.execute(text("DELETE FROM events"))
```

- [ ] **Step 2 :** `uv run pytest tests/test_isolation.py -v`. Attendu : FAIL (tables absentes).
- [ ] **Step 3 :** écrire `0001_initial.py`. Il crée les types et les tables, puis les rôles `soonsign_app` (LOGIN, NOBYPASSRLS) et `soonsign_console` (LOGIN, BYPASSRLS), s'ils n'existent pas. Pour chaque table d'entreprise (`users, folders, documents, document_versions, signers, events`) :
  - `ENABLE` puis `FORCE ROW LEVEL SECURITY` ;
  - une policy `tenant_isolation` avec `USING (tenant_id = nullif(current_setting('app.tenant_id', true), '')::uuid)` et le même `WITH CHECK`.

  Ensuite, les droits :
  - `GRANT SELECT, INSERT, UPDATE, DELETE` à `soonsign_app` sur toutes les tables, sauf `document_versions` et `events` qui reçoivent seulement `SELECT, INSERT` ;
  - `GRANT SELECT, UPDATE` sur `ref_counter`, `GRANT SELECT` sur `tenants` ;
  - tous les droits à `soonsign_console`.

  Les mots de passe des rôles viennent des variables d'environnement lues par `env.py`.
- [ ] **Step 4 :** écrire `models.py` et `db.py` selon les Interfaces.
- [ ] **Step 5 :** `uv run pytest -v`. Attendu : PASS.
- [ ] **Step 6 :** commit `feat: schéma, rôles et cloisonnement RLS`.

---

### Task 3 : résolution de l'entreprise par le domaine

**Files :**
- Create : `backend/app/tenancy.py`, `backend/tests/test_tenancy.py`
- Modify : `backend/app/main.py`

**Interfaces :**
- Produces : dépendance FastAPI `current_tenant(request) -> Tenant`. Elle lit l'en-tête `Host` sans le port, retire le suffixe `.{platform_domain}` (ou `.localhost` en développement) pour obtenir le slug, puis charge le `Tenant`. Elle lève `404 "Espace introuvable"` si le slug est inconnu, et `403 "Cet espace est suspendu"` si `status == 'suspended'`.
- Produces : dépendance `tenant_db(tenant = Depends(current_tenant)) -> AsyncSession` (session avec `app.tenant_id` positionné).
- Produces : `GET /api/tenant` → `{name, app_name, color, mono, logo_url, slug}` (marque publique, utilisée par la page de connexion et la page signataire).

- [ ] **Step 1 : tests qui échouent**

```python
async def test_branding_from_subdomain(client, make_tenant):
    await make_tenant("lesmetis", app_name="Les Métis Sign", color="#0F6B4F")
    r = await client.get("/api/tenant", headers={"Host": "lesmetis.soonsign.ci"})
    assert r.json()["app_name"] == "Les Métis Sign" and r.json()["color"] == "#0F6B4F"

async def test_localhost_subdomain_in_dev(client, make_tenant):
    await make_tenant("lesmetis")
    r = await client.get("/api/tenant", headers={"Host": "lesmetis.localhost:3000"})
    assert r.status_code == 200

async def test_unknown_subdomain(client):
    r = await client.get("/api/tenant", headers={"Host": "inconnu.soonsign.ci"})
    assert r.status_code == 404 and r.json()["detail"] == "Espace introuvable"

async def test_suspended_tenant(client, make_tenant):
    await make_tenant("tbl", status="suspended")
    r = await client.get("/api/tenant", headers={"Host": "tbl.soonsign.ci"})
    assert r.status_code == 403
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `tenancy.py` et monter `/api/tenant`.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: résolution de l'entreprise par sous-domaine`.

---

### Task 4 : authentification des collaborateurs

**Files :**
- Create : `backend/app/security.py`, `backend/app/routers/auth.py`, `backend/app/mailer.py`, `backend/tests/test_auth.py`

**Interfaces :**
- Consumes : `current_tenant`, `tenant_db` (tâche 3).
- Produces, `security.py` :
  - `hash_password(pw: str) -> str` et `verify_password(pw: str, h: str) -> bool` (argon2) ;
  - `issue_session(user: User) -> str` : JWT HS256 avec `sub`, `tid`, `exp` = maintenant + `session_hours` ;
  - `new_link_token() -> tuple[str, str]` : `(token, sha256_hex)`, où `token = secrets.token_urlsafe(32)` ;
  - `hash_token(token: str) -> str`.
- Produces : dépendance `current_user(...) -> User`. Elle lit le cookie `ss_session`, vérifie le JWT, puis contrôle que `tid == current_tenant.id`, sinon `401`. Dépendance `require_admin(user) -> User` : `403` si l'utilisateur n'est pas `admin`.
- Produces, routes :
  - `POST /api/auth/login {email, password}` → `204` + cookie `ss_session` (HttpOnly, Secure, SameSite=Lax, Path=/) ; `401 "Email ou mot de passe incorrect"` en cas d'échec ;
  - `POST /api/auth/logout` → `204` ;
  - `GET /api/auth/me` → `{id, email, full_name, role}` ;
  - `GET /api/team` (admin) → `[{id, email, full_name, role, invited: bool}]` ; `DELETE /api/team/{id}` (admin, impossible sur soi-même : `409`) ;
  - `POST /api/team/invite {email, full_name, role}` (admin) → `201`, email d'invitation avec le lien `https://{slug}.soonsign.ci/invitation/{token}`, valable 7 jours ;
  - `POST /api/auth/set-password {token, password}` → `204` (mot de passe de 10 caractères minimum ; `400 "Lien expiré"` si le jeton est expiré) ;
  - `POST /api/auth/forgot {email}` → toujours `204`, et envoie un lien de 1 h par le même mécanisme si le compte existe.
- Produces, `mailer.py` : `Mailer.send(to: str, subject: str, html: str, tenant: Tenant, attachments: list[tuple[str, bytes]] = [])`. Le nom d'expéditeur est `tenant.app_name`. `ConsoleMailer` garde les messages dans `outbox: list` pour les tests. `ResendMailer` appelle l'API Resend avec httpx. `render(template: str, **ctx) -> str` produit des gabarits HTML simples en français, avec l'en-tête aux couleurs de l'entreprise (`tenant.color`, `tenant.app_name`).

- [ ] **Step 1 : tests qui échouent**

```python
async def test_login_sets_cookie_and_me(tenant_client, make_user):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "aicha@lesmetis.ci", "motdepasse-123")
    r = await c.post("/api/auth/login", json={"email": "aicha@lesmetis.ci", "password": "motdepasse-123"})
    assert r.status_code == 204 and "ss_session" in r.cookies
    assert (await c.get("/api/auth/me")).json()["email"] == "aicha@lesmetis.ci"

async def test_wrong_password(tenant_client, make_user):
    c = await tenant_client("lesmetis"); await make_user(c.tenant, "a@x.ci", "motdepasse-123")
    r = await c.post("/api/auth/login", json={"email": "a@x.ci", "password": "faux"})
    assert r.status_code == 401 and r.json()["detail"] == "Email ou mot de passe incorrect"

async def test_session_from_other_tenant_rejected(tenant_client, make_user):  # Review Focus 5
    a = await tenant_client("lesmetis"); b = await tenant_client("kone")
    await make_user(a.tenant, "a@x.ci", "motdepasse-123")
    await a.post("/api/auth/login", json={"email": "a@x.ci", "password": "motdepasse-123"})
    r = await b.get("/api/auth/me", cookies={"ss_session": a.cookies["ss_session"]})
    assert r.status_code == 401

async def test_invite_then_set_password(tenant_client, admin_login, outbox):
    c = await admin_login("lesmetis")
    await c.post("/api/team/invite", json={"email": "koffi@x.ci", "full_name": "Koffi Yao", "role": "member"})
    token = outbox[-1].link_token
    assert (await c.post("/api/auth/set-password", json={"token": token, "password": "un-bon-mdp-1"})).status_code == 204
    assert (await c.post("/api/auth/set-password", json={"token": token, "password": "un-bon-mdp-1"})).status_code == 400
```

(`tenant_client(slug)` crée l'entreprise et renvoie un client dont l'en-tête `Host` est `slug.soonsign.ci`, avec l'attribut `.tenant`. `admin_login(slug)` crée un admin et le connecte. `outbox` expose `ConsoleMailer.outbox`, et chaque message porte `link_token` extrait du lien.)

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `security.py`, `mailer.py` et `routers/auth.py`. Un jeton d'invitation ne sert qu'une fois : on remet `invite_token_hash` à `NULL` après usage.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: connexion, invitation et mot de passe`.

---

### Task 5 : stockage des fichiers

**Files :**
- Create : `backend/app/storage.py`, `backend/tests/test_storage.py`

**Interfaces :**
- Produces : protocole `Storage` avec :
  - `put(key: str, data: bytes, content_type: str) -> str` (renvoie le sha256 hex) ;
  - `get(key: str) -> bytes` ;
  - `url(key: str, filename: str, ttl_s: int = 300) -> str` ;
  - `exists(key: str) -> bool`.
- `LocalStorage(root: Path)` (dev et tests ; `url` renvoie `/api/files/{signed}` et la route vérifie une signature HMAC avec expiration). `S3Storage` utilise boto3 avec `endpoint_url` R2, `put_object` avec `ServerSideEncryption` et `generate_presigned_url`.
- Convention de clé : `{tenant_id}/{document_id}/{seq:03d}-{kind}.pdf`. On n'écrase jamais une clé existante : `put` lève `FileExistsError`.
- Produces : `get_storage() -> Storage` (dépendance selon `settings.storage_backend`).

- [ ] **Step 1 : tests qui échouent**

```python
def test_put_returns_sha256_and_roundtrips(tmp_path):
    s = LocalStorage(tmp_path)
    assert s.put("t/d/001-original.pdf", b"%PDF-1.7", "application/pdf") == hashlib.sha256(b"%PDF-1.7").hexdigest()
    assert s.get("t/d/001-original.pdf") == b"%PDF-1.7"

def test_put_never_overwrites(tmp_path):
    s = LocalStorage(tmp_path); s.put("k", b"a", "x")
    with pytest.raises(FileExistsError):
        s.put("k", b"b", "x")
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `LocalStorage` et `S3Storage`. `S3Storage` n'a pas de test automatique ; il est vérifié manuellement dans le plan 3.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: stockage des fichiers sans écrasement`.

---

### Task 6 : création d'un document (import et scan)

**Files :**
- Create : `backend/app/services/convert.py`, `backend/app/refs.py`, `backend/app/routers/documents.py` (partie création), `backend/tests/test_create_document.py`, `backend/tests/fixtures/*`

**Interfaces :**
- Consumes : `Storage` (tâche 5), `current_user` (tâche 4).
- Produces, `convert.py` :
  - `to_pdf(files: list[tuple[str, bytes]]) -> bytes`. Il accepte un PDF seul, un DOCX seul, ou une à plusieurs images (JPG, PNG), dont chacune devient une page dans l'ordre reçu ;
  - `page_count(pdf: bytes) -> int` ;
  - `ConversionError(message_fr)`.
- Produces : `next_ref(session, year: int) -> str`. `UPDATE ... RETURNING` atomique sur `ref_counter` donne `SS-2026-00001`, etc.
- Produces, route : `POST /api/documents` (multipart : `title`, `folder_id?`, `files[]`) → `201 {id, ref, title, status: "draft", page_count}`. Elle crée la version `seq=1, kind='original', label='Fichier importé'` (ou `'Scan original'` si ce sont des images) et l'événement `created`.

- Produces, route : `POST /api/documents/{id}/pages {order: [int], rotate: {"<page>": 90|180|270}}` (document `draft` uniquement). `order` liste les pages à garder, dans le nouvel ordre ; une page absente est supprimée. Le résultat est une nouvelle version `kind='original', label='Pages réorganisées'`, et l'ancienne reste. Réponse : `{page_count}`. `order` vide ou page hors limites : `422`.

Règles de conversion :
- images → PDF avec Pillow : conversion en RGB, puis chaque image tient dans une page A4 avec 0,5 cm de marge ;
- DOCX → `soffice --headless --convert-to pdf` dans un dossier temporaire, avec un délai maximal de 60 s ;
- PDF chiffré ou illisible → `ConversionError("Ce PDF est protégé ou illisible. Exportez-le sans mot de passe puis réessayez.")` ;
- fichier de plus de `max_upload_mb` → `413 "Fichier trop volumineux (25 Mo maximum)"` ;
- type non pris en charge → `415 "Format non pris en charge. Utilisez PDF, Word, JPG ou PNG."`.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_create_from_pdf(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "Contrat de prestation 2027"},
                     files=[("files", ("c.pdf", fixture_bytes("portrait_4p.pdf"), "application/pdf"))])
    assert r.status_code == 201
    assert r.json()["page_count"] == 4 and re.fullmatch(r"SS-\d{4}-\d{5}", r.json()["ref"])

async def test_create_from_two_photos(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    img = fixture_bytes("scan.jpg")
    r = await c.post("/api/documents", data={"title": "Scan"},
                     files=[("files", ("1.jpg", img, "image/jpeg")), ("files", ("2.jpg", img, "image/jpeg"))])
    assert r.json()["page_count"] == 2

async def test_encrypted_pdf_rejected(member_login, fixture_bytes):
    c = await member_login("lesmetis")
    r = await c.post("/api/documents", data={"title": "x"}, files=[("files", ("e.pdf", fixture_bytes("encrypted.pdf"), "application/pdf"))])
    assert r.status_code == 400 and "protégé" in r.json()["detail"]

async def test_too_large_and_wrong_type(member_login):
    c = await member_login("lesmetis")
    big = b"%PDF-1.7" + b"0" * (26 * 1024 * 1024)
    assert (await c.post("/api/documents", data={"title": "x"}, files=[("files", ("b.pdf", big, "application/pdf"))])).status_code == 413
    assert (await c.post("/api/documents", data={"title": "x"}, files=[("files", ("a.exe", b"MZ", "application/octet-stream"))])).status_code == 415

async def test_reorder_and_drop_pages(member_login, fixture_bytes, versions_of):
    c = await member_login("lesmetis")
    d = (await c.post("/api/documents", data={"title": "x"}, files=[("files", ("c.pdf", fixture_bytes("portrait_4p.pdf"), "application/pdf"))])).json()["id"]
    r = await c.post(f"/api/documents/{d}/pages", json={"order": [2, 1, 4], "rotate": {"4": 90}})
    assert r.json()["page_count"] == 3
    assert [v.label for v in await versions_of(d)] == ["Fichier importé", "Pages réorganisées"]  # versions_of : fixture de conftest, lecture directe en base

@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice absent")
async def test_create_from_docx(member_login, fixture_bytes): ...
```

- [ ] **Step 2 :** générer les fichiers de test avec reportlab dans un script `tests/fixtures/make_fixtures.py`, exécuté une fois puis committé avec ses résultats :
  - `portrait_4p.pdf` (A4, 4 pages) ;
  - `landscape_1p.pdf` ;
  - `rotate90_1p.pdf` (A4 avec `/Rotate 90`) ;
  - `letter_2p.pdf` ;
  - `encrypted.pdf` ;
  - `scan.jpg` ;
  - `lettre.docx`.
- [ ] **Step 3 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 4 :** implémenter `convert.py`, `refs.py` et la route.
- [ ] **Step 5 :** lancer les tests. Attendu : PASS.
- [ ] **Step 6 :** commit `feat: création de document par import ou scan`.

---

### Task 7 : envoi pour signature

**Files :**
- Modify : `backend/app/routers/documents.py`
- Create : `backend/tests/test_send.py`

**Interfaces :**
- Consumes : `new_link_token` (tâche 4), `Mailer` (tâche 4).
- Produces, route : `POST /api/documents/{id}/send` avec ce corps :

```json
{"signers":[{"full_name":"Koffi Yao","email":"koffi@x.ci","phone":"+225...","role":"signer",
             "field":{"page":4,"x":0.55,"y":0.80,"w":0.36,"h":0.13}}],
 "signature_level":"advanced","placement":"auto","sequential":true,
 "initials_each_page":false,"message":"...","expires_at":"2026-12-22","folder_id":null}
```

  Elle renvoie `200 {id, status:"sent", signers:[{id, full_name, status, sign_url}]}`. `sign_url` vaut `https://{slug}.soonsign.ci/s/{token}` ; le jeton en clair n'est renvoyé qu'ici et dans l'email.
- Règles :
  - seul un document `draft` peut être envoyé, sinon `409 "Ce document a déjà été envoyé"` ;
  - il faut au moins un signataire de rôle `signer`, sinon `422` ;
  - le champ `field` est obligatoire quand `placement == "manual"` ;
  - le PDF d'origine est copié en version `kind='sent'` ;
  - en mode `sequential`, seul le premier signataire passe à `notified` et reçoit l'email. Sinon, tous les signataires le reçoivent ;
  - un événement `sent` est créé ;
  - un `cc` ne reçoit que la copie finale (tâche 10).
- Produces : `POST /api/documents/{id}/remind` → renvoie l'email aux signataires `notified` ou `opened`, et crée l'événement `reminded`. `POST /api/documents/{id}/cancel` → `status='cancelled'`.
- Contenu de l'email (gabarit `invite`) :
  - objet : `{app_name} : {expéditeur} vous invite à signer « {titre} »` ;
  - bouton « Ouvrir le document » ;
  - pied de page « avec soon sign », sauf pour le plan `enterprise`.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_send_sequential_notifies_first_only(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    r = await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=True))
    assert r.json()["status"] == "sent"
    assert [m.to for m in outbox] == ["a@x.ci"]
    assert r.json()["signers"][0]["sign_url"].startswith("https://lesmetis.soonsign.ci/s/")

async def test_send_parallel_notifies_all(member_login, draft_doc, outbox):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci", "b@x.ci"], sequential=False))
    assert sorted(m.to for m in outbox) == ["a@x.ci", "b@x.ci"]

async def test_cannot_send_twice(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))
    assert (await c.post(f"/api/documents/{d}/send", json=send_body(["a@x.ci"]))).status_code == 409

async def test_manual_placement_requires_field(member_login, draft_doc):
    c = await member_login("lesmetis"); d = await draft_doc(c)
    body = send_body(["a@x.ci"], placement="manual")
    assert (await c.post(f"/api/documents/{d}/send", json=body)).status_code == 422
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter les routes `send`, `remind` et `cancel`.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: envoi pour signature, relance et annulation`.

---

### Task 8 : apposition de la signature sur le PDF

**Files :**
- Create : `backend/app/services/stamp.py`, `backend/app/frdates.py`, `backend/tests/test_stamp.py`

**Interfaces :**
- Produces : `fr_date(dt: datetime) -> str` → `"8 décembre 2026"` (heure d'Abidjan).
- Produces : `@dataclass Zone(page: int, x: float, y: float, w: float, h: float)`. Les coordonnées sont des fractions de la page **affichée** (origine en haut à gauche) ; `page` commence à 1.
- Produces : `auto_zone(index: int, count: int) -> Zone`. Il place `count` zones côte à côte en bas de la dernière page : marges latérales 0.08, écart 0.04, `h = 0.13`, bas de la zone à 0.08 du bord. Le marqueur spécial `page = -1` signifie « dernière page ».
- Produces : `stamp(pdf: bytes, zone: Zone, *, signature_png: bytes | None, typed_name: str | None, full_name: str, place: str, signed_at: datetime, ref: str) -> bytes`. Il dessine dans la zone :
  - le cadre du cachet en #6E3FA3, tourné de -4°, avec « Lu et approuvé » puis `"{place}, le {fr_date}"` ;
  - la signature en #1B2FB3 (l'image PNG, ou `typed_name` dans une police manuscrite embarquée) ;
  - la ligne de preuve `"{full_name}, signé électroniquement le JJ/MM/AAAA à HH:MM"`, puis `"Réf. {ref}"`.

  Une feuille par-dessus est créée avec reportlab, puis fusionnée avec `page.merge_page` de pypdf. Il faut tenir compte de `/Rotate` et de la `mediabox` pour convertir les coordonnées affichées en coordonnées PDF.
- Produces : `initial_all_pages(pdf: bytes, initials: str) -> bytes`. Il pose les initiales en bas à droite de chaque page, sauf la dernière.

- [ ] **Step 1 : tests qui échouent**

```python
def test_auto_zones_side_by_side():
    a, b = auto_zone(0, 2), auto_zone(1, 2)
    assert a.page == b.page == -1 and a.y == b.y and a.x < b.x and a.x + a.w < b.x

def test_stamp_keeps_pages_and_writes_mention(fixture_bytes):
    out = stamp(fixture_bytes("portrait_4p.pdf"), auto_zone(0, 1), signature_png=None, typed_name="Koffi Yao",
                full_name="Koffi Yao", place="Abidjan", signed_at=datetime(2026, 12, 8, 14, 32, tzinfo=UTC), ref="SS-2026-04813")
    r = PdfReader(io.BytesIO(out))
    assert len(r.pages) == 4
    txt = r.pages[3].extract_text()
    assert "Lu et approuvé" in txt and "Abidjan, le 8 décembre 2026" in txt and "Réf. SS-2026-04813" in txt
    assert "Lu et approuvé" not in r.pages[0].extract_text()

@pytest.mark.parametrize("name", ["landscape_1p.pdf", "rotate90_1p.pdf", "letter_2p.pdf"])  # Review Focus 1
def test_stamp_lands_at_visual_bottom(fixture_bytes, name):
    out = stamp(fixture_bytes(name), auto_zone(0, 1), signature_png=None, typed_name="K", full_name="Koffi Yao",
                place="Abidjan", signed_at=datetime(2026, 12, 8, tzinfo=UTC), ref="SS-2026-00001")
    y_ratio = visual_y_of_text(out, "Réf. SS-2026-00001")  # helper de test : position verticale affichée (0 en haut, 1 en bas)
    assert 0.80 < y_ratio < 0.97
```

(`visual_y_of_text` se trouve dans `tests/pdf_helpers.py` : il parcourt le texte avec `visitor_text` de pypdf, puis applique `/Rotate` et la `mediabox` pour obtenir la position affichée.)

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `frdates.py` (les noms de mois français écrits en dur, sans dépendre de la locale du système) et `stamp.py`. Embarquer la police manuscrite `MrsSaintDelafield-Regular.ttf` (licence OFL) dans `app/assets/`.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: apposition du cachet Lu et approuvé et de la signature`.

---

### Task 9 : parcours public du signataire

**Files :**
- Create : `backend/app/routers/signing.py`, `backend/app/services/signing.py`, `backend/tests/test_signing.py`

**Interfaces :**
- Consumes : `hash_token`, `stamp`, `auto_zone`, `Zone`, `Storage`, `Mailer`, `current_tenant`.
- Produces, `services/signing.py` :
  - `sign(session, signer: Signer, payload: SignIn, ip: str, ua: str) -> Document` ;
  - `refuse(session, signer, reason, ip, ua)` ;
  - `notify_next(session, document)`.
- Routes, toutes sous `/api/sign/{token}`, sans session collaborateur. Pour toutes, l'entreprise vient du `Host` et le signataire de `hash_token(token)`. Un jeton inconnu donne `404 "Lien invalide"`. Si le document est `cancelled`, `expired`, `refused` ou `completed`, ou si le signataire a déjà signé ou refusé, la réponse est `410` avec un message selon le cas, par exemple `"Vous avez déjà signé ce document"` ou `"Ce document a expiré"`.
  - `GET` → `{document:{title, ref, page_count, expires_at, signature_level}, signer:{full_name, email_masked}, sender:{full_name}, tenant:{app_name, color, mono, logo_url}}`. Au premier appel, l'événement `opened` est créé et le statut passe à `opened`.
  - `GET /pdf` → la dernière version du document (`sent` ou `signed`), en `application/pdf`.
  - `POST /viewed {page:int}` → ajoute la page à `pages_viewed` (sans doublon) et crée l'événement `page_viewed`.
  - `POST /otp` → génère un code à 6 chiffres (`secrets.randbelow`) et enregistre `otp_hash = sha256(secret|code)`, `otp_expires_at = maintenant + 10 min`, `otp_attempts = 0`. Le code part par email ; la réponse est `204`. Pour un niveau `simple` : `400`.
  - `POST /sign {approved: true, full_name, place, signature_png_b64?: str, typed_name?: str, otp?: str}` :
    - `approved` doit être vrai, sinon `422 "Cochez « Lu et approuvé » pour signer"` ;
    - il faut exactement une des deux formes de signature ;
    - en niveau avancé, le code est vérifié : s'il est faux, `otp_attempts += 1` et `400 "Code incorrect"` ; au 5ᵉ échec, le code est effacé et la réponse est `429 "Trop d'essais. Demandez un nouveau code."` ; s'il est expiré, `400 "Code expiré"` ;
    - le document est verrouillé par `SELECT ... FOR UPDATE` ; si le statut du signataire n'est plus signable, `409 "Signature déjà en cours ou terminée"` ;
    - la signature est apposée sur la dernière version, puis une nouvelle version `kind='signed', label='Signée par {nom}'` est créée ;
    - l'événement `signed` est créé, avec `{pages_viewed, page_count, skipped_reading: len(pages_viewed) < page_count, method: 'draw'|'type', level}` ;
    - si `initials_each_page`, `initial_all_pages` est appliqué avec les initiales tirées de `full_name` (« Koffi Yao » → « KY ») avant l'apposition de la signature ;
    - l'expéditeur reçoit l'email « {nom} a signé « {titre} » » ;
    - en mode séquentiel, le suivant est notifié ; si tous les `signer` ont signé, `finalize` est appelé (tâche 10, laissé vide ici).
  - `POST /refuse {reason}` → motif obligatoire (5 caractères minimum). Le document passe à `refused`, l'événement `refused` est créé et l'expéditeur reçoit un email.
- Chaque événement enregistre `ip` (premier élément de `X-Forwarded-For`, sinon l'adresse du client) et `user_agent`.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_full_advanced_signature(sent_doc, public_client, outbox):
    url_token, doc = await sent_doc(level="advanced", signers=["koffi@x.ci"])
    c = await public_client("lesmetis")
    assert (await c.get(f"/api/sign/{url_token}")).json()["document"]["page_count"] == 4
    await c.post(f"/api/sign/{url_token}/viewed", json={"page": 1})
    await c.post(f"/api/sign/{url_token}/otp")
    code = outbox[-1].otp_code
    r = await c.post(f"/api/sign/{url_token}/sign", json={"approved": True, "full_name": "Koffi Yao", "place": "Abidjan", "typed_name": "Koffi Yao", "otp": code})
    assert r.status_code == 200
    ev = await last_event(doc, "signed")
    assert ev.data["skipped_reading"] is True and ev.data["pages_viewed"] == [1]

async def test_approval_required(sent_doc, public_client):
    t, _ = await sent_doc(level="simple"); c = await public_client("lesmetis")
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": False, "full_name": "K", "place": "A", "typed_name": "K"})
    assert r.status_code == 422

async def test_otp_attempts_limited(sent_doc, public_client):  # Review Focus 4
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/otp")
    body = {"approved": True, "full_name": "K", "place": "A", "typed_name": "K", "otp": "000000"}
    codes = [(await c.post(f"/api/sign/{t}/sign", json=body)).status_code for _ in range(5)]
    assert codes == [400, 400, 400, 400, 429]

async def test_otp_expired(sent_doc, public_client, outbox, frozen_time):
    t, _ = await sent_doc(level="advanced"); c = await public_client("lesmetis")
    await c.post(f"/api/sign/{t}/otp"); frozen_time.tick(minutes=11)
    r = await c.post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "K", "place": "A", "typed_name": "K", "otp": outbox[-1].otp_code})
    assert r.json()["detail"] == "Code expiré"

async def test_double_submit_signs_once(sent_doc, public_client):  # Review Focus 2
    t, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=False); c = await public_client("lesmetis")
    body = {"approved": True, "full_name": "K", "place": "A", "typed_name": "K"}
    r1, r2 = await asyncio.gather(c.post(f"/api/sign/{t}/sign", json=body), c.post(f"/api/sign/{t}/sign", json=body))
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
    assert await count_versions(doc, kind="signed") == 1

@pytest.mark.parametrize("state,msg", [("signed", "Vous avez déjà signé ce document"), ("cancelled", "Ce document a été annulé"),
                                       ("expired", "Ce document a expiré"), ("refused", "Ce document a été refusé")])
async def test_dead_links_return_410(sent_doc, public_client, put_in_state, state, msg):  # Review Focus 3
    t, doc = await sent_doc(level="simple"); await put_in_state(doc, t, state)
    r = await (await public_client("lesmetis")).get(f"/api/sign/{t}")
    assert r.status_code == 410 and r.json()["detail"] == msg

async def test_sequential_notifies_next(sent_doc, public_client, outbox):
    t1, doc = await sent_doc(level="simple", signers=["a@x.ci", "b@x.ci"], sequential=True)
    await (await public_client("lesmetis")).post(f"/api/sign/{t1}/sign", json={"approved": True, "full_name": "A", "place": "Abidjan", "typed_name": "A"})
    assert outbox[-1].to == "b@x.ci"

async def test_refuse(sent_doc, public_client, outbox):
    t, doc = await sent_doc(level="simple"); c = await public_client("lesmetis")
    assert (await c.post(f"/api/sign/{t}/refuse", json={"reason": "Montant faux"})).status_code == 200
    assert (await doc_status(doc)) == "refused" and "refusé" in outbox[-1].subject
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter le service et les routes. La zone vient de `Zone(**signer.field)` en mode manuel, sinon de `auto_zone(index parmi les signataires de rôle signer, nombre de signataires)`.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: parcours public de signature avec OTP et preuve de lecture`.

---

### Task 10 : clôture (scellement, certificat, copies)

**Files :**
- Create : `backend/app/services/seal.py`, `backend/app/services/certificate.py`, `backend/tests/test_finalize.py`, `backend/scripts/make_dev_seal.py`
- Modify : `backend/app/services/signing.py` (`finalize`)

**Interfaces :**
- Produces : `seal(pdf: bytes, *, p12: bytes, password: str, reason: str = "Document signé avec Soon Sign") -> bytes`. Il utilise `pyhanko.sign.signers.SimpleSigner.load_pkcs12` puis `PdfSigner` (PAdES baseline B-B, champ invisible). Dans ce plan, l'horodatage par un tiers de confiance (TSA) n'est pas activé ; il est configurable plus tard.
- Produces : `certificate_pdf(document: Document, signers: list[Signer], events: list[Event], final_sha256: str, tenant: Tenant) -> bytes`. Le PDF A4 en français s'intitule « Certificat de preuve ». Il contient :
  - le titre du document, la référence, l'entreprise ;
  - pour chaque signataire : nom, email masqué, niveau, heure de vérification du code, pages lues sur le total ou « a signé sans lire toutes les pages », date et heure de signature (GMT), IP et appareil ;
  - l'empreinte SHA-256 du document final ;
  - la chronologie des événements.
- Produces : `finalize(session, document)`. Il scelle la dernière version, qui devient `kind='final', label='Version finale scellée'`, puis génère le certificat (`kind='certificate'`). Le document passe à `completed` avec `completed_at`, et l'événement `completed` est créé. Le PDF scellé et le certificat sont envoyés en pièces jointes à tous les signataires, aux `cc` et à l'expéditeur.
- `scripts/make_dev_seal.py` génère un certificat auto-signé `var/dev-seal.p12` pour le développement et les tests. Le certificat de production fait l'objet du plan 3.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_finalize_after_last_signature(sent_doc, public_client, outbox, versions_of):
    t, doc = await sent_doc(level="simple", signers=["a@x.ci"])
    await (await public_client("lesmetis")).post(f"/api/sign/{t}/sign", json={"approved": True, "full_name": "A", "place": "Abidjan", "typed_name": "A"})
    kinds = [v.kind for v in await versions_of(doc)]
    assert kinds == ["original", "sent", "signed", "final", "certificate"]
    assert (await doc_status(doc)) == "completed"
    assert {name for name, _ in outbox[-1].attachments} == {"Contrat de prestation 2027 - signé.pdf", "Certificat de preuve.pdf"}

def test_sealed_pdf_validates_and_detects_tampering(fixture_bytes, dev_seal):
    sealed = seal(fixture_bytes("portrait_4p.pdf"), p12=dev_seal.p12, password=dev_seal.password)
    status = validate_first_signature(sealed, trust=dev_seal.cert)   # helper de test basé sur pyhanko.sign.validation
    assert status.intact and status.valid
    tampered = append_incremental_text(sealed, "modifié")            # helper de test : mise à jour incrémentale du PDF
    assert not validate_first_signature(tampered, trust=dev_seal.cert).docmdp_ok

def test_certificate_mentions_skipped_reading(make_signed_case):
    pdf = certificate_pdf(**make_signed_case(pages_viewed=[1], page_count=4))
    txt = "".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    assert "Certificat de preuve" in txt and "a signé sans lire toutes les pages (1 sur 4)" in txt
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `seal.py`, `certificate.py`, `finalize` et le script de certificat de développement.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: scellement PAdES, certificat de preuve et envoi des copies`.

---

### Task 11 : tableau de bord et coffre-fort

**Files :**
- Create : `backend/app/routers/vault.py`, `backend/tests/test_vault.py`
- Modify : `backend/app/routers/documents.py` (liste et détail)

**Interfaces :**
- Produces, routes (collaborateur connecté) :
  - `GET /api/documents?status=&folder_id=&q=&page=` → `{items:[{id, ref, title, status, signers_done, signers_total, updated_at}], total}`. La recherche `q` porte sur le titre, la référence et le nom ou l'email des signataires. Les documents en corbeille sont exclus. Un `member` ne voit que ses documents, un `admin` les voit tous.
  - `GET /api/documents/stats` → `{pending, completed_this_month, avg_sign_minutes}`.
  - `GET /api/documents/{id}` → `{..., signers:[...], versions:[{id, seq, kind, label, sha256, created_at}], events:[...], retention_until}`.
  - `GET /api/versions/{id}/download` → redirection `302` vers `Storage.url(...)`. Le nom de fichier est en français, par exemple `"Contrat de prestation 2027 - signé.pdf"`.
  - `GET/POST/PATCH/DELETE /api/folders` → dossiers, imbriqués via `parent_id`. On ne peut supprimer qu'un dossier vide (`409` sinon).
  - `DELETE /api/documents/{id}` → corbeille (`deleted_at = maintenant`) ; `POST /api/documents/{id}/restore` → restauration.
  - `DELETE /api/documents/{id}?permanent=true` (admin) → `409 "Document conservé jusqu'au {date}"` si le document est `completed` et que `completed_at + retention_years` n'est pas dépassé. Sinon, les lignes et les fichiers sont supprimés et l'événement `purged` est journalisé.

    Cas particulier de l'immuabilité : la suppression des versions et des événements d'un document échu passe par une fonction SQL `purge_document(doc_id uuid)` en `SECURITY DEFINER`, avec une garde sur la date de conservation. Elle est ajoutée dans la migration `0002_purge.py`.
  - `GET /api/folders/{id}/export` → flux ZIP qui contient, pour chaque document terminé du dossier et de ses sous-dossiers, `{ref} - {titre}/` avec `signé.pdf`, `certificat.pdf` et `journal.csv` (colonnes : date, événement, personne, ip, appareil).

- [ ] **Step 1 : tests qui échouent**

```python
async def test_member_sees_own_documents_admin_sees_all(...): ...
async def test_search_by_signer_name(...): ...
async def test_detail_lists_versions_in_order(...):  # seq strictement croissants, kinds attendus
async def test_trash_and_restore(...): ...
async def test_cannot_purge_within_retention(admin_login, completed_doc):
    c = await admin_login("lesmetis"); d = await completed_doc(c)
    r = await c.delete(f"/api/documents/{d}?permanent=true")
    assert r.status_code == 409 and r.json()["detail"].startswith("Document conservé jusqu'au")
async def test_export_zip_contents(admin_login, completed_doc):
    c = await admin_login("lesmetis"); d = await completed_doc(c, folder="Contrats clients")
    z = zipfile.ZipFile(io.BytesIO((await c.get(f"/api/folders/{folder_id}/export")).content))
    assert any(n.endswith("/signé.pdf") for n in z.namelist()) and any(n.endswith("/journal.csv") for n in z.namelist())
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter les routes et la migration `0002_purge.py`.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: tableau de bord, dossiers, corbeille, conservation et export`.

---

### Task 12 : marque de l'entreprise

**Files :**
- Create : `backend/app/routers/branding.py`, `backend/tests/test_branding.py`

**Interfaces :**
- Produces, routes (admin de l'entreprise) :
  - `PATCH /api/branding {app_name?, color?, mono?}` → nouvelle marque. Règles :
    - `color` au format `#RRGGBB`, avec un contraste d'au moins 4,5:1 contre le blanc, sinon `422 "Couleur trop claire pour du texte blanc"` (même formule de luminance que dans `maquettes/marque.html`) ;
    - `mono` : 1 à 3 lettres majuscules ;
    - `app_name` : 2 à 60 caractères.
  - `POST /api/branding/logo` (PNG ou SVG, 1 Mo maximum, PNG d'au moins 512×512) → `logo_key`. Le SVG est nettoyé : on refuse un fichier qui contient `<script`, `on*=` ou `href="javascript:`.
- Le changement de sous-domaine n'est pas proposé ici. Il passe par la console Soon, car il casserait les liens déjà envoyés.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_update_color_and_name(admin_login, client):
    c = await admin_login("lesmetis")
    assert (await c.patch("/api/branding", json={"color": "#0F6B4F", "app_name": "Les Métis Sign"})).status_code == 200
    assert (await c.get("/api/tenant")).json()["color"] == "#0F6B4F"

async def test_light_color_rejected(admin_login):
    r = await (await admin_login("lesmetis")).patch("/api/branding", json={"color": "#F5C518"})
    assert r.status_code == 422

async def test_member_cannot_change_brand(member_login):
    assert (await (await member_login("lesmetis")).patch("/api/branding", json={"mono": "LM"})).status_code == 403

async def test_svg_with_script_rejected(admin_login):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    r = await (await admin_login("lesmetis")).post("/api/branding/logo", files={"file": ("l.svg", svg, "image/svg+xml")})
    assert r.status_code == 422
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter la route.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: personnalisation de la marque`.

---

### Task 13 : console Soon (entreprises clientes)

**Files :**
- Create : `backend/app/routers/console.py`, `backend/tests/test_console.py`

**Interfaces :**
- Consumes : `console_session` (tâche 2), `hash_password`, `issue_session`, `new_link_token` (tâche 4).
- Produces, routes, servies uniquement sur l'hôte `console.soonsign.ci` (`console.localhost` en développement) :
  - `POST /api/console/login` → cookie `ss_console` (JWT avec `role: "platform"`).
  - `GET /api/console/tenants` → `[{id, slug, name, plan, status, users, sent_this_month, storage_bytes, trial_ends_at}]`.
  - `POST /api/console/tenants {name, slug, app_name?, color, plan, admin_email, admin_name, trial: bool}` → `201`.
    - Le slug doit respecter `^[a-z0-9](-?[a-z0-9])*$`, faire 3 à 30 caractères et ne pas être réservé (`app`, `api`, `console`, `www`, `mail`, `admin`). Sinon `422`. S'il existe déjà, `409 "Cette adresse est déjà prise"`.
    - `app_name` vaut `"{name} Sign"` par défaut, et `mono` les initiales des deux premiers mots de plus de deux lettres.
    - Avec `trial`, `status='trial'` et `trial_ends_at = maintenant + 30 jours`.
    - Le premier admin est créé et invité par email (tâche 4).
  - `PATCH /api/console/tenants/{id} {status?, plan?, retention_years?}`.
  - Script `python -m app.console_admin create --email ...` pour créer le premier `PlatformAdmin` (mot de passe saisi au clavier).

- [ ] **Step 1 : tests qui échouent**

```python
async def test_create_tenant_invites_admin(console_client, outbox):
    r = await console_client.post("/api/console/tenants", json={"name": "Assur'Lagune", "slug": "assur-lagune", "color": "#0E7490",
                                  "plan": "business", "admin_email": "dg@assur.ci", "admin_name": "Mariam Traoré", "trial": True})
    assert r.status_code == 201 and r.json()["app_name"] == "Assur'Lagune Sign"
    assert outbox[-1].to == "dg@assur.ci" and "assur-lagune.soonsign.ci/invitation/" in outbox[-1].html

@pytest.mark.parametrize("slug", ["api", "Les Metis", "a", "-x"])
async def test_bad_slugs(console_client, slug): ...  # 422

async def test_console_routes_not_on_tenant_host(tenant_client):
    c = await tenant_client("lesmetis")
    assert (await c.get("/api/console/tenants")).status_code == 404

async def test_tenant_admin_cookie_not_valid_on_console(admin_login, console_host_client): ...  # 401
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter les routes et le script.
- [ ] **Step 4 :** lancer les tests. Attendu : PASS.
- [ ] **Step 5 :** commit `feat: console Soon pour créer et gérer les entreprises`.

---

### Task 14 : tâche quotidienne

**Files :**
- Create : `backend/app/jobs.py`, `backend/tests/test_jobs.py`

**Interfaces :**
- Produces : `async def run_daily(now: datetime) -> dict[str, int]`, appelée par `python -m app.jobs daily` (planificateur de l'hébergeur, chaque jour à 06:00 GMT). Elle passe par la session console et traite chaque entreprise. Elle renvoie les compteurs `{reminded, expired, integrity_errors, purged}`.
  - **Relances** : pour les documents `sent` dont `last_reminder_at` (ou à défaut `sent_at`) date de 3 jours ou plus, les signataires `notified` ou `opened` reçoivent l'email de relance, puis `last_reminder_at = now`.
  - **Expiration** : les documents `sent` dont `expires_at < now` passent à `expired` ; l'événement `expired` est créé et l'expéditeur reçoit un email.
  - **Intégrité** : on recalcule le sha256 des versions `final` créées depuis le dernier passage, plus un échantillon de 2 % des plus anciennes. En cas d'écart, l'événement `integrity_error` est créé et l'équipe Soon est alertée par email (`settings.ops_email`).
  - **Corbeille** : les documents en corbeille depuis plus de `trash_days` et hors période de conservation sont purgés par `purge_document`. Ceux qui sont encore sous conservation restent en corbeille sans être supprimés.

- [ ] **Step 1 : tests qui échouent**

```python
async def test_reminder_every_three_days(sent_doc, outbox): ...      # J+2 : rien ; J+3 : 1 email ; J+4 : rien
async def test_expiry(sent_doc): ...                                 # expires_at hier -> expired, lien en 410
async def test_integrity_error_detected(completed_doc, storage): ... # fichier altéré dans LocalStorage -> integrity_errors == 1
async def test_trash_purge_respects_retention(...): ...              # brouillon en corbeille 31 j -> purgé ; document terminé -> conservé
```

- [ ] **Step 2 :** lancer les tests. Attendu : FAIL.
- [ ] **Step 3 :** implémenter `jobs.py`.
- [ ] **Step 4 :** `uv run pytest -v` (toute la suite). Attendu : tout passe.
- [ ] **Step 5 :** commit `feat: tâche quotidienne de relance, expiration, intégrité et purge`.

---

## Ce que ce plan ne couvre pas (et où c'est traité)

| Sujet du bilan | Où |
|---|---|
| Interface (maquettes → Next.js), détection des bords du scan dans le navigateur | Plan 2 |
| Neon, R2, Resend, domaines `*.soonsign.ci`, TLS, certificat de scellement de production, sauvegarde quotidienne des fichiers vers un second emplacement, verrouillage d'objets R2 | Plan 3 |
| Domaine propre au client, emails depuis son domaine, SMS et WhatsApp, modèles, envoi en masse | V2 (nouveau plan le moment venu) |
| Paiement des abonnements (mobile money) | Plan dédié après les premiers clients pilotes |
