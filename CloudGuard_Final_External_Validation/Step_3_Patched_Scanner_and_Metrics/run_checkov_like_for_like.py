#!/usr/bin/env python3
"""Run Checkov 3.4.20 restricted to the 11 strict-mapped checks for a like-for-like runtime benchmark."""
import csv
import shutil
import subprocess
import time
from pathlib import Path

BASE = Path("repo_push/CloudGuard_Final_External_Validation")
MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"
STAGE = Path("ext_scan_like_for_like")
CHECKS = "CKV_AWS_20,CKV_AWS_57,CKV_AWS_70,CKV_AWS_17,CKV_AWS_16,CKV_AWS_24,CKV_AWS_25,CKV_AWS_260,CKV_AWS_277,CKV_AWS_62,CKV_AWS_63"


def main():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    (STAGE / "tf").mkdir(parents=True, exist_ok=True)
    (STAGE / "cfn").mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    for r in rows:
        fid = r["file_id"].strip()
        if fid == "CFX013":
            continue  # skip known crashing template in batch timing
        src = Path("\\\\?\\" + str((BASE / "Step_1_Independent_Dataset" / r["local_path"].strip()).resolve()))
        ext = Path(r["local_path"].strip()).suffix.lower() or ".yaml"
        sub = "tf" if r["format"].strip() == "Terraform" else "cfn"
        (STAGE / sub / f"{fid}{ext}").write_bytes(src.read_bytes())

    t0 = time.perf_counter()
    p_tf = subprocess.run(
        ["scanner_venv/Scripts/python.exe", "-m", "checkov.main", "-d", str(STAGE / "tf"),
         "--framework", "terraform", "--check", CHECKS, "--quiet", "-o", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    t_tf = time.perf_counter() - t0

    t1 = time.perf_counter()
    p_cfn = subprocess.run(
        ["scanner_venv/Scripts/python.exe", "-m", "checkov.main", "-d", str(STAGE / "cfn"),
         "--framework", "cloudformation", "--check", CHECKS, "--quiet", "-o", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    t_cfn = time.perf_counter() - t1

    shutil.rmtree(STAGE)
    print(f"Like-for-like Checkov (11 checks, 199 files): TF={t_tf:.2f}s (rc={p_tf.returncode}), CFN={t_cfn:.2f}s (rc={p_cfn.returncode}), Total={t_tf+t_cfn:.2f}s")


if __name__ == "__main__":
    main()
