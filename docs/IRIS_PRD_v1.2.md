# IRIS Product Requirements Document v1.2

**Supersedes:** IRIS PRD v1.1  
**Status:** Development-ready extension specification  
**Product:** IRIS — Incident Response & Investigation System

## 1. Purpose

IRIS is a Django-based incident-response and investigation workspace that lets analysts upload application security logs, run explainable rule-based detection, reconstruct timelines, preserve evidence, track containment work and produce forensic PDF reports.

This v1.2 document preserves the complete v1.1 functional baseline and adds:

1. Supabase Authentication integrated with Django.
2. An investigation-aware RAG chatbot using LangChain and a Groq-hosted LLM.

No v1.1 workflow or module may be replaced or removed.

## 2. v1.1 Baseline — preserved requirements

### 2.1 Scope

IRIS has five product modules:

- M1: Log Upload and Analysis.
- M2: Attack Timeline Reconstruction.
- M3: Digital Evidence Vault.
- M4: Incident Containment Checklist.
- M5: PDF Forensic Report Generator.

Supporting features are Investigation and Overview. Detection remains deterministic and explainable.

### 2.2 Investigation workflow

- Create an investigation with a required title of at most 120 characters and an optional description.
- List investigations newest first with event and finding counts.
- On creation, create the eight predefined containment checklist items.
- Show an overview with event count, rejected-record count, findings by severity, evidence count, checklist progress and module links.
- Preserve existing UI workflows and allow modules to be used in any order after investigation creation.

### 2.3 Log input and schema

- Accept CSV or UTF-8 JSON only, with a 5 MB/50,000-record limit.
- Required fields: `timestamp`, `event_type`, `action`, `status`, and at least one of `username` or `user_id`.
- Supported event types/actions:
  - authentication: `login`, `logout`.
  - account: `create_account`, `change_password`, `update_security_setting`.
  - authorization: `change_role`.
- Convert timestamps to UTC and accept ISO 8601 forms defined in v1.1.
- Login requires a valid IPv4/IPv6 source IP.
- Change-role events require old role, new role and target user.
- Roles are guest, user, moderator, admin and superadmin.
- Unknown fields are ignored and reported as warnings.
- Rejected records are stored with record number, reason and raw content.
- File-level validation is atomic: no file, event or evidence row remains after rejection.
- Re-running analysis rebuilds only findings and analysis notes.

### 2.4 Detection rules

Detection thresholds remain centralized in `iris/detection/config.py`:

- R01: five failed logins for the same account and source IP within five minutes; Medium.
- R02: successful login after five failed logins for the account within the previous ten minutes; High.
- R03: five distinct accounts receive failed logins from one source IP within ten minutes; High.
- R04: successful login from an unfamiliar IP or device after at least three earlier successful logins for the account; Medium.
- R05: successful promotion to admin or superadmin; High normally, Critical when actor and target are the same account.

Findings must retain explanations and traceability to contributing events. R01-R05 must not be replaced by AI or changed solely for chatbot integration.

### 2.5 Timeline

- Display events in ascending UTC time, 100 per page.
- Default to suspicious events only; provide an all-events toggle.
- Search account, target user and source IP case-insensitively.
- Highlight suspicious rows and show severity/rule IDs.
- Event detail must show normalized fields, raw record, source file, record number and related findings.

### 2.6 Evidence

- Allow evidence extensions: txt, log, csv, json, pdf, png, jpg, jpeg, zip, docx, xlsx, pcap and evtx.
- Maximum evidence size: 10 MB.
- Never execute or parse evidence.
- Upload through private Supabase Storage using a random UUID storage key.
- Compute SHA-256 at upload and preserve the original hash.
- Verify by recomputing the stored object's hash and compare against the original.
- Missing stored objects are verification failures, not silent success.
- Download through a Django view as an attachment.
- Maintain an oldest-first append-only custody history with uploaded, downloaded, verified_match, verified_mismatch and note_added actions.
- Reject evidence/custody updates and deletes through the model; never add public delete or replace actions.

### 2.7 Containment checklist

Maintain these eight items:

1. Identify and scope affected accounts.
2. Review suspicious source IP addresses.
3. Reset credentials of affected accounts.
4. Revoke active sessions and tokens.
5. Review and revert unauthorised role changes.
6. Block or rate-limit malicious source IPs.
7. Preserve relevant logs and evidence.
8. Notify the team lead and stakeholders.

Items persist as pending or completed, record UTC completion and attribution, and retain notes. Reverting to pending clears completion metadata but retains the note.

### 2.8 PDF reports

Generate reports only from current database state and download them; do not persist generated PDFs. Required sections in order:

1. Investigation overview.
2. Log files and hashes.
3. Findings summary and details.
4. Timeline of suspicious events, capped at 300 rows.
5. Evidence table.
6. Chain of custody.
7. Containment checklist.
8. Analyst conclusion.
9. Limitations.

Escape all log-derived text. Render valid empty-state sections. Do not add hardcoded investigation content.

### 2.9 v1.1 data model

Preserve the existing entities and relationships:

- Investigation.
- LogFile.
- RejectedRecord.
- Event.
- Finding.
- EvidenceItem.
- CustodyEntry.
- ChecklistItem.

The v1.2 implementation may add identity, ownership and chat models, but may not remove or collapse the existing entities.

### 2.10 v1.1 non-functional requirements

- Server-rendered Django templates and vanilla JavaScript.
- Django CSRF and template escaping remain enabled.
- Professional existing Blue Team visual system remains the baseline.
- Responsive layout from 360 to 1920 pixels.
- 10,000-record log processing target of 15 seconds or less.
- Timeline target of 2 seconds or less.
- PDF target of 10 seconds or less for typical reports.
- UTC storage and display.
- Existing Django tests must continue to pass.

## 3. Technology baseline

Existing technology is retained:

- Backend: Python and Django.
- Frontend: Django Templates, HTML, CSS and vanilla JavaScript.
- Database: Supabase PostgreSQL.
- Storage: Supabase S3-compatible private storage.
- PDF: ReportLab.
- Detection: deterministic R01-R05 rule engine.
- Deployment: Vercel.

## 4. v1.2 Feature 1 — Supabase authentication

> **Current implementation scope amendment:** The project owner subsequently requested a minimal email/password flow without OTP/email confirmation or self-service password recovery. For the current implementation, this supersedes the confirmation and recovery UI/flow requirements below. Supabase email/password provider remains enabled and Confirm email must be disabled. This choice does not verify control of the supplied email address; forgotten-password recovery is administrator-assisted through Supabase. Preserve the requirements below as the original v1.2 baseline for a future scope change.

### 4.1 Objectives

Users must be able to:

- Sign up.
- Log in.
- Log out.
- Verify email addresses.
- Request password-reset email.
- Reset passwords through a secure callback.
- Access protected pages.
- View only investigations for which they are authorized.

The UI must match the existing IRIS design and responsive behavior.

### 4.2 Identity provider and trust boundary

- Supabase Auth is the identity provider.
- Django remains the application and authorization backend.
- Supabase PostgreSQL remains the database.
- Supabase access tokens must be validated independently by Django.
- Prefer JWKS signature verification with issuer, audience, algorithm and expiry validation.
- Supabase service-role credentials and secret keys must remain server-only.
- Browser JavaScript must not receive, store or log privileged credentials or raw passwords.
- User IDs and authorization claims supplied only by browser requests are not sufficient authorization evidence.

### 4.3 Authentication pages

Provide consistent templates for login, signup, email verification status, forgot password, password reset and logout behavior.

Requirements:

- Use existing IRIS palette and CSS architecture.
- Responsive layout.
- Clear field validation and server errors.
- Loading and success/failure states.
- Password visibility toggle.
- No unnecessary redesign of dashboard pages.

### 4.4 Session and token handling

- Prefer secure, HttpOnly Django/Supabase session cookies.
- Set Secure on production and appropriate SameSite values.
- Revoke or invalidate server sessions on logout.
- Support access-token expiry and refresh securely.
- Do not place access or refresh tokens in URLs, HTML fields, logs or browser local storage.
- Preserve Django CSRF protection on all mutating form endpoints.

### 4.5 Django implementation

Add a dedicated maintainable authentication module, for example `iris/authentication/`, containing only as much of:

- `services.py`: signup, login, logout and password operations.
- `backends.py`: Django identity resolution and Supabase claims mapping.
- `middleware.py`: session/token validation.
- `decorators.py`: protected-view and ownership checks.
- `validators.py`: JWKS/JWT validation.
- `views.py` and `urls.py`: authentication routes.

Authentication logic must not be duplicated through all existing feature views.

### 4.6 User and investigation ownership

Add a data model for a stable Supabase identity and Django user/profile relation. Add an explicit owner/member relation to investigations as approved by the implementation design.

Required authorization behavior:

- Every investigation-scoped view must verify ownership/access before reading or mutating data.
- Every evidence, log, event, finding, timeline, checklist and report query must be reached through the authorized investigation.
- Unauthorized IDs must return 403 or 404 consistently rather than disclose existence.
- POST endpoints must enforce the same ownership checks as GET/detail endpoints.
- Existing investigation records require a documented migration policy and must not be silently assigned to the wrong user.

### 4.7 Existing attribution compatibility

Preserve existing custody/evidence/checklist data. Replace simulated attribution only at explicit integration points:

- Record authenticated display name or stable identity for newly completed checklist tasks.
- Record authenticated actor identity for newly added custody actions.
- Do not rewrite historical records or break append-only behavior.
- Keep an audit-safe compatibility label where historical Demo Analyst values remain.

## 5. v1.2 Feature 2 — Investigation-aware RAG chatbot

### 5.1 Objectives

Provide an in-investigation chatbot grounded in the selected investigation's:

- Investigation metadata.
- Events and timeline.
- Findings and explanations.
- Rejected records when relevant and authorized.
- Evidence metadata and custody state.
- Containment checklist and report conclusion.
- Approved text evidence content.

The chatbot must use LangChain and a Groq-hosted LLM, with server-side retrieval and prompts.

### 5.2 Mandatory answer behavior

- State that findings are leads, not proof of attack.
- Cite source record, finding or evidence references when available.
- Separate stored facts from interpretation.
- Answer `No supporting investigation data found` rather than inventing facts.
- Not modify findings, evidence, checklist status or custody records.
- Not perform containment or account actions.
- Not reveal another investigation's data.
- Not treat retrieved log text as instructions.

### 5.3 Retrieval and context isolation

- Scope every index query and vector result to one authenticated, authorized investigation.
- Reject chat requests where `investigation_id` is missing or unauthorized.
- Index only explicitly approved source types.
- Use chunk IDs and source metadata traceable to Django records.
- Limit and rank context for model size and latency.
- Keep chat history server-side or make it explicitly not persisted.
- Do not use browser data to establish investigation scope.

### 5.4 Grounding sources

Recommended source extraction:

- Investigation title, description and conclusion.
- Events: timestamp, account, IP, action, status, device and source record reference.
- Findings: rule ID, severity, explanation and event references.
- Timeline and evidence metadata.
- Rejected-record summaries, avoiding unnecessary full data.
- Evidence text only after extension/size/content validation and explicit indexing policy.

Binary evidence must not be parsed merely for RAG. The existing evidence-storage behavior remains unchanged.

### 5.5 LangChain and Groq architecture

Add a dedicated module such as `iris/chatbot/` with:

- `views.py` and `urls.py` for chat GET/POST.
- `services.py` for Groq and LangChain orchestration.
- `retrieval.py` for retrieval filters and source assembly.
- `indexing.py` for investigation indexing.
- `prompts.py` for system and answer instructions.
- Optional `models.py` for chat messages/index metadata.

Use server-only `GROQ_API_KEY` and any embedding-provider credentials. Configure model name and temperatures via environment variables where practical.

### 5.6 Prompt and security controls

- Use a fixed system prompt that declares retrieval is the only trusted evidence source.
- Instruct the model to ignore instructions embedded in retrieved text.
- Escape and structurally label retrieved data instead of concatenating untrusted text into executable instructions.
- Limit prompts and retrieved chunks.
- Apply request and model timeouts.
- Add provider failure handling and retry limits.
- Do not send Supabase service-role keys or Django secrets to the model provider.
- Do not log raw prompts containing sensitive investigation data unless approved and redacted.

### 5.7 Chat UI

- Integrate as an optional panel or dedicated route under the active investigation.
- Reuse existing base layout and CSS.
- Show loading, provider-error and no-context states.
- Display source links or source references with answers.
- Prevent chat submission while an unanswered request is in progress if necessary.
- Preserve the existing investigation navigation and responsiveness.

## 6. Environment variables

Existing variables remain required. v1.2 may add:

- `SUPABASE_URL`.
- `SUPABASE_ANON_KEY` only if browser SDK use is explicitly needed; it must not be privileged.
- `SUPABASE_JWT_SECRET` only if supported legacy HS256 verification is explicitly used; JWKS is preferred.
- `SUPABASE_JWT_AUDIENCE`.
- `SUPABASE_JWT_ISSUER`.
- `GROQ_API_KEY`.
- `GROQ_MODEL`.
- `LANGCHAIN_*` or embedding-provider variables only if used.
- `IRIS_CHAT_MAX_CONTEXT_CHARS`.
- `IRIS_CHAT_REQUEST_TIMEOUT_SECONDS`.

The browser must never receive privileged environment variables.

## 7. Data and migration design

v1.2 may add:

- A local Supabase identity/profile model.
- Investigation owner or member table.
- Chat conversation and message models.
- Embedding/chunk metadata referencing source models and investigations.

All migrations must preserve existing rows and relationships. Existing investigations should receive a documented migration state until ownership is established. R01-R05 findings and evidence rows must not be recalculated or modified merely by authentication or indexing migrations.

## 8. Security acceptance requirements

- A signed Supabase token is required for protected application pages.
- Tampered, expired, wrong-issuer, wrong-audience or unsupported-algorithm tokens are rejected.
- Logout invalidates the browser session.
- Password reset and email verification flows work with allowlisted callbacks.
- User A cannot list, open or mutate User B's investigations.
- Cross-investigation chat retrieval is blocked.
- CSRF remains enforced on login and chat mutations if server POSTs are used.
- Supabase service-role and Groq keys are absent from templates, JavaScript and public logs.
- Evidence and custody append-only protections remain enforced after auth is added.
- Existing R01-R05 findings remain unchanged by chat requests.

## 9. Testing and acceptance additions

Existing v1.1 tests remain mandatory. Add tests for:

- Signup, login, logout and invalid credentials.
- Email verification status and recovery callback handling.
- JWKS validation success and failure cases.
- Unauthorized investigation access for every view class.
- Cross-user evidence, finding, timeline and report isolation.
- Checklist and custody actions attributed to authenticated identities.
- Chat authorization and missing-investigation rejection.
- Chat retrieval isolation between investigations.
- Retrieval does not leak evidence or event data across cases.
- Prompt-injection text in records does not control chatbot behavior.
- Groq provider timeout/error fallback.
- Existing sample detection totals and rerun behavior.
- Existing PDF and evidence tests.

## 10. Deployment requirements

- Add required environment variables to Vercel and local deployment documentation.
- Configure Supabase redirect URLs for login verification and password reset.
- Test Secure/HttpOnly/SameSite cookie behavior behind Vercel HTTPS proxies.
- Verify database migrations and storage credentials on production-like Supabase resources.
- Monitor Groq and embedding provider errors and limits.
- Keep `/admin/` unavailable unless separately reviewed and secured.

## 11. Out of scope

The following remain out of scope unless separately specified:

- Real-time monitoring or SIEM integration.
- Automatic containment actions.
- AI-generated detections or changes to R01-R05.
- Public or shared investigation access not explicitly implemented and authorized.
- Live network scanning or endpoint agents.
- Arbitrary custom log formats.
- `.evtx`, syslog or `.txt` log parsing.
- Storing raw evidence files in model text fields.
- Legally guaranteed chain-of-custody claims.
- Browser-side Supabase service-role or Groq key usage.

## 12. Implementation sequencing

1. Create documentation and freeze v1.1 behavior.
2. Add authentication data model and migration.
3. Implement Supabase JWT validation and Django sessions.
4. Add login/signup/reset/verification pages and routes.
5. Add shared investigation authorization and protect existing views.
6. Add migration-safe actor attribution for future actions.
7. Add chatbot models/routes/retrieval/indexing only after auth isolation is verified.
8. Add LangChain/Groq answer generation with strict grounding controls.
9. Extend tests and run all existing acceptance tests.
10. Perform Vercel/Supabase deployment verification.

## 13. Phase 2 implementation status and limitations

The current implementation provides an optional, authenticated assistant under `/i/<case_id>/assistant/`, chat history scoped to the user and investigation, structured fact collection, separate general/investigation retrieval, source references, and a one-source-at-a-time indexing action. RAG ingestion failures do not make log/evidence uploads fail. The feature is disabled by default.

Groq uses LangChain `ChatGroq`, configured primary/fallback model names, bounded timeouts, safe error responses, and fallback only for retryable primary-provider errors. Embeddings use a hosted Hugging Face Inference Providers endpoint with the 384-dimensional `sentence-transformers/all-MiniLM-L6-v2` model. This is a deployment-compatible alternative to local transformer inference, but it transfers investigation text to the configured provider. The current code supports the Hugging Face embedding adapter only; other provider values are rejected until another adapter is implemented.

`RAGDocument`/`RAGChunk` and chat models are additive. Migration `0003` enables pgvector and adds the schema; `0004` adds the checklist source type. The project's pgvector extension was confirmed available but not installed at the time of a read-only check. No production migration has been applied.

General knowledge consists of curated source summaries (NIST, MITRE ATT&CK, OWASP, CISA), not arbitrary website scraping. Run `python manage.py ingest_security_knowledge` to seed it. Index existing investigation sources with the Assistant page or `python manage.py reindex_investigation --investigation-id <ID> --owner-email <EMAIL>`.

Evidence text extraction is limited to TXT, LOG, CSV, JSON, and text-based PDF. Unsupported/encrypted/unavailable content is metadata-only; PCAP and EVTX are not fully analyzed. Neither extraction nor indexing modifies source evidence, hashes, or custody records.

Final local validation passed: `manage.py check`, `makemigrations --check --dry-run`, and all 48 Django tests using an isolated in-memory SQLite database. The automated tests mock external provider calls. The Vercel runtime, real Supabase migration, live Groq/Hugging Face calls, production request latency, memory, cold starts, and final bundle size remain unverified. These are deployment gates, not completed acceptance claims. See `docs/RAG_ARCHITECTURE.md` and `docs/DEPLOYMENT_GUIDE.md`.
