#!/usr/bin/env python3
"""Run Checkov 3.4.20 restricted to the 11 mapped checks across 199 non-crashing files."""
import csv
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STEP3 = Path(__file__).resolve().parent
MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"
CHECKS = "CKV_AWS_20,CKV_AWS_57,CKV_AWS_70,CKV_AWS_17,CKV_AWS_16,CKV_AWS_24,CKV_AWS_25,CKV_AWS_260,CKV_AWS_277,CKV_AWS_62,CKV_AWS_63"


def main():
    stage = STEP3 / "_checkov_lfl_stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "tf").mkdir(parents=True, exist_ok=True)
    (stage / "cfn").mkdir(parents=True, exist_ok=True)

    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    for r in rows:
        fid = r["file_id"].strip()
        if fid == "CFX013":
            continue
        src_path = (BASE / "Step_1_Independent_Dataset" / r["local_path"].strip()).resolve()
        src = Path("\\\\?\\" + str(src_path)) if sys.platform == "win32" else src_path
        ext = Path(r["local_path"].strip()).suffix.lower() or ".yaml"
        sub = "tf" if r["format"].strip() == "Terraform" else "cfn"
        (stage / sub / f"{fid}{ext}").write_bytes(src.read_bytes())

    t0 = time.perf_counter()
    p_tf = subprocess.run(
        [sys.executable, "-m", "checkov.main", "-d", str(stage / "tf"),
         "--framework", "terraform", "--check", CHECKS, "-o", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    t_tf = time.perf_counter() - t0

    t1 = time.perf_counter()
    p_cfn = subprocess.run(
        [sys.executable, "-m", "checkov.main", "-d", str(stage / "cfn"),
         "--framework", "cloudformation", "--check", CHECKS, "-o", "json"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    t_cfn = time.perf_counter() - t1

    shutil.rmtree(stage, ignore_errors=True)
    print(f"Restricted Checkov (11 checks, 199 files): TF={t_tf:.2f}s (rc={p_tf.returncode}), CFN={t_cfn:.2f}s (rc={p_cfn.returncode}), Total={t_tf+t_cfn:.2f}s")


if __name__ == "__main__":
    main()
