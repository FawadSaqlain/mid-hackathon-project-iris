# IRIS — Incident Response & Investigation System

A Django DFIR investigation workspace built to the **IRIS PRD v1.2**. It supports Supabase Auth-backed analyst accounts and per-user investigation ownership while preserving the original CSV/JSON processing, five deterministic detection rules, event timeline, SHA-256 evidence verification, append-only custody entries, containment checklist, and database-backed PDF reports.

> **Important:** IRIS is an educational investigation-support MVP, not a SIEM. Findings are leads, not proof of an attack. Email/password signup and login are used without email/OTP confirmation or self-service password recovery. The backend validates access-token signatures and enforces investigation ownership; never expose service-role keys or other privileged credentials to the browser. Analyst attribution for historical records remains simulated, and custody records are application-level, not a legally guaranteed chain of custody.

## Requirements

- Python 3.11 or newer
- Windows 10/11, macOS, or Linux
- Supabase project with Auth, PostgreSQL, and private Storage configured.
- Internet access for Supabase Auth, database, and storage. The existing app also supports deployment on Vercel.

## Windows setup (PowerShell)

Open PowerShell in the extracted `iris_project` folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate --run-syncdb
python manage.py check
$env:DATABASE_URL = "sqlite:///:memory:"
python manage.py test
Remove-Item Env:DATABASE_URL
python manage.py runserver 127.0.0.1:8000
```

If PowerShell blocks activation, run this once in the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Then open **http://127.0.0.1:8000/**.

## macOS / Linux setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate --run-syncdb
python manage.py check
DATABASE_URL=sqlite:///:memory: python manage.py test
python manage.py runserver 127.0.0.1:8000
```

## Supabase authentication setup

Set these server-side environment variables in `iris_project/.env` and in Vercel project settings. Do not commit the `.env` file or put credentials in templates or JavaScript:

```text
SUPABASE_URL=https://YOUR_PROJECT.supabase.co
SUPABASE_ANON_KEY=YOUR_PROJECT_ANON_KEY
SUPABASE_JWT_AUDIENCE=authenticated
SUPABASE_JWT_ISSUER=https://YOUR_PROJECT.supabase.co/auth/v1
```

`SUPABASE_JWT_AUDIENCE` defaults to `authenticated`, and `SUPABASE_JWT_ISSUER` defaults to the project URL plus `/auth/v1`; they are shown above so the expected values are clear. The required settings are `SUPABASE_URL` and `SUPABASE_ANON_KEY`. The project URL must use HTTPS. Use the project's public anon/publishable key only; IRIS does not use a service-role key for authentication.

In Supabase Dashboard:

1. Enable **Email** as an Auth sign-in provider and keep email/password sign-in enabled.
2. Turn off **Confirm email** (wording/location varies across Supabase dashboard versions). With confirmation enabled, Supabase does not return an authenticated session after signup, so IRIS will not sign in the user automatically.
3. Ensure the project uses an asymmetric JWT signing key supported by the JWKS endpoint (ES256 or RS256). IRIS validates signature, issuer, audience, expiry, subject, and algorithm server-side.

After changing `.env`, stop and restart `python manage.py runserver`. Users can register and immediately continue into IRIS, then use the same email and password to sign in. The browser receives only the HttpOnly Django session cookie; Supabase access/refresh tokens remain in Django's server-side session.

**Recovery tradeoff:** this simple flow intentionally has no email verification, OTP, forgot-password, or reset-password page. If a user forgets their password, an administrator must handle recovery through Supabase Dashboard or you can later enable a recovery flow. Disabling email confirmation also means signup does not prove that the user controls the submitted email address.

### Existing investigations

The ownership migration leaves all pre-authentication investigations unowned. They remain hidden and inaccessible until an operator explicitly assigns each record to a Supabase-linked account. First sign in once with the intended owner email so its Django identity is created. Review candidate IDs, run the command without `--confirm` as a dry run, and only then apply:

```powershell
python manage.py assign_investigation_owner --owner-email analyst@example.com --investigation-ids 12 13
python manage.py assign_investigation_owner --owner-email analyst@example.com --investigation-ids 12 13 --confirm
```

The command refuses unknown IDs, repeated IDs, unlinked owners, and investigations that already have an owner. It never assigns all legacy rows implicitly.

## First-run demo

1. Sign up with an email and password. With Supabase email confirmation disabled, IRIS signs in immediately.
2. Create an investigation (for example, `IRIS Demo Investigation`).
3. Open **Log Analysis** and download or upload `iris_sample.csv` (or `iris_sample.json`).
4. The included sample is designed to produce exactly **8 findings**: R01=1, R02=1, R03=1, R04=3, R05=2. Expected severity totals: Critical=1, High=3, Medium=4. R04 should also report 21 successful logins skipped because each account lacked three earlier successful logins at the time of those events.
5. Open a finding, inspect its contributing records, and review the timeline.
6. Upload an evidence file in **Evidence Vault**, verify it, download it, and add a custody note.
7. Complete checklist items and add notes.
8. Enter a conclusion and generate the PDF report.

Other supplied samples:

- `invalid_headers.csv`: missing required `status` column; whole file rejected.
- `invalid_rows.csv`: 5 valid and 5 rejected records.
- `insufficient_history.csv`: no findings; R04 reports that 2 successful logins were not evaluated.

The same sample events are supplied as CSV and JSON to test format parity. Files are in `sample_data/` and offered for download on the Log Analysis page.

## Evidence integrity / tamper demonstration

Production evidence uses the configured private Supabase Storage bucket with UUID storage keys. The UI intentionally has no edit, replace, or delete action. The automated test suite overrides storage with a temporary local test-only directory. Never modify files in the production bucket to test hash verification.

To test mismatch handling safely, use a dedicated disposable Supabase project and bucket, or add a test-specific storage fixture. Upload a disposable file, alter only that test object's bytes, and verify that the result is **Mismatch** and a `verified_mismatch` custody entry is appended.

## Data and storage

- Primary database: Supabase PostgreSQL configured by `DATABASE_URL`.
- Evidence storage: the private Supabase Storage bucket configured by `SUPABASE_STORAGE_BUCKET`.
- Test-only local evidence storage: `test_private_media/` while the test storage override is active.
- Sample fixtures: `sample_data/` and `iris/static/iris/sample_data/`
- All application timestamps are stored and displayed in UTC.
- Uploaded files are stored under random UUID names and are not served as public static/media URLs. Downloads pass through the evidence view and append a custody entry.

Do not delete or reset the configured Supabase database or storage bucket as a demo cleanup step. Use a separate disposable project for destructive testing.

## Detection rules

| Rule | Logic | Severity |
|---|---|---|
| R01 | At least 5 failed logins for the same account and source IP within a 5-minute first-to-last window | Medium |
| R02 | Successful login after at least 5 failed logins for the account in the preceding 10 minutes; failures can come from any IP | High |
| R03 | At least 5 distinct accounts receive failed logins from one source IP within a 10-minute first-to-last window | High |
| R04 | Successful login from an IP not seen in earlier successful logins, or an unfamiliar device where a device baseline exists; requires 3 earlier successful logins | Medium |
| R05 | Successful role promotion to admin/superadmin; Critical when actor and target are the same account, otherwise High | High / Critical |

Thresholds and role ranks are centralized in `iris/detection/config.py`. Rules are deterministic. Re-running analysis rebuilds findings and does not duplicate them.

## Security and scope boundaries

- Every application page requires a valid Supabase-backed Django session. Every investigation lookup is scoped to the authenticated owner. Existing unowned records are not accessible until explicitly assigned.
- Access and refresh tokens are stored in the server-side Django session; passwords are never persisted by IRIS. JWTs are validated against the configured project's JWKS and issuer/audience.
- Configure `DJANGO_SECRET_KEY`, database and storage credentials, and Supabase settings only through private environment variables. Never configure a Supabase service-role key in the browser.
- Django CSRF protection and template auto-escaping remain enabled.
- Log and evidence files are never executed. Evidence extraction for RAG is opt-in and limited to supported text formats; the original evidence object and hash are never modified.
- Log-derived text is escaped before PDF rendering.
- `.txt` log ingestion, `.evtx`/PCAP content analysis, syslog, network/port scanning, endpoint agents, real-time monitoring, automatic containment, and arbitrary custom application formats are out of scope. The optional assistant does not replace detection rules or execute response actions.

## Tests

Run:

```bash
python manage.py check
DATABASE_URL=sqlite:///:memory: python manage.py test
```

The included Django tests cover the original PRD acceptance paths, Supabase auth-flow behavior, signed JWT validation, token refresh/expiry, legacy ownership assignment, cross-user investigation/evidence/report isolation, and assistant ownership/retrieval/indexing/provider-failure behavior. Evidence test files use a test-only storage override. Provider calls are mocked; live provider, UI/performance, and Vercel checks must be rehearsed separately in a non-production environment.

## Investigation assistant (Phase 2)

The optional Assistant page is available from each owned investigation. It combines exact structured records with separately retrieved investigation and general cybersecurity sources. It never replaces R01-R05, changes investigation records, or claims to perform containment actions. The interface labels investigation references separately from general guidance.

### Provider and privacy configuration

The assistant is disabled by default (`RAG_ENABLED=False`). Copy the placeholder settings from `.env.example` and configure these server-side only:

- `RAG_ENABLED=True`
- `GROQ_API_KEY`, `GROQ_MODEL` (`openai/gpt-oss-120b`), and `GROQ_FALLBACK_MODEL` (`openai/gpt-oss-20b`)
- `RAG_EMBEDDING_PROVIDER=local`, `RAG_EMBEDDING_MODEL=iris-hash-384-v1`, and `RAG_EMBEDDING_DIMENSIONS=384` for zero-cost, no-download local feature hashing (the default)
- `RAG_TOP_K`, `RAG_CHUNK_SIZE`, `RAG_CHUNK_OVERLAP`, `RAG_MAX_CHUNKS_PER_DOCUMENT`, `RAG_CHUNKS_PER_REQUEST`
- `IRIS_CHAT_MAX_MESSAGE_CHARS`, `IRIS_CHAT_MAX_CONTEXT_CHARS`, `IRIS_CHAT_MAX_PROMPT_CHARS` (maximum assembled Groq user prompt; defaults to 12000 characters), and `IRIS_CHAT_REQUEST_TIMEOUT_SECONDS`

The default local feature-hashing retriever needs no embedding token, model download, or external embedding call, and works in both local Django and Vercel runtimes. It matches words and adjacent word pairs rather than understanding semantic similarity, so its retrieval quality is lower than a trained embedding model. Groq still receives the prompt and retrieved investigation context for answer generation; review your Groq plan, quotas, and data-handling terms before enabling the assistant. Hugging Face hosted embeddings remain optional and require a token and provider credits.

Apply the additive migrations with `python manage.py migrate` after confirming the target Supabase database and its permission to enable the PostgreSQL `vector` extension. Then index curated general references:

```powershell
python manage.py ingest_security_knowledge
```

New log/evidence uploads register pending RAG metadata only; they do not call an embedding provider and continue to succeed if optional registration fails. Use **Index investigation** on the Assistant page to process all waiting sources through sequential bounded requests (up to `RAG_CHUNKS_PER_REQUEST` chunks each); progress and source counts update in the page, and the run can be stopped and resumed. Or rebuild one explicitly owned investigation with:

```powershell
python manage.py reindex_investigation --investigation-id 12 --owner-email analyst@example.com
```

Text extraction is limited to TXT, LOG, CSV, JSON, and text-based PDF up to configured bounds. Unsupported/encrypted/unavailable content is metadata-only. PCAP and EVTX contents are not analyzed. The command and UI do not modify original evidence or custody entries.

### Deployment notes

No Vercel deployment or live Groq/Hugging Face request has been performed. Validate provider access, database extension privileges, serverless execution duration, memory, cold starts, bundle size, and Postgres connection behavior in a non-production environment. If serverless limits are unsuitable, approve a separate lightweight RAG service rather than silently adding hosting.

See [RAG_ARCHITECTURE.md](../docs/RAG_ARCHITECTURE.md), [AUTHENTICATION_ARCHITECTURE.md](../docs/AUTHENTICATION_ARCHITECTURE.md), and [DEPLOYMENT_GUIDE.md](../docs/DEPLOYMENT_GUIDE.md) for detailed design and deployment constraints.
