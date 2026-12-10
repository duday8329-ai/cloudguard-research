# CloudGuard final-year project

This folder packages the application, research evidence, conference materials, samples, and documentation separately.

## Run locally
From this folder, install the backend with python -m pip install -r backend/requirements.txt, then run python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000. API docs: /docs.

In a second terminal, enter frontend/, run npm install and npm run dev. Vite proxies API calls to the local backend.

## Folders
- frontend: React/Vite interface
- backend: FastAPI service, policy engine, and tests
- sample_files: IaC examples
- research: benchmark, labels, experiments, and reproduction scripts
- conference: paper and submission materials
- documentation: architecture and project explanation

The detector is pattern-based and the risk score is heuristic. Repair previews need review, do not replace native IaC validation, and do not deploy to AWS.
