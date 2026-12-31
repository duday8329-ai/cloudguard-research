#!/usr/bin/env python3
"""Run CloudGuard v2.4.0 (4-outcome model + 3-state gate) on all 200 external files and compute 4-class metrics."""
import csv
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
STEP3 = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from Step_3_Patched_Scanner_and_Metrics.engine import scan_configuration, ENGINE_VERSION

MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"
ANNOTATIONS = BASE / "Step_2_Independent_Review" / "coordinator_adjudication_ready_for_third_reviewer.csv"
OUT_PRED = STEP3 / "cloudguard_v240_four_outcome_predictions.csv"
OUT_JSON = STEP3 / "external_metrics_cloudguard_v240_four_outcome.json"

SIDS = [
    "POL_AWS_S3_PUBLIC",
    "POL_AWS_RDS_PUBLIC",
    "POL_AWS_SG_UNRESTRICTED",
    "POL_AWS_IAM_WILDCARD",
    "POL_AWS_RDS_ENCRYPTION",
]
RULE_MAP = {
    "POL_AWS_S3_PUBLIC": "S3_PUBLIC_ACCESS",
    "POL_AWS_RDS_PUBLIC": "RDS_PUBLICLY_ACCESSIBLE",
    "POL_AWS_SG_UNRESTRICTED": "SG_UNRESTRICTED_INGRESS",
    "POL_AWS_IAM_WILDCARD": "IAM_WILDCARD_ACTIONS",
    "POL_AWS_RDS_ENCRYPTION": "RDS_ENCRYPTION_DISABLED",
}
LABEL_TO_CLASS = {"1": "FINDING", "0": "SAFE", "U": "REVIEW", "NA": "NOT_APPLICABLE"}
CLASSES = ["FINDING", "SAFE", "REVIEW", "NOT_APPLICABLE"]


def main():
    manifest_rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    engine_sha = hashlib.sha256((STEP3 / "engine.py").read_bytes()).hexdigest()
    rules_sha = hashlib.sha256((STEP3 / "rules.py").read_bytes()).hexdigest()

    t0 = time.perf_counter()
    pred_rows = []
    pred_map = {}
    outcome_counts = Counter()

    for row in manifest_rows:
        fid = row["file_id"].strip()
        fpath = (BASE / "Step_1_Independent_Dataset" / row["local_path"].strip()).resolve()
        read_path = Path("\\\\?\\" + str(fpath)) if sys.platform == "win32" else fpath
        content = read_path.read_text(encoding="utf-8", errors="replace")
        res = scan_configuration(content, fpath.name)
        unresolved_by_rule = defaultdict(list)
        for u in res["unresolved"]:
            unresolved_by_rule[u["rule_id"]].append(u["reason"])

        for sid in SIDS:
            out = res["study_policy_outcomes"][sid]
            rid = RULE_MAP[sid]
            pv = 1 if out == "FINDING" else 0
            reasons = "; ".join(sorted(set(unresolved_by_rule.get(rid, []))))
            pred_rows.append({
                "file_id": fid,
                "policy_sid": sid,
                "predicted_violation": pv,
                "outcome": out,
                "unresolved_reasons": reasons,
                "engine_version": ENGINE_VERSION,
                "scanner_module": "Step_3_Patched_Scanner_and_Metrics.engine.scan_configuration",
                "engine_sha256": engine_sha,
                "rules_sha256": rules_sha,
            })
            pred_map[(fid, sid)] = out
            outcome_counts[out] += 1

    elapsed_s = time.perf_counter() - t0

    with OUT_PRED.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(pred_rows[0].keys()))
        writer.writeheader()
        writer.writerows(pred_rows)

    ann_rows = list(csv.DictReader(ANNOTATIONS.open(encoding="utf-8-sig")))
    cm = {c: {p: 0 for p in CLASSES} for c in CLASSES}
    for r in ann_rows:
        fid = r["file_id"].strip()
        sid = r["policy_sid"].strip()
        lbl = LABEL_TO_CLASS[r["adjudicated_label"].strip().upper()]
        pred_cls = pred_map[(fid, sid)]
        cm[lbl][pred_cls] += 1

    per_class = {}
    recalls = []
    f1s = []
    total_correct = sum(cm[c][c] for c in CLASSES)
    total_n = len(ann_rows)
    for c in CLASSES:
        tp = cm[c][c]
        fp = sum(cm[a][c] for a in CLASSES if a != c)
        fn = sum(cm[c][p] for p in CLASSES if p != c)
        support = sum(cm[c].values())
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        rec = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
        per_class[c] = {
            "support": support, "tp": tp, "fp": fp, "fn": fn,
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
        }
        recalls.append(rec)
        f1s.append(f1)

    def eval_collapsed(target_classes, map_fn):
        ab_cm = {c: {p: 0 for p in target_classes} for c in target_classes}
        for r in ann_rows:
            a_raw = LABEL_TO_CLASS[r["adjudicated_label"].strip().upper()]
            p_raw = pred_map[(r["file_id"].strip(), r["policy_sid"].strip())]
            ab_cm[map_fn(a_raw)][map_fn(p_raw)] += 1
        ab_f1s, ab_recs = [], []
        ab_correct = sum(ab_cm[c][c] for c in target_classes)
        for c in target_classes:
            tp = ab_cm[c][c]
            fp = sum(ab_cm[a][c] for a in target_classes if a != c)
            fn = sum(ab_cm[c][p] for p in target_classes if p != c)
            pr = tp / (tp + fp) if (tp + fp) else 0.0
            rc = tp / (tp + fn) if (tp + fn) else 0.0
            f1 = 2 * pr * rc / (pr + rc) if (pr + rc) else 0.0
            ab_f1s.append(f1)
            ab_recs.append(rc)
        return {
            "accuracy": round(ab_correct / total_n, 4),
            "macro_f1": round(sum(ab_f1s) / len(target_classes), 4),
            "balanced_accuracy": round(sum(ab_recs) / len(target_classes), 4),
            "confusion_matrix": ab_cm,
        }

    external_ablation_1000 = {
        "four_outcome": {
            **eval_collapsed(CLASSES, lambda x: x),
            "overall_non_review_coverage_1000": round((total_n - outcome_counts["REVIEW"]) / total_n, 4),
            "selective_coverage_135_binary": round(sum(1 for r in ann_rows if r["adjudicated_label"].strip() in {"0", "1"} and pred_map[(r["file_id"].strip(), r["policy_sid"].strip())] != "REVIEW") / 135, 4),
        },
        "three_outcome_collapsed_both": {
            **eval_collapsed(["FINDING", "NO_FINDING", "REVIEW"], lambda x: "NO_FINDING" if x in {"SAFE", "NOT_APPLICABLE"} else x),
            "overall_non_review_coverage_1000": round((total_n - outcome_counts["REVIEW"]) / total_n, 4),
            "note": "Collapses SAFE and NOT_APPLICABLE into NO_FINDING on both actual and predicted labels.",
        },
        "forced_binary_collapsed_both": {
            **eval_collapsed(["FINDING", "CLEAN"], lambda x: "FINDING" if x == "FINDING" else "CLEAN"),
            "overall_non_review_coverage_1000": 1.0,
            "note": "Collapses SAFE, REVIEW, and NOT_APPLICABLE into CLEAN on both actual and predicted labels.",
        },
    }

    summary = {
        "engine_version": ENGINE_VERSION,
        "files_scanned": len(manifest_rows),
        "pairs_evaluated": total_n,
        "runtime_seconds": round(elapsed_s, 4),
        "outcome_counts": dict(outcome_counts),
        "four_class_accuracy": round(total_correct / total_n, 4),
        "macro_f1": round(sum(f1s) / len(CLASSES), 4),
        "balanced_accuracy": round(sum(recalls) / len(CLASSES), 4),
        "confusion_matrix": cm,
        "per_class_metrics": per_class,
        "external_ablation_1000": external_ablation_1000,
    }
    OUT_JSON.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
