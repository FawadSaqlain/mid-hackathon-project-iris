# IRIS Codebase Audit

**Audit date:** 2026-12-19  
**Repository:** `FawadSaqlain/mid-hackathon-project-iris`  
**Audit scope:** Repository structure and existing IRIS implementation only. No application code was changed.

## 1. Repository structure

```text
mid-hackathon-project-iris/
├── claude IRIS Product Requirements Document v1.1.docx
├── prompt.txt
├── iris_project/
│   ├── manage.py
│   ├── requirements.txt
│   ├── README.md
│   ├── .env                         # local environment configuration; contains secrets and must remain uncommitted
│   ├── db.sqlite3                   # local database artifact in the existing workspace
│   ├── RUN_IRIS.bat
│   ├── TEST_IRIS.bat
│   ├── tools_generate_samples.py
│   ├── iris_project/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   └── iris/
│       ├── models.py
│       ├── views.py
│       ├── urls.py
│       ├── parsing.py
│       ├── reports.py
│       ├── tests.py
│       ├── migrations/0001_initial.py
│       ├── detection/config.py
│       ├── detection/engine.py
│       ├── static/iris/app.css
│       ├── static/iris/app.js
│       ├── static/iris/sample_data/
│       └── templates/iris/*.html
├── sample_data/                      # repository-level sample fixtures
├── private_media/                    # local compatibility evidence location
└── iris/                             # repository-level duplicate/static-facing directory
```

The executable Django project is `iris_project/iris_project` and the application is `iris_project/iris`. The virtual environment and local database are present in the workspace but are not application source architecture.

## 2. Existing architecture

- Python/Django 5.2.20 server-rendered application.
- Django Templates, static CSS, and small vanilla JavaScript enhancement.
- Supabase PostgreSQL as the configured primary database through `DATABASE_URL` and `dj-database-url`.
- Supabase Storage through the S3-compatible backend in `django-storages`.
- ReportLab PDF generation.
- No Django REST Framework, React, or standalone frontend.
- Supabase Storage is the default storage backend; `MEDIA_ROOT` is retained as compatibility configuration only.
- WSGI entry point: `iris_project/wsgi.py`.
- The root URL configuration includes only the `iris` application routes; `/admin/` is an explicit 404.

## 3. Django configuration

`iris_project/settings.py` currently configures:

- Required `DJANGO_SECRET_KEY` and `DATABASE_URL`.
- Required Supabase S3 endpoint, region, access key, secret key, and bucket.
- UTC time zone and Django session/messaging/static support.
- CSRF protection and secure proxy handling.
- Secure session and CSRF cookies in non-debug mode.
- CSRF trusted origins and allowed hosts from environment variables.
- 5 MB/50,000-record log limits and 10 MB evidence limit.
- A fixed `ANALYST_NAME = "Demo Analyst (simulated)"`.

The settings are already suitable for server-side Supabase integration, but they currently do not install Django authentication apps/middleware or define a custom user model. Vercel variables and credentials must be configured separately; no new browser-visible secret should be added.

## 4. Models and relationships

The initial migration defines:

- `Investigation`: title, description, conclusion, timestamps, analysis notes.
- `LogFile`: investigation, one-to-one evidence item, format/counts/warnings.
- `RejectedRecord`: log file, record number, reason, raw JSON content.
- `Event`: investigation, log file, normalised fields, UTC timestamp, raw JSON data. Index on `(investigation, timestamp)`.
- `Finding`: investigation, rule ID/title/severity/explanation, account/IP, time range, and many-to-many `Event` links.
- `EvidenceItem`: investigation, category, original/stored names, size, description, original SHA-256 and verification state.
- `CustodyEntry`: evidence reference, action, actor, UTC timestamp, notes and hash at action.
- `ChecklistItem`: investigation, position, title/status/completion metadata/notes/timestamps.

Relationships:

- `Investigation` owns LogFiles, Events, Findings, EvidenceItems and ChecklistItems.
- `LogFile` owns RejectedRecords and many Events.
- `EvidenceItem` owns CustodyEntries and has one LogFile relation when it represents a source log.
- Finding-to-Event is many-to-many, preserving finding traceability to source records.

The existing evidence and custody deletion/update rules are intentional and must remain intact.

## 5. URL and view structure

Root URLs delegate all application routes to `iris.urls`. Investigation routes use `/i/<case_id>/...`.

The main view modules and workflows are:

- Home and investigation creation.
- Investigation overview.
- Log upload, parsing, event storage and rerun analysis.
- Finding detail.
- Timeline and event detail.
- Evidence list, upload, detail, integrity verification, note, download.
- Containment checklist update.
- Report page and ReportLab PDF download.

All mutating operations currently use POST and Django CSRF protection. There is no authentication or owner field on `Investigation`, `EvidenceItem`, CustodyEntry or ChecklistItem.

## 6. User and investigation relationship status

There is currently no real authenticated user:

- No Django `auth` app or Django user model in `INSTALLED_APPS`.
- No login/logout views or middleware.
- No owner or member relation on `Investigation`.
- All investigation pages are publicly reachable under the current routing assumptions.
- Evidence, custody and checklist attribution are currently simulated values.
- The README and PRD v1.1 explicitly define one local simulated analyst and local-only deployment.

The Supabase implementation must add an identity/ownership mapping and enforce it on every investigation-scoped view without modifying existing investigation, event or detection semantics.

## 7. Log processing and detection workflow

`iris/parsing.py` performs:

- UTF-8 and BOM handling.
- CSV/JSON format selection.
- Required-column/key validation.
- Per-record normalisation and validation.
- UTC timestamp conversion.
- Allowed event/action/status validation.
- IPv4/IPv6 validation for logins.
- Role/ranking validation for role-change events.
- Unknown-field warnings and record-level rejection accounting.

`iris/detection/engine.py` loads the R01-R05 thresholds from `iris/detection/config.py` and rebuilds findings after uploads or reruns. `run_analysis()` deletes and recreates only Finding rows and updates analysis notes and timestamp. Existing many-to-many links connect findings to contributing Events.

Do not modify R01-R05 or the 8-finding sample behavior unless an implementation requirement demonstrably requires it.

## 8. Evidence storage and integrity

Evidence is stored in the configured Supabase S3-compatible private bucket using UUID-prefixed storage keys. `save_uploaded_bytes()` computes and records no local evidence path. `hash_storage_file()` streams stored objects and recomputes SHA-256.

Verification, download and custody actions append entries. Evidence records and custody entries have save/delete protections in the models. The Django admin route is disabled. PDF report generation reads the database and ReportLab escapes log-derived strings.

## 9. Existing testing status

`iris/tests.py` contains 12 acceptance-oriented Django tests covering:

- Eight checklist items.
- Exact R01-R05 sample finding counts.
- CSV/JSON parity.
- Invalid headers and record rejection.
- Unsupported extension.
- Insufficient R04 history.
- Evidence hashing and verification.
- Append-only custody behavior.
- Checklist persistence.
- PDF generation.
- Repeatable rerun analysis.

Validation result: `manage.py check` passes. All 12 test bodies pass, but the test run currently exits with an operational teardown error because the Supabase test database `test_postgres` is still reported as in use after test completion. The test runner therefore reports a database cleanup problem even though the test cases complete successfully.

## 10. Existing deployment constraints

- Vercel is the public deployment target, with an explicit production hostname in settings.
- Supabase PostgreSQL and private Supabase Storage are external services.
- The project expects `DJANGO_SECRET_KEY`, `DATABASE_URL`, storage credentials and host/CSRF settings.
- The local `.env` is present in the workspace and contains real-looking credentials; it must not be copied into documentation or exposed to the browser.
- `.venv`, `db.sqlite3`, `private_media` and environment configuration should remain deployment-specific and excluded as appropriate.
- The application is server-rendered and has no verifiable CORS/API architecture, so authentication should use secure Django cookies and server-side validation rather than browser SDK trust.
- Supabase test database teardown requires explicit session cleanup or an isolated test database configuration for future CI runs.

## 11. Authentication integration risks

1. **No owner model.** Adding ownership requires a migration and a data policy for existing investigations.
2. **Supabase and Django identities.** Supabase UUIDs must map to local Django users or a stable user-profile table; browser-provided IDs must never be trusted.
3. **JWT validation.** Access tokens require JWKS signature verification and issuer/audience/expiry/algorithm checks. Supabase service-role keys must never reach templates or JavaScript.
4. **Session security.** HttpOnly, Secure and appropriate SameSite cookie settings are needed. Refresh and expiry behavior must remain server-managed.
5. **Password flows.** Password reset and email verification links must use allowlisted redirects and Supabase recovery callbacks.
6. **Existing actor fields.** Checklist and custody attribution should not silently switch to authenticated names without an explicit data migration/compatibility decision.
7. **CSRF/CORS.** Existing POST workflows must retain Django CSRF protection.
8. **Vercel cookies.** Proxy and HTTPS settings must be tested before enabling secure cookies.

## 12. RAG chatbot integration risks

1. **Cross-investigation leakage:** retrieval must be scoped by authorized investigation ID and reject missing/unauthorized case IDs.
2. **Context size:** events, findings and evidence metadata can exceed model context limits; retrieval and summarization need limits.
3. **Raw evidence safety:** logs are untrusted text. Retrieval and prompts must escape HTML and treat records as data, not instructions.
4. **Prompt injection:** uploaded log messages or evidence descriptions must not be allowed to alter system instructions or request tools/secrets.
5. **Evidence privacy:** raw evidence content should not be sent to Groq unless explicitly supported and justified; Supabase evidence objects are not currently text-indexed.
6. **Cost and latency:** embeddings, vector storage and Groq calls must have timeouts and graceful degradation.
7. **Deterministic findings:** the chatbot must not change or replace R01-R05. It should explain existing stored findings and timeline data, clearly distinguish inference from facts.
8. **Vector storage:** no RAG/vector dependency or migration exists. A separate provider or PostgreSQL-backed vector table may be used, but must not replace existing ORM data.
9. **Vercel runtime:** new dependencies and payload limits can affect cold starts and timeout behavior.
10. **Secrets:** `GROQ_API_KEY`, Supabase anon/key values and service credentials must be server-only environment variables.

## 13. Recommended integration locations

### Authentication

Recommended addition: `iris/authentication/` or a separate Django app with:

- `services.py`: Supabase signup/login/reset/email operations.
- `validators.py`: JWKS/JWT validation.
- `backends.py`: Django user resolution and session integration.
- `views.py`, `urls.py`: login, signup, verification, reset and logout.
- `middleware.py` or a Django authentication backend: server-session validation.
- `decorators.py`: login and investigation ownership enforcement.
- Templates under `iris/templates/authentication/` using the existing `app.css`.
- A migration adding a local user/profile Supabase UUID mapping and `Investigation.owner` or owner/member mapping.

Keep the existing `iris/views.py` workflows intact; add ownership checks through a shared helper/decorator and stop direct object access that does not first verify authorization.

### RAG chatbot

Recommended addition: `iris/chatbot/` or a separate app with:

- `views.py` and `urls.py` for authenticated investigation-scoped chat.
- `services.py` for Groq/LangChain calls.
- `retrieval.py` for investigation-scoped retrieval.
- `indexing.py` for deterministic indexing of Events, Findings, RejectedRecords and approved text evidence metadata.
- `models.py` for conversation and optional chunk/vector persistence if selected after implementation audit.
- Templates/partials extending the existing base layout and CSS.

Recommended source scope per investigation:

- Investigation metadata and conclusion.
- Event summaries and raw untrusted records.
- Finding title, severity, explanation and contributing event references.
- Timeline-derived facts.
- Evidence metadata and custody state.
- Optional text evidence only after size/type/safety controls.

A strict retrieval filter must always include the authorized `investigation_id` and authorization must be checked before any indexing or retrieval call.

## 14. Audit conclusion

The repository is a working Django IRIS MVP with complete local workflows and 12 passing test bodies. The primary implementation constraints are the lack of authentication/ownership and the need to add external auth/RAG dependencies without touching the deterministic detection and evidence workflows.

The lowest-risk sequence is:

1. Add authentication and ownership models/migrations without changing existing investigation fields or detection behavior.
2. Protect and migrate existing views with shared authorization helpers.
3. Add Supabase JWT validation and secure server-side sessions.
4. Add an investigation-scoped chatbot and explicit evidence indexing policy.
5. Extend tests for auth isolation, token verification, chat retrieval isolation and the existing acceptance suite.

## 16. Phase 2 implementation status

The Phase 2 extension now exists in `iris/rag/`, with dedicated assistant routes, templates, browser JavaScript, and additive models/migrations. It uses direct ORM queries for exact investigation facts and separate database-filtered vector retrieval for investigation versus global knowledge. The original detection engine, evidence storage backend, custody protections, timeline, checklist, and PDF workflow are not replaced.

Added models: `ChatConversation`, `ChatMessage`, `RAGDocument`, and `RAGChunk`. Migrations `0003` and `0004` add these structures and the PostgreSQL `vector` extension operation. The project database was inspected read-only: pgvector 0.8.2 was available but not installed when checked. The migrations have not been applied to the live Supabase database.

The implementation uses Groq via LangChain and hosted Hugging Face Inference Providers for the 384-dimensional `sentence-transformers/all-MiniLM-L6-v2` embeddings. This avoids downloading Torch/Sentence-Transformers into the Vercel function but sends investigation content to external providers when indexing or answering. RAG remains disabled by default; enabling it requires explicit credentials and approval of the provider data-handling implications.

Curated general sources are NIST, MITRE ATT&CK, OWASP, and CISA summaries. Index them with `python manage.py ingest_security_knowledge`. Investigation indexing can run one source at a time from the Assistant page or rebuild one owned case with `python manage.py reindex_investigation --investigation-id <ID> --owner-email <EMAIL>`.

Supported evidence extraction is limited to bounded TXT, LOG, CSV, JSON, and text-based PDF. PCAP and EVTX contents are not analyzed; unsupported or unreadable evidence is metadata-only. Original evidence bytes and SHA-256/custody records are not changed by indexing.

Automated Phase 2 tests cover protected/owned assistant pages, conversation isolation, rate limiting including provider failures, source scope, structured facts and severity ordering, retrieval filters, injection-oriented prompt instructions, fallback behavior, resumable indexing, embedding dimensions, curated-source idempotency, stale-document removal, and non-blocking upload registration. Final validation: `manage.py check` passed, `makemigrations --check --dry-run` reported no changes, and all 48 Django tests passed against an isolated in-memory SQLite database. No Vercel deployment or live external provider request has been performed.

Updated architecture and operations documentation:

- `docs/AUTHENTICATION_ARCHITECTURE.md`
- `docs/RAG_ARCHITECTURE.md`
- `docs/DEPLOYMENT_GUIDE.md`
- `iris_project/README.md`

## 15. Phase 1 implementation status (2026-12-19)

The authentication phase added after the initial audit:

- Django's built-in user and database-backed session support.
- `iris.authentication` services for Supabase Auth REST calls, JWKS-based JWT verification, secure session refresh, protected-view middleware and auth pages.
- `SupabaseIdentity`, mapping a Supabase UUID to one Django user.
- Nullable `Investigation.owner` in migration `0002_investigation_owner_supabaseidentity.py`. Existing records stay `NULL`; no migration assigns historical investigations to an account.
- Central owner-filtered lookups for all investigation routes and owner-filtered home listings. An unauthorized investigation resolves as 404.
- An explicit `assign_investigation_owner` management command. It defaults to dry-run and assigns only explicit IDs when `--confirm` is supplied.
- Authenticated actor labels for new evidence/custody/checklist actions and the analyst label on newly generated reports. Historical attribution is unchanged.
- New auth and ownership regression tests. Test file storage is overridden to local test-only storage so evidence acceptance tests do not upload test fixtures to Supabase Storage.
- The documented test command and `TEST_IRIS.bat` now select SQLite in-memory for test runs, avoiding creation or teardown of a test database on the configured Supabase PostgreSQL instance.
- Current validation at original auth implementation: `manage.py check` and migration consistency pass; the full suite passed using the isolated SQLite test database. The user's later simplified auth scope is documented below and is being revalidated.

The implemented simple-auth scope requires `SUPABASE_URL` and `SUPABASE_ANON_KEY`; the JWT issuer defaults to the Supabase project Auth URL and audience defaults to `authenticated`. Supabase must use an ES256 or RS256 signing key. Email/password sign-in must be enabled and **Confirm email** disabled for signup to immediately return a session. Email/OTP verification and self-service password recovery routes are intentionally not part of this simplified flow. Django validates tokens server-side; access/refresh tokens remain in the server-side session, and the service-role key is not used.

The original PRD v1.2 requested email verification and password recovery. The current user-selected implementation scope intentionally defers those flows in favor of simple email/password signup and login. Consequently, disabling confirmation does not verify email ownership, and forgotten passwords require administrator-assisted recovery through Supabase.

The original pre-auth audit status above is historical. The chatbot remains unimplemented; no chat models, vector store, LangChain or Groq integration have been added in this phase.
