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

Evidence is stored under `private_media/evidence/` with UUID filenames. The UI intentionally has no edit, replace, or delete action. To demonstrate mismatch detection in a disposable local test:

1. Upload a small evidence file and open its detail page. Copy its stored filename from `private_media/evidence/` (the stored name is not the original filename).
2. Stop the server.
3. Append one byte to that stored file. In PowerShell:

```powershell
Add-Content -Path .\private_media\evidence\YOUR-UUID-FILENAME.txt -Value 'tamper'
```

4. Restart the server, open the evidence record, and press **Verify integrity**. The result should be **Mismatch**, and a `verified_mismatch` custody entry should be appended.

Use a disposable test file only. Do not tamper with source evidence you need to preserve.

## Data and storage

- SQLite database: `db.sqlite3`
- Uploaded log/evidence files: `private_media/evidence/`
- Sample fixtures: `sample_data/` and `iris/static/iris/sample_data/`
- All application timestamps are stored and displayed in UTC.
- Uploaded files are stored under random UUID names and are not served as public static/media URLs. Downloads pass through the evidence view and append a custody entry.

To reset a demo installation, stop the server and remove `db.sqlite3` and `private_media/`, then run migrations again. This permanently deletes the local demo records, so only do this with disposable test data.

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
- Log and evidence files are never executed. Evidence files are stored, not parsed.
- Log-derived text is escaped before PDF rendering.
- `.txt` logs, `.evtx` parsing, syslog, network/port scanning, endpoint agents, real-time monitoring, automatic containment, AI, and arbitrary custom application formats are out of scope.

## Tests

Run:

```bash
python manage.py check
DATABASE_URL=sqlite:///:memory: python manage.py test
```

The included Django tests cover the principal PRD acceptance paths, Supabase auth-flow behavior, signed JWT validation, token refresh/expiry, legacy ownership assignment, and cross-user investigation/evidence/report isolation. Evidence test files use a local test-only storage override. The PRD also specifies manual UI/performance checks (including responsive width and evidence tampering) that should be rehearsed on the target deployment.
