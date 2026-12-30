#!/usr/bin/env python3
"""Fair external-process timing benchmark on the exact same 199 staged files (TF + CFN)."""
import csv
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STEP3 = Path(__file__).resolve().parent
MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"
CHECKS = "CKV_AWS_20,CKV_AWS_57,CKV_AWS_70,CKV_AWS_17,CKV_AWS_16,CKV_AWS_24,CKV_AWS_25,CKV_AWS_260,CKV_AWS_277,CKV_AWS_62,CKV_AWS_63"

CG_CLI_SNIPPET = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from Step_3_Patched_Scanner_and_Metrics.engine import scan_configuration
out = [
    {"file": p.name, "outcomes": scan_configuration(p.read_text(encoding="utf-8", errors="replace"), p.name)["study_policy_outcomes"]}
    for p in sorted(Path(sys.argv[2]).glob("*"))
]
print(json.dumps(out))
"""


def main():
    stage = STEP3 / "_lfl_fair_stage"
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "tf").mkdir(parents=True, exist_ok=True)
    (stage / "cfn").mkdir(parents=True, exist_ok=True)

    rows = [r for r in csv.DictReader(MANIFEST.open(encoding="utf-8-sig")) if r["file_id"].strip() != "CFX013"]
    for r in rows:
        fid = r["file_id"].strip()
        src_path = (BASE / "Step_1_Independent_Dataset" / r["local_path"].strip()).resolve()
        src = Path("\\\\?\\" + str(src_path)) if sys.platform == "win32" else src_path
        ext = Path(r["local_path"].strip()).suffix.lower() or ".yaml"
        sub = "tf" if r["format"].strip() == "Terraform" else "cfn"
        (stage / sub / f"{fid}{ext}").write_bytes(src.read_bytes())

    # 1. CloudGuard v2.4.0 (2 subprocesses: TF + CFN, including Python startup, disk read, python-hcl2 parse, scan, JSON output)
    t0 = time.perf_counter()
    p_cg_tf = subprocess.run([sys.executable, "-c", CG_CLI_SNIPPET, str(BASE), str(stage / "tf")], capture_output=True, text=True)
    t_cg_tf = time.perf_counter() - t0

    t1 = time.perf_counter()
    p_cg_cfn = subprocess.run([sys.executable, "-c", CG_CLI_SNIPPET, str(BASE), str(stage / "cfn")], capture_output=True, text=True)
    t_cg_cfn = time.perf_counter() - t1

    # 2. Checkov 3.4.20 (2 subprocesses: TF + CFN, 11 mapped checks, including CLI startup, disk read, parse, scan, JSON output)
    t2 = time.perf_counter()
    p_ck_tf = subprocess.run([sys.executable, "-m", "checkov.main", "-d", str(stage / "tf"), "--framework", "terraform", "--check", CHECKS, "-o", "json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    t_ck_tf = time.perf_counter() - t2

    t3 = time.perf_counter()
    p_ck_cfn = subprocess.run([sys.executable, "-m", "checkov.main", "-d", str(stage / "cfn"), "--framework", "cloudformation", "--check", CHECKS, "-o", "json"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    t_ck_cfn = time.perf_counter() - t3

    shutil.rmtree(stage, ignore_errors=True)

    cg_total = t_cg_tf + t_cg_cfn
    ck_total = t_ck_tf + t_ck_cfn
    res = {
        "files": len(rows),
        "cloudguard_tf_s": round(t_cg_tf, 3),
        "cloudguard_cfn_s": round(t_cg_cfn, 3),
        "cloudguard_total_s": round(cg_total, 3),
        "checkov_tf_s": round(t_ck_tf, 3),
        "checkov_cfn_s": round(t_ck_cfn, 3),
        "checkov_total_s": round(ck_total, 3),
        "speedup": round(ck_total / cg_total, 2),
        "rc": {"cg_tf": p_cg_tf.returncode, "cg_cfn": p_cg_cfn.returncode, "ck_tf": p_ck_tf.returncode, "ck_cfn": p_ck_cfn.returncode},
    }
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
