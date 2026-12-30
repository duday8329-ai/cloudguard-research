#!/usr/bin/env python3
"""Run Checkov 3.4.20 on all 200 external files, isolating any crashing CFN files via recursive split."""
import json
import shutil
import subprocess
import time
from pathlib import Path

STAGE = Path("ext_scan_tmp")
OUT_JSON = Path("checkov_external_results.json")


def run_checkov_batch(files: list[Path], framework: str, tmp_dir: Path) -> tuple[list[dict], list[str], float]:
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    for f in files:
        (tmp_dir / f.name).write_bytes(f.read_bytes())

    t0 = time.perf_counter()
    proc = subprocess.run(
        [
            "scanner_venv/Scripts/python.exe",
            "-m",
            "checkov.main",
            "-d",
            str(tmp_dir),
            "--framework",
            framework,
            "--quiet",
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

    # If Checkov crashed or returned invalid JSON, split in half to isolate failing file(s)
    if len(files) == 1:
        err_tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["Checkov error"]
        return [], [f"{files[0].name}: {err_tail[0]}"], dt

    mid = len(files) // 2
    d1, e1, t1 = run_checkov_batch(files[:mid], framework, tmp_dir)
    d2, e2, t2 = run_checkov_batch(files[mid:], framework, tmp_dir)
    return d1 + d2, e1 + e2, t1 + t2


def main():
    tf_files = sorted((STAGE / "tf").glob("*"))
    cfn_files = sorted((STAGE / "cfn").glob("*"))
    tmp_batch = Path("ext_scan_batch_tmp")

    tf_data, tf_errs, tf_time = run_checkov_batch(tf_files, "terraform", tmp_batch)
    cfn_data, cfn_errs, cfn_time = run_checkov_batch(cfn_files, "cloudformation", tmp_batch)

    if tmp_batch.exists():
        shutil.rmtree(tmp_batch)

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
    print("CFN errors:", cfn_errs)


if __name__ == "__main__":
    main()
