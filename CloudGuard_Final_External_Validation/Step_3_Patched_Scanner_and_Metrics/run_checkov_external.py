#!/usr/bin/env python3
"""Stage the 200 external files from source_manifest_sha256.csv and run Checkov 3.4.20 (with full passed/failed/skipped JSON)."""
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"
STEP3 = Path(__file__).resolve().parent
OUT_JSON = STEP3 / "checkov_external_results.json"


def run_checkov_batch(files: list[Path], framework: str, tmp_dir: Path, py_exe: str) -> tuple[list[dict], list[str], float]:
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for f in files:
        (tmp_dir / f.name).write_bytes(f.read_bytes())

    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            py_exe,
            "-m",
            "checkov.main",
            "-d",
            str(tmp_dir),
            "--framework",
            framework,
            "-o",
            "json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    dt = time.perf_counter() - t0
    if proc.stdout.strip():
        try:
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                data = [data]
            return data, [], dt
        except json.JSONDecodeError:
            pass

    if len(files) == 1:
        err_tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["Checkov error"]
        return [], [f"{files[0].name}: {err_tail[0]}"], dt

    mid = len(files) // 2
    d1, e1, t1 = run_checkov_batch(files[:mid], framework, tmp_dir, py_exe)
    d2, e2, t2 = run_checkov_batch(files[mid:], framework, tmp_dir, py_exe)
    return d1 + d2, e1 + e2, t1 + t2


def main():
    py_exe = sys.executable
    stage = STEP3 / "_checkov_stage_tmp"
    tmp_batch = STEP3 / "_checkov_batch_tmp"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "tf").mkdir(parents=True, exist_ok=True)
    (stage / "cfn").mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    for r in rows:
        fid = r["file_id"].strip()
        src_path = (BASE / "Step_1_Independent_Dataset" / r["local_path"].strip()).resolve()
        src = Path("\\\\?\\" + str(src_path)) if sys.platform == "win32" else src_path
        ext = Path(r["local_path"].strip()).suffix.lower() or ".yaml"
        sub = "tf" if r["format"].strip() == "Terraform" else "cfn"
        (stage / sub / f"{fid}{ext}").write_bytes(src.read_bytes())

    tf_files = sorted((stage / "tf").glob("*"))
    cfn_files = sorted((stage / "cfn").glob("*"))

    tf_data, tf_errs, tf_time = run_checkov_batch(tf_files, "terraform", tmp_batch, py_exe)
    cfn_data, cfn_errs, cfn_time = run_checkov_batch(cfn_files, "cloudformation", tmp_batch, py_exe)

    shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(tmp_batch, ignore_errors=True)

    out = {
        "checkov_version": "3.4.20",
        "tf_files": len(tf_files),
        "cfn_files": len(cfn_files),
        "tf_runtime_s": round(tf_time, 3),
        "cfn_runtime_s": round(cfn_time, 3),
        "total_runtime_s": round(tf_time + cfn_time, 3),
        "tf_errors": tf_errs,
        "cfn_errors": cfn_errs,
        "tf_results": tf_data,
        "cfn_results": cfn_data,
    }
    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"TF: {len(tf_files)} files, {len(tf_errs)} errors, {tf_time:.2f}s")
    print(f"CFN: {len(cfn_files)} files, {len(cfn_errs)} errors, {cfn_time:.2f}s")


if __name__ == "__main__":
    main()
