#!/usr/bin/env python3
"""Score Checkov 3.4.20 with per-rule completeness tracking (FAILED, PASSED, SKIPPED, PARTIAL, NOT_EXECUTED)."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STEP3 = Path(__file__).resolve().parent
ANNOTATIONS = BASE / "Step_2_Independent_Review" / "coordinator_adjudication_ready_for_third_reviewer.csv"
CKV_JSON = STEP3 / "checkov_external_results.json"
OUT_JSON = STEP3 / "checkov_external_metrics.json"

STRICT_MAP = {
    "POL_AWS_S3_PUBLIC": {
        "Terraform": {"CKV_AWS_20", "CKV_AWS_57", "CKV_AWS_70"},
        "CloudFormation": {"CKV_AWS_20", "CKV_AWS_57"},
    },
    "POL_AWS_RDS_PUBLIC": {
        "Terraform": {"CKV_AWS_17"},
        "CloudFormation": {"CKV_AWS_17"},
    },
    "POL_AWS_SG_UNRESTRICTED": {
        "Terraform": {"CKV_AWS_24", "CKV_AWS_25", "CKV_AWS_260", "CKV_AWS_277"},
        "CloudFormation": {"CKV_AWS_24", "CKV_AWS_25", "CKV_AWS_260"},
    },
    "POL_AWS_IAM_WILDCARD": {
        "Terraform": {"CKV_AWS_62", "CKV_AWS_63"},
        "CloudFormation": {"CKV_AWS_62", "CKV_AWS_63"},
    },
    "POL_AWS_RDS_ENCRYPTION": {
        "Terraform": {"CKV_AWS_16"},
        "CloudFormation": {"CKV_AWS_16"},
    },
}

BROAD_MAP = {
    "POL_AWS_S3_PUBLIC": {
        "Terraform": {"CKV_AWS_20", "CKV_AWS_57", "CKV_AWS_70", "CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56", "CKV2_AWS_6"},
        "CloudFormation": {"CKV_AWS_20", "CKV_AWS_57", "CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56"},
    },
    "POL_AWS_RDS_PUBLIC": STRICT_MAP["POL_AWS_RDS_PUBLIC"],
    "POL_AWS_SG_UNRESTRICTED": STRICT_MAP["POL_AWS_SG_UNRESTRICTED"],
    "POL_AWS_IAM_WILDCARD": {
        "Terraform": {"CKV_AWS_62", "CKV_AWS_63", "CKV_AWS_107", "CKV_AWS_108", "CKV_AWS_109", "CKV_AWS_110", "CKV_AWS_111", "CKV_AWS_355"},
        "CloudFormation": {"CKV_AWS_62", "CKV_AWS_63", "CKV_AWS_107", "CKV_AWS_108", "CKV_AWS_109", "CKV_AWS_110", "CKV_AWS_111"},
    },
    "POL_AWS_RDS_ENCRYPTION": STRICT_MAP["POL_AWS_RDS_ENCRYPTION"],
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
    skipped_by_file = defaultdict(set)

    for sec in ("tf_results", "cfn_results"):
        for blk in ckv[sec]:
            res = blk.get("results", {})
            for item in res.get("failed_checks", []):
                failed_by_file[Path(item["file_path"]).stem].add(item["check_id"])
            for item in res.get("passed_checks", []):
                passed_by_file[Path(item["file_path"]).stem].add(item["check_id"])
            for item in res.get("skipped_checks", []):
                skipped_by_file[Path(item["file_path"]).stem].add(item["check_id"])

    ann = list(csv.DictReader(ANNOTATIONS.open(encoding="utf-8-sig")))
    errored_files = {e.split(".")[0] for e in ckv["cfn_errors"] + ckv["tf_errors"]}

    out = {
        "checkov_version": ckv["checkov_version"],
        "runtime_s": ckv["total_runtime_s"],
        "errored_files": sorted(errored_files),
        "note": "Requires ALL format-applicable mapped rules to pass for PASSED; tracks PARTIAL and NOT_EXECUTED separately.",
    }

    for mode_name, cmap in (("strict_semantic_mapping", STRICT_MAP), ("broad_rule_mapping", BROAD_MAP)):
        overall_135 = []
        complete_only = []
        status_counts = Counter()
        per_pol = defaultdict(list)
        for r in ann:
            lbl = r["adjudicated_label"].strip().upper()
            if lbl not in {"0", "1"}:
                continue
            fid = r["file_id"].strip()
            sid = r["policy_sid"].strip()
            fmt = "Terraform" if fid.startswith("TFX") else "CloudFormation"
            expected = cmap[sid][fmt]
            f_hits = failed_by_file[fid] & expected
            p_hits = passed_by_file[fid] & expected
            s_hits = skipped_by_file[fid] & expected

            if f_hits:
                st, pred = "FAILED", 1
            elif expected.issubset(p_hits):
                st, pred = "PASSED", 0
            elif s_hits and expected.issubset(p_hits | s_hits):
                st, pred = "SKIPPED", 0
            elif p_hits | s_hits:
                st, pred = "PARTIAL", 0
            else:
                st, pred = "NOT_EXECUTED", 0

            status_counts[st] += 1
            overall_135.append((lbl, pred))
            per_pol[sid].append((lbl, pred))
            if st in {"FAILED", "PASSED"}:
                complete_only.append((lbl, pred))

        out[mode_name] = {
            "binary_pair_check_status_counts": dict(status_counts),
            "overall_135_treating_non_failed_as_0": compute_metrics(overall_135),
            "complete_pass_fail_only": compute_metrics(complete_only),
            "per_policy_135": {sid: compute_metrics(per_pol[sid]) for sid in sorted(cmap)},
        }

    OUT_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
