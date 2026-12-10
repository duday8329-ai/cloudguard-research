# CloudGuard application

CloudGuard is a local web application for reviewing AWS Infrastructure as Code. The interface is served by a FastAPI service, scan records are stored in SQLite, and the five deterministic policy checks retain the research project's defined SIDs and heuristic deductions.

## Features

- Batch upload of Terraform (`.tf`, `.tf.json`) and CloudFormation (`.yaml`, `.yml`, `.json`) files, with an editable single-file input.
- Findings include policy SID, severity, source line/evidence, heuristic deduction, and remediation guidance.
- A per-file score uses `max(0, 100 - sum(policy deductions))`. The scan summary displays the lowest per-file score as the conservative overview.
- Scan history and JSON/CSV reports are persisted locally in `data/cloudguard.sqlite3`.
- Rescans create a new scan record and report resolved, remaining, and newly observed policy types.
- Repair previews reuse the project's deterministic repair engine. Inferred CIDRs and wildcard IAM permissions remain manual-review items. Preview checks are not native Terraform or CloudFormation validation.
- A configurable local `ALLOW`/`BLOCK` severity gate. It does not deploy to AWS.

## Run on Windows

From this directory, install dependencies and start the local service:

```powershell
python -m pip install -r requirements.txt
./run.ps1
```

Open `http://127.0.0.1:8000`. The interactive API reference is at `http://127.0.0.1:8000/docs`.

Alternatively:

```powershell
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

## API overview

- `GET /api/health`, `GET /api/policies`
- `POST /api/scans` with `{ "files": [{ "filename": "example.tf", "content": "..." }] }`
- `GET /api/scans`, `GET /api/scans/{id}`
- `POST /api/scans/{id}/rescan` with modified file content
- `POST /api/scans/{id}/repair-preview`, `POST /api/repair-download` (ZIP for multiple preview files)
- `POST /api/scans/{id}/gate`
- `GET /api/scans/{id}/report.csv`, `GET /api/scans/{id}/report.json`

## Boundaries

The matcher is text-pattern based and does not build a complete Terraform or CloudFormation semantic model. Comments, variables, modules, intrinsic functions, and indirect references can cause false matches or missed cases. Scores are prioritization heuristics, not calibrated probabilities. Files are stored only in the local SQLite database while it exists; protect or remove that database when it contains sensitive configuration. The app requires no AWS credentials and makes no AWS API calls.
