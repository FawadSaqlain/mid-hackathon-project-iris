# IRIS — Incident Response & Investigation System

A local-only Django DFIR investigation workspace built to the verified **IRIS PRD v1.1**. It supports one simulated analyst, application security/audit events in the documented CSV/JSON schema, five deterministic detection rules, an event timeline, SHA-256 evidence verification, append-only custody entries, a containment checklist, and database-backed PDF reports.

> **Important:** IRIS is an educational investigation-support MVP, not a SIEM. Findings are leads, not proof of an attack. It has no authentication and must remain bound to `127.0.0.1`. Do not expose it to a public network. Analyst attribution is simulated and custody records are application-level, not a legally guaranteed chain of custody.

## Requirements

- Python 3.11 or newer
- Windows 10/11, macOS, or Linux
- Internet is needed only to install Python packages the first time. Runtime is local; no API keys or external services are used.

## Windows setup (PowerShell)

Open PowerShell in the extracted `iris_project` folder:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate --run-syncdb
python manage.py check
python manage.py test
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
python manage.py test
python manage.py runserver 127.0.0.1:8000
```

## First-run demo

1. Create an investigation (for example, `IRIS Demo Investigation`).
2. Open **Log Analysis** and download or upload `iris_sample.csv` (or `iris_sample.json`).
3. The included sample is designed to produce exactly **8 findings**: R01=1, R02=1, R03=1, R04=3, R05=2. Expected severity totals: Critical=1, High=3, Medium=4. R04 should also report 21 successful logins skipped because each account lacked three earlier successful logins at the time of those events.
4. Open a finding, inspect its contributing records, and review the timeline.
5. Upload an evidence file in **Evidence Vault**, verify it, download it, and add a custody note.
6. Complete checklist items and add notes.
7. Enter a conclusion and generate the PDF report.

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

- The application binds to `127.0.0.1` only and has no authentication. Do not change the bind address or deploy publicly without implementing authentication, authorization, secure secret management, and a proper deployment review.
- Django CSRF protection and template auto-escaping remain enabled.
- Log and evidence files are never executed. Evidence files are stored, not parsed.
- Log-derived text is escaped before PDF rendering.
- `.txt` logs, `.evtx` parsing, syslog, network/port scanning, endpoint agents, real-time monitoring, automatic containment, AI, and arbitrary custom application formats are out of scope.

## Tests

Run:

```bash
python manage.py check
python manage.py test
```

The included Django tests cover the principal PRD acceptance paths: checklist creation, exact sample detection totals, CSV/JSON parity, invalid input, unsupported extension, insufficient R04 history, evidence hashing/verification, append-only custody, checklist persistence, PDF generation, and repeatable analysis. The PRD also specifies manual UI/performance checks (including responsive width and manual on-disk tampering) that should be rehearsed on the target laptop.
