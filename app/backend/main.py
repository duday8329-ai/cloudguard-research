from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parents[1]
ROOT = APP_DIR.parents[0]
DB_DIR = APP_DIR / "data"
DB_PATH = DB_DIR / "cloudguard.sqlite3"
STATIC_DIR = APP_DIR / "static"
sys.path.insert(0, str(ROOT))

try:
    from cloudguard.remediation.engine import repair
except ImportError:  # Keep the application runnable as a standalone folder.
    repair = None

POLICIES: list[dict[str, Any]] = [
    {"sid":"POL_AWS_S3_PUBLIC","name":"S3 public ACL indicator","severity":"CRITICAL","points":28,"pattern":r"public-read|public-write|publicread|accesscontrol:\s*publicread","guidance":"Remove public ACL grants and review S3 Block Public Access settings."},
    {"sid":"POL_AWS_RDS_PUBLIC","name":"RDS public-access flag enabled","severity":"CRITICAL","points":25,"pattern":r"publicly_accessible\s*[=:]\s*true|publiclyaccessible:\s*true","guidance":"Set the public-access property to false unless an approved architecture requires otherwise; validate network reachability separately."},
    {"sid":"POL_AWS_SG_UNRESTRICTED","name":"Unrestricted ingress CIDR pattern","severity":"HIGH","points":18,"pattern":r"0\.0\.0\.0/0","guidance":"Replace the broad CIDR with an approved source range or security-group reference."},
    {"sid":"POL_AWS_IAM_WILDCARD","name":"Wildcard IAM action","severity":"HIGH","points":18,"pattern":r"\"action\"\s*:\s*\"\*\"|action\s*=\s*\"\*\"|action\s*:\s*[\"']?\*[\"']?","guidance":"Replace wildcard actions with the smallest approved action set required by the workload."},
    {"sid":"POL_AWS_RDS_ENCRYPTION","name":"RDS storage encryption disabled","severity":"HIGH","points":14,"pattern":r"storage_encrypted\s*=\s*false|storageencrypted:\s*false","guidance":"Enable storage encryption and confirm the intended key-management configuration."},
]
SEVERITY = {"INFO":0,"LOW":1,"MEDIUM":2,"HIGH":3,"CRITICAL":4}
ALLOWED = {".tf",".tf.json",".yaml",".yml",".json"}
MAX_BYTES = 1_000_000

app = FastAPI(title="CloudGuard API", version="1.0.0", description="Local AWS Terraform and CloudFormation policy review.")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:8000", "http://localhost:8000"], allow_methods=["GET","POST"], allow_headers=["*"])

def db() -> sqlite3.Connection:
    DB_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

@app.on_event("startup")
def initialize() -> None:
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS scans(id TEXT PRIMARY KEY, created_at TEXT NOT NULL, file_count INTEGER NOT NULL, finding_count INTEGER NOT NULL, score INTEGER NOT NULL, threshold TEXT NOT NULL DEFAULT 'HIGH');
        CREATE TABLE IF NOT EXISTS scan_files(id TEXT PRIMARY KEY, scan_id TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE, file_name TEXT NOT NULL, source TEXT NOT NULL, format TEXT NOT NULL, score INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS findings(id TEXT PRIMARY KEY, file_id TEXT NOT NULL REFERENCES scan_files(id) ON DELETE CASCADE, policy_sid TEXT NOT NULL, policy_name TEXT NOT NULL, severity TEXT NOT NULL, points INTEGER NOT NULL, line_number INTEGER NOT NULL, evidence TEXT NOT NULL, guidance TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_files_scan ON scan_files(scan_id);
        CREATE INDEX IF NOT EXISTS idx_findings_file ON findings(file_id);
        """)

class InputFile(BaseModel):
    filename: str = Field(min_length=1, max_length=180)
    content: str

class ScanRequest(BaseModel):
    files: list[InputFile] = Field(min_length=1, max_length=100)
    threshold: str = "HIGH"

class RepairRequest(BaseModel):
    file_id: str
    policy_sid: str
    approved_cidr: str | None = None
    source: str | None = None

class GateRequest(BaseModel):
    threshold: str = "HIGH"

def analyze_file(filename: str, source: str) -> tuple[str, str, int, list[dict[str, Any]]]:
    suffix = ".tf.json" if filename.lower().endswith(".tf.json") else Path(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(415, f"Unsupported file type: {filename}")
    if len(source.encode("utf-8")) > MAX_BYTES:
        raise HTTPException(413, f"File exceeds the 1 MB limit: {filename}")
    findings: list[dict[str, Any]] = []
    for policy in POLICIES:
        match = re.search(policy["pattern"], source, re.I)
        if match:
            line = source.count("\n", 0, match.start()) + 1
            evidence = source.splitlines()[line-1].strip()[:400] if source.splitlines() else ""
            findings.append({"id":str(uuid.uuid4()),"policy_sid":policy["sid"],"policy_name":policy["name"],"severity":policy["severity"],"points":policy["points"],"line_number":line,"evidence":evidence,"guidance":policy["guidance"]})
    score = max(0, 100 - sum(f["points"] for f in findings))
    fmt = "Terraform" if suffix in {".tf", ".tf.json"} else "CloudFormation / YAML" if suffix in {".yaml", ".yml"} else "CloudFormation / JSON"
    return suffix, fmt, score, findings

def pack_scan(c: sqlite3.Connection, scan_id: str) -> dict[str, Any]:
    s = c.execute("SELECT * FROM scans WHERE id=?", (scan_id,)).fetchone()
    if not s:
        raise HTTPException(404, "Scan not found")
    files=[]
    for f in c.execute("SELECT * FROM scan_files WHERE scan_id=? ORDER BY file_name", (scan_id,)):
        findings=[dict(x) for x in c.execute("SELECT id,policy_sid,policy_name,severity,points,line_number,evidence,guidance FROM findings WHERE file_id=? ORDER BY line_number", (f["id"],))]
        files.append({"id":f["id"],"filename":f["file_name"],"source":f["source"],"format":f["format"],"score":f["score"],"findings":findings})
    return {"id":s["id"],"created_at":s["created_at"],"file_count":s["file_count"],"finding_count":s["finding_count"],"score":s["score"],"threshold":s["threshold"],"files":files}

@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status":"ok","service":"CloudGuard API","storage":"SQLite"}

@app.get("/api/policies")
def policies() -> list[dict[str, Any]]:
    return [{k:v for k,v in p.items() if k != "pattern"} for p in POLICIES]

@app.post("/api/repair-download")
def repair_download(payload: ScanRequest) -> Response:
    """Package user-approved preview copies without persisting this request."""
    buffer = io.BytesIO()
    used_names: set[str] = set()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for item in payload.files:
            if len(item.content.encode("utf-8")) > MAX_BYTES:
                raise HTTPException(413, f"File exceeds the 1 MB limit: {item.filename}")
            base = Path(item.filename).name
            if not base or base in {".", ".."}:
                raise HTTPException(400, "A repaired file has an invalid name")
            name = f"{base}.repaired"
            if name in used_names:
                raise HTTPException(400, f"Duplicate repaired filename: {base}")
            used_names.add(name)
            archive.writestr(name, item.content)
    buffer.seek(0)
    return Response(buffer.getvalue(), media_type="application/zip", headers={"Content-Disposition":"attachment; filename=cloudguard-repaired-files.zip"})

@app.post("/api/scans")
def create_scan(payload: ScanRequest) -> dict[str, Any]:
    threshold=payload.threshold.upper()
    if threshold not in SEVERITY: raise HTTPException(400,"Unknown severity threshold")
    # Validate every file before writing any part of the scan.
    prepared=[]
    for item in payload.files:
        suffix,fmt,score,findings=analyze_file(Path(item.filename).name,item.content)
        prepared.append((str(uuid.uuid4()),Path(item.filename).name,item.content,fmt,score,findings))
    scan_id=str(uuid.uuid4()); stamp=datetime.now(timezone.utc).isoformat()
    total_findings=sum(len(x[5]) for x in prepared)
    overall=min((x[4] for x in prepared),default=100)
    with db() as c:
        c.execute("INSERT INTO scans VALUES(?,?,?,?,?,?)",(scan_id,stamp,len(prepared),total_findings,overall,threshold))
        for file_id,name,source,fmt,score,findings in prepared:
            c.execute("INSERT INTO scan_files VALUES(?,?,?,?,?,?)",(file_id,scan_id,name,source,fmt,score))
            for f in findings:
                c.execute("INSERT INTO findings VALUES(?,?,?,?,?,?,?,?,?)",(f["id"],file_id,f["policy_sid"],f["policy_name"],f["severity"],f["points"],f["line_number"],f["evidence"],f["guidance"]))
        return pack_scan(c,scan_id)

@app.get("/api/scans")
def history(limit: int=Query(default=50, ge=1, le=200)) -> list[dict[str, Any]]:
    with db() as c:
        rows=c.execute("SELECT * FROM scans ORDER BY created_at DESC LIMIT ?",(limit,)).fetchall()
        return [dict(x) for x in rows]

@app.get("/api/scans/{scan_id}")
def get_scan(scan_id: str) -> dict[str, Any]:
    with db() as c: return pack_scan(c,scan_id)

@app.post("/api/scans/{scan_id}/rescan")
def rescan(scan_id: str, payload: ScanRequest | None = None) -> dict[str, Any]:
    with db() as c:
        old=pack_scan(c,scan_id)
        files=payload.files if payload else [InputFile(filename=f["file_name"],content=f["source"]) for f in c.execute("SELECT file_name,source FROM scan_files WHERE scan_id=?",(scan_id,))]
        threshold=old["threshold"]
    result=create_scan(ScanRequest(files=files,threshold=threshold))
    before={f["policy_sid"] for x in old["files"] for f in x["findings"]}
    after={f["policy_sid"] for x in result["files"] for f in x["findings"]}
    result["comparison"]={"resolved_policy_sids":sorted(before-after),"remaining_policy_sids":sorted(before&after),"new_policy_sids":sorted(after-before)}
    return result

@app.post("/api/scans/{scan_id}/gate")
def gate(scan_id: str, payload: GateRequest) -> dict[str, Any]:
    threshold=payload.threshold.upper()
    if threshold not in SEVERITY: raise HTTPException(400,"Unknown severity threshold")
    with db() as c:
        scan=pack_scan(c,scan_id)
    blockers=[{"file":file["filename"],**f} for file in scan["files"] for f in file["findings"] if SEVERITY[f["severity"]]>=SEVERITY[threshold]]
    return {"decision":"BLOCK" if blockers else "ALLOW","threshold":threshold,"blocking_count":len(blockers),"reasons":blockers,"note":"Local policy decision only. No AWS deployment is performed."}

@app.post("/api/scans/{scan_id}/repair-preview")
def repair_preview(scan_id: str, payload: RepairRequest) -> dict[str, Any]:
    with db() as c:
        pack_scan(c,scan_id)
        row=c.execute("SELECT file_name,source FROM scan_files WHERE id=? AND scan_id=?",(payload.file_id,scan_id)).fetchone()
    if not row: raise HTTPException(404,"File not found in scan")
    if repair is None: raise HTTPException(501,"Repair engine is not available")
    result=repair(payload.source if payload.source is not None else row["source"],payload.policy_sid,payload.approved_cidr)
    _,_,score,findings=analyze_file(row["file_name"],result.source)
    return {"filename":row["file_name"],"policy_sid":payload.policy_sid,"changed":result.changed,"auto_fixable":result.auto_fixable,"message":result.message,"source":result.source,"score":score,"remaining_findings":findings,"target_cleared":payload.policy_sid not in {f["policy_sid"] for f in findings},"structural_check":bool(result.source.strip())}

@app.get("/api/scans/{scan_id}/report.json")
def report_json(scan_id: str) -> Response:
    with db() as c: data=pack_scan(c,scan_id)
    for file in data["files"]: file.pop("source", None)
    return Response(json.dumps(data,indent=2),media_type="application/json",headers={"Content-Disposition":f'attachment; filename="cloudguard-{scan_id[:8]}.json"'})

@app.get("/api/scans/{scan_id}/report.csv")
def report_csv(scan_id: str) -> Response:
    with db() as c: data=pack_scan(c,scan_id)
    out=io.StringIO(); writer=csv.writer(out); writer.writerow(["scan_id","timestamp","file","format","file_score","policy_sid","policy","severity","risk_points","line","evidence","guidance"])
    for file in data["files"]:
        if not file["findings"]: writer.writerow([data["id"],data["created_at"],file["filename"],file["format"],file["score"],"","No findings","","","","",""])
        for f in file["findings"]: writer.writerow([data["id"],data["created_at"],file["filename"],file["format"],file["score"],f["policy_sid"],f["policy_name"],f["severity"],f["points"],f["line_number"],f["evidence"],f["guidance"]])
    return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":f'attachment; filename="cloudguard-{scan_id[:8]}.csv"'})

@app.get("/", response_class=HTMLResponse)
def home() -> str:
    path=APP_DIR/"index.html"
    return path.read_text(encoding="utf-8")

app.mount("/static",StaticFiles(directory=STATIC_DIR),name="static")
