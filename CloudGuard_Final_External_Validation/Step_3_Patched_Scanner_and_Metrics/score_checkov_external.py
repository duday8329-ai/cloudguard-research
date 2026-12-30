#!/usr/bin/env python3
"""Score Checkov 3.4.20 results on the 200 external files against adjudicated binary labels."""
import csv
import json
from collections import defaultdict
from pathlib import Path

BASE = Path("repo_push/CloudGuard_Final_External_Validation")
ANNOTATIONS = BASE / "Step_2_Independent_Review" / "coordinator_adjudication_ready_for_third_reviewer.csv"
CKV_JSON = Path("checkov_external_results.json")
OUT_JSON = Path("checkov_external_metrics.json")

# Semantic mapping of Checkov check IDs to the 5 CloudGuard study policies
STRICT_MAP = {
    "POL_AWS_S3_PUBLIC": {"CKV_AWS_20", "CKV_AWS_57", "CKV_AWS_70"},
    "POL_AWS_RDS_PUBLIC": {"CKV_AWS_17"},
    "POL_AWS_SG_UNRESTRICTED": {"CKV_AWS_24", "CKV_AWS_25", "CKV_AWS_260", "CKV_AWS_277"},
    "POL_AWS_IAM_WILDCARD": {"CKV_AWS_62", "CKV_AWS_63"},
    "POL_AWS_RDS_ENCRYPTION": {"CKV_AWS_16"},
}

BROAD_MAP = {
    "POL_AWS_S3_PUBLIC": {"CKV_AWS_20", "CKV_AWS_57", "CKV_AWS_70", "CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56", "CKV2_AWS_6"},
    "POL_AWS_RDS_PUBLIC": {"CKV_AWS_17"},
    "POL_AWS_SG_UNRESTRICTED": {"CKV_AWS_24", "CKV_AWS_25", "CKV_AWS_260", "CKV_AWS_277"},
    "POL_AWS_IAM_WILDCARD": {"CKV_AWS_62", "CKV_AWS_63", "CKV_AWS_107", "CKV_AWS_108", "CKV_AWS_109", "CKV_AWS_110", "CKV_AWS_111", "CKV_AWS_355"},
    "POL_AWS_RDS_ENCRYPTION": {"CKV_AWS_16"},
}


def compute_metrics(pairs):
    tp = fp = fn = tn = 0
    for a, p in pairs:
        if a == "1" and p == 1:
            tp += 1
        elif a == "0" and p == 1:
            fp += 1
        elif a == "1" and p == 0:
            fn += 1
        elif a == "0" and p == 0:
            tn += 1
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    acc = (tp + tn) / (tp + fp + fn + tn) if (tp + fp + fn + tn) else 0.0
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "n": tp + fp + fn + tn,
        "precision": round(prec, 4), "recall": round(rec, 4),
        "f1": round(f1, 4), "accuracy": round(acc, 4),
    }


def main():
    ckv = json.loads(CKV_JSON.read_text(encoding="utf-8"))
    failed_by_file = defaultdict(set)
    passed_by_file = defaultdict(set)

    for sec in ("tf_results", "cfn_results"):
        for blk in ckv[sec]:
            res = blk.get("results", {})
            for item in res.get("failed_checks", []):
                fid = Path(item["file_path"]).stem
                failed_by_file[fid].add(item["check_id"])
            for item in res.get("passed_checks", []):
                fid = Path(item["file_path"]).stem
                passed_by_file[fid].add(item["check_id"])

    ann = list(csv.DictReader(ANNOTATIONS.open(encoding="utf-8-sig")))
    # Exclude CFX013 if Checkov crashed on it, and also report all 135 binary pairs
    errored_files = {e.split(".")[0] for e in ckv["cfn_errors"] + ckv["tf_errors"]}

    out = {
        "checkov_version": ckv["checkov_version"],
        "runtime_s": ckv["total_runtime_s"],
        "errored_files": sorted(errored_files),
        "note": "Checkov reports binary PASS/FAIL; it has no REVIEW outcome for unresolved inputs.",
    }

    for mode_name, cmap in (("strict_semantic_mapping", STRICT_MAP), ("broad_rule_mapping", BROAD_MAP)):
        overall_all = []
        overall_no_err = []
        per_pol = defaultdict(list)
        for r in ann:
            lbl = r["adjudicated_label"].strip().upper()
            if lbl not in {"0", "1"}:
                continue
            fid = r["file_id"].strip()
            sid = r["policy_sid"].strip()
            triggered = 1 if (failed_by_file[fid] & cmap[sid]) else 0
            overall_all.append((lbl, triggered))
            per_pol[sid].append((lbl, triggered))
            if fid not in errored_files:
                overall_no_err.append((lbl, triggered))
        out[mode_name] = {
            "overall_135": compute_metrics(overall_all),
            "overall_excluding_crashed_file": compute_metrics(overall_no_err),
            "per_policy": {sid: compute_metrics(per_pol[sid]) for sid in sorted(cmap)},
        }

    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
