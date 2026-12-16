# IASA — foundation 0.1

A runnable development foundation for Isha & Aditya's Smart Assistant. **Not the completed platform; not production or investor-demo ready.** DietSense and Campus Guardian are metadata records, not live integrations.

## Run
Requires Python 3.13 (tested) and pip.

```bash
cd iasa
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
uvicorn app:app --host 0.0.0.0 --port 8000
```

Open port 8000 and create a test account with a password of at least 12 characters. No seeded identities or passwords. API schema: `/openapi.json`; interactive docs: `/docs`. The API is under `/api/v1`.

SQLite is created on startup at `iasa.sqlite3`, or at the path in the `IASA_DB` environment variable. This is backend persistence, not browser storage. `.env.example` is a reference; variables must be exported manually. `IASA_SECURE_COOKIE=1` is required behind HTTPS. HTTP-only, SameSite=Strict sessions expire after 12 hours. The hosted preview uses secure cookies; local HTTP defaults to insecure cookies for development only.

## Implemented and tested at API level
- Registration, scrypt password hashing, login, hashed session tokens, expiry enforcement and logout.
- Private workspaces created per account; no member additions allowed to private spaces.
- Shared workspaces with explicit owner-granted membership for registered accounts.
- Membership checks on project, message and activity reads and writes.
- Owner-only project registration and member granting.
- Project metadata registry; all projects truthfully `not_configured`, no check timestamp or tools.
- Persistent workspace conversation with explicitly labeled **non-AI** system notices.
- Workspace activity records with actor and UTC timestamps.
- Responsive overview, assistant, projects, activity and settings pages using same-origin backend calls.
- Basic request protection header, CSP, no-store, output escaping and in-process authentication throttle.

## Not implemented
LLM/provider adapter implementation, actual tool execution, project API adapters, remote health checks, voice, scoped long-term memory, approval workflows, membership revocation UI, password recovery, email verification, MFA, account deletion, database migrations, production observability, distributed rate limits and production deployment. Consequential actions have no endpoint and cannot execute. `connectors.py` defines a future interface only. Registering a project is not connecting it.

## Verify manually
1. Create account A; verify CG and DietSense both say Not configured / Never checked.
2. Save a chat message; refresh and verify persistence and explicit non-AI notice.
3. Register another project; verify it stays unconfigured.
4. Create account B in a separate browser profile.
5. As A, create shared workspace and add B's registered email under Settings. B can select that shared workspace after signing in again or reloading.
6. Verify B cannot register projects there (owner permission required) and cannot access A's private workspace.
7. Open Activity and confirm actual recorded events.

Browser automation and a visual browser review have not been performed. Use a top-level preview tab if a browser's third-party cookie policy prevents login in an embedded preview.

## Architecture and data flow

```text
Browser UI (inline HTML/CSS/JS)
    | same-origin /api/v1; HTTP-only cookie + protected write header
    v
FastAPI -> session validation -> workspace membership / owner checks
    |                                            |
    +-> SQLite users/sessions/workspaces/members/projects/messages/activity

Future only (no runtime connection):
Authorized orchestration -> approval policy -> typed ProjectAdapter -> existing independent project API
```

No external network calls or LLM calls occur. The source projects remain untouched and independently operated. Personal and shared data are separate workspace rows; every workspace endpoint verifies membership. Shared workspace content is visible to all its members; it is not private per sender.

## Permission matrix

| Operation | Anonymous | Member | Owner |
|---|---|---|---|
| Register/login | Yes, throttled | Yes | Yes |
| Read workspace projects/messages/activity | No | Own memberships only | Own memberships only |
| Save message | No | Own memberships only | Own memberships only |
| Register project metadata | No | No | Yes |
| Grant shared workspace membership | No | No | Yes |
| Add private workspace member | No | No | No |
| Execute project tool | No | No | No |

## Threat model and limitations
- Cross-workspace ID guessing: membership checks and isolation tests. No independent security review yet.
- CSRF: custom JSON write header, no permissive CORS, SameSite strict cookies. Authentication routes set sessions and are throttled; origin allowlisting remains a hardening task.
- XSS: rendered user values escaped; inline script CSP is a development compromise. Adopt nonce-based/external scripts before production.
- SSRF and malicious tools: no URL configuration or network execution surface. Future adapters require allowlists and egress controls.
- Password attacks: scrypt and a per-process IP throttle. No MFA/recovery; no distributed throttle or external identity service.
- Private data: SQLite is unencrypted and files need host-level protection. No sensitive data should be entered in this hosted development environment.
- Audit tampering: database activity is not append-only or externally anchored. Do not describe it as tamper-proof.
- Shared membership is an immediate owner grant, not an accepted invitation. No revocation interface yet; use only test accounts.
- Registration is open; never expose this prototype as a public production service.
- SQLite connections and schema initialization are minimal development implementations. PostgreSQL/Alembic and lifecycle refactoring remain future work.

## Future connector onboarding
1. Audit project source and API specification; verify authentication, schemas, permissions and runtime.
2. Implement `ProjectAdapter` in `connectors.py` without replacing the original project's models/database.
3. Add bounded timeouts, structured error mapping and independent health observations.
4. Implement server-side tool schema validation, authorization, approval resolution and audit outcomes before enabling invoke.
5. Test success, unavailable, timeout, malformed response, denied, rate limited and cross-workspace cases.
6. Only then configure server-side secrets and enable selected tools. Metadata registration alone is never sufficient.

## Deployment / backup
The Dockerfile is supplied but **not built or verified**. No production deployment, reverse proxy, TLS, cloud resources, restore rehearsal or load testing has been performed. Before any deployment: identity hardening, secure cookies, HTTPS, production CSP, distributed limits, encrypted backups, migrations, retention controls and security review are required.

For a local backup stop the server, copy the SQLite database to protected storage, then restart. For restore stop the server and replace the file with the backup; test on a separate instance before relying on it. Never commit or share database files. No automated backup/restore verification was run.

## Execution evidence
Environment: Linux sandbox, Python 3.13; FastAPI 0.168.1, Uvicorn 0.58.0, pytest 9.0.3, httpx 0.28.1; Node 20.20.2 used only for JS syntax validation.

Commands executed:
- `pip -q install fastapi uvicorn httpx pytest`
- Initial `pytest -q`: 12 collection/setup errors due to module path; added `pytest.ini`.
- Next `python -m pytest -q`: 11 passed / 1 failed; found message INSERT placeholder count error, fixed it.
- Final `python -m pytest -q`: **12 passed**, one Starlette/httpx deprecation warning (see `test-results.txt`).
- `python -m compileall -q app.py connectors.py`: passed.
- Extracted inline JavaScript and ran `node --check frontend-check.js`: passed; scratch script removed.

API tests cover unauthenticated access, truthful project state, private isolation, write-header protection, persistent non-AI chat, private member denial, shared access/owner boundaries, validation and registry writes, login/logout, absent execution endpoint, security headers and short password rejection. Passing these tests is not proof of production security or live integration.

## Changelog
- 0.1: initial independently runnable foundation, API tests, registry-only adapter interface and documentation. No original repository was present or changed.

## Next phase
Refactor the foundation into auth/workspace/registry modules; add migrations, invite/revoke flows, stronger security tests and browser end-to-end tests. Then audit DietSense or Campus Guardian source and implement the first read-only connector. LLM orchestration, approvals, memory and voice are separate future phases.
