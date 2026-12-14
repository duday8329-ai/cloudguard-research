#!/usr/bin/env python3
"""Collect a deterministic, pinned 100 Terraform + 100 CloudFormation corpus."""
from __future__ import annotations
import csv, hashlib, json, re, shutil, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reviewer_validation" / "expanded_corpus"
TMP = Path("/tmp/cloudguard-expanded-corpus")

REPOS = [
    {"format":"Terraform","repo":"terraform-aws-modules/terraform-aws-vpc","commit":"de96717ffa9ef9315ea14687055c0d53f85db5c6","target":20,"license":"Apache-2.0"},
    {"format":"Terraform","repo":"terraform-aws-modules/terraform-aws-s3-bucket","commit":"65413ddedcd584e8e7601bc72792a827ec773c23","target":20,"license":"Apache-2.0"},
    {"format":"Terraform","repo":"terraform-aws-modules/terraform-aws-rds","commit":"175da043429cbbe41c512f976105719f6d0e538c","target":20,"license":"Apache-2.0"},
    {"format":"Terraform","repo":"terraform-aws-modules/terraform-aws-security-group","commit":"b3c1b2e8beff9671960f874f5569d77c803b0127","target":20,"license":"Apache-2.0"},
    {"format":"Terraform","repo":"terraform-aws-modules/terraform-aws-iam","commit":"b14e67d712ffe778cee3e6861b39e6a9c0502fe7","target":20,"license":"Apache-2.0"},
    {"format":"CloudFormation","repo":"aws-cloudformation/aws-cloudformation-templates","commit":"a0f43bc6d20813052892546f445037cf84c75b54","target":50,"license":"Apache-2.0"},
    {"format":"CloudFormation","repo":"widdix/aws-cf-templates","commit":"ff835c920eb32d0d2026eb2abbd6be3986f17f15","target":30,"license":"Apache-2.0"},
    {"format":"CloudFormation","repo":"stelligent/cloudformation_templates","commit":"74addde798e276adb45ec9f1487f4a5e2f58cabb","target":20,"license":"MIT"},
]
POLICIES = [
    "POL_AWS_S3_PUBLIC", "POL_AWS_RDS_PUBLIC", "POL_AWS_SG_UNRESTRICTED",
    "POL_AWS_IAM_WILDCARD", "POL_AWS_RDS_ENCRYPTION",
]
RULES = {
    "POL_AWS_S3_PUBLIC": re.compile(r"public-read|publicread|public-write|accesscontrol:\s*publicread", re.I),
    "POL_AWS_RDS_PUBLIC": re.compile(r"publicly_accessible\s*=\s*true|publiclyaccessible:\s*true", re.I),
    "POL_AWS_SG_UNRESTRICTED": re.compile(r"0\.0\.0\.0/0", re.I),
    "POL_AWS_IAM_WILDCARD": re.compile(r""""action"\s*:\s*"\*"|action\s*=\s*"\*"|action\s*:\s*['"]?\*['"]?""", re.I),
    "POL_AWS_RDS_ENCRYPTION": re.compile(r"storage_encrypted\s*=\s*false|storageencrypted:\s*false", re.I),
}
SKIP_PARTS = {".git", ".terraform", ".github", "node_modules", "vendor", "test", "tests", "fixtures", "fixture", "example_parameters", "events", "src", "macrosexamples", "customresources", "parameters"}

def run(cmd: list[str], cwd: Path | None = None) -> str:
    p = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(cmd)}\n{p.stderr[-4000:]}")
    return p.stdout

def csv_write(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def slug(repo: str) -> str:
    return repo.replace("/", "__")

def clone_pinned(spec: dict) -> Path:
    path = TMP / slug(spec["repo"])
    if path.exists():
        shutil.rmtree(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "clone", "--filter=blob:none", "--no-checkout", f"https://github.com/{spec['repo']}.git", str(path)])
    run(["git", "checkout", "--detach", spec["commit"]], cwd=path)
    actual = run(["git", "rev-parse", "HEAD"], cwd=path).strip()
    if actual != spec["commit"]:
        raise RuntimeError(f"Commit mismatch for {spec['repo']}: {actual} != {spec['commit']}")
    return path

def candidates(repo_dir: Path, fmt: str) -> list[Path]:
    ext = {".tf"} if fmt == "Terraform" else {".yaml", ".yml"}
    out = []
    for p in repo_dir.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in ext:
            continue
        rel = p.relative_to(repo_dir)
        if {part.lower() for part in rel.parts[:-1]} & SKIP_PARTS:
            continue
        if fmt == "CloudFormation":
            name = p.name.lower()
            if name in {".readthedocs.yaml", "mkdocs.yml", "test.yaml", "test.yml"}:
                continue
            if name.startswith("test_") or name.endswith("_test.yaml") or name.endswith("_test.yml"):
                continue
        if p.stat().st_size == 0:
            continue
        out.append(p)
    return sorted(out, key=lambda p: p.relative_to(repo_dir).as_posix().lower())

def find_license(repo_dir: Path) -> Path | None:
    for name in ["LICENSE", "LICENSE.txt", "LICENSE.md", "COPYING", "NOTICE"]:
        p = repo_dir / name
        if p.is_file():
            return p
    return None

def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    for d in ["sources/terraform", "sources/cloudformation", "licenses", "blind_packets", "predictions"]:
        (OUT / d).mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    records = []
    seen = {"Terraform": set(), "CloudFormation": set()}
    selected_by_repo = {}

    for spec in REPOS:
        fmt, repo, target = spec["format"], spec["repo"], spec["target"]
        repo_dir = clone_pinned(spec)
        lic = find_license(repo_dir)
        if lic:
            lic_target = OUT / "licenses" / f"{slug(repo)}_{lic.name}"
            shutil.copy2(lic, lic_target)
            license_copy = lic_target.relative_to(OUT).as_posix()
        else:
            license_copy = ""
        chosen = []
        for src in candidates(repo_dir, fmt):
            payload = src.read_bytes()
            sha = digest(payload)
            if sha in seen[fmt]:
                continue
            chosen.append((src, payload, sha))
            seen[fmt].add(sha)
            if len(chosen) == target:
                break
        if len(chosen) != target:
            raise RuntimeError(f"{repo} supplied only {len(chosen)}/{target} unique {fmt} files")
        selected_by_repo[repo] = len(chosen)
        prefix = "TFX" if fmt == "Terraform" else "CFX"
        for src, payload, sha in chosen:
            idx = 1 + sum(1 for r in records if r["format"] == fmt)
            file_id = f"{prefix}{idx:03d}"
            rel = src.relative_to(repo_dir).as_posix()
            local = Path("sources") / ("terraform" if fmt == "Terraform" else "cloudformation") / f"{file_id}_{slug(repo)}_{src.name}"
            dest = OUT / local
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
            records.append({
                "file_id": file_id, "format": fmt, "repository": repo,
                "commit_sha": spec["commit"], "source_path": rel,
                "source_url": f"https://raw.githubusercontent.com/{repo}/{spec['commit']}/{rel}",
                "license_spdx": spec["license"], "license_copy": license_copy,
                "local_path": local.as_posix(), "sha256": sha, "bytes": len(payload),
            })

    tf_count = sum(r["format"] == "Terraform" for r in records)
    cfn_count = sum(r["format"] == "CloudFormation" for r in records)
    if tf_count != 100 or cfn_count != 100:
        raise RuntimeError(f"Expected 100+100; got Terraform={tf_count}, CloudFormation={cfn_count}")

    cols = ["file_id","format","repository","commit_sha","source_path","source_url","license_spdx","license_copy","local_path","sha256","bytes"]
    csv_write(OUT / "source_manifest_sha256.csv", cols, records)

    annotations, predictions = [], []
    for item in records:
        content = (OUT / item["local_path"]).read_text(encoding="utf-8-sig", errors="replace")
        for sid in POLICIES:
            annotations.append({
                "file_id": item["file_id"], "format": item["format"],
                "repository": item["repository"], "commit_sha": item["commit_sha"],
                "source_path": item["source_path"], "source_url": item["source_url"],
                "policy_sid": sid, "label": "", "line_references": "", "rationale": "",
            })
            predictions.append({
                "file_id": item["file_id"], "policy_sid": sid,
                "predicted_violation": int(bool(RULES[sid].search(content))),
                "detector": "legacy_five_regex_replay", "sha256": item["sha256"],
            })

    ann_cols = ["file_id","format","repository","commit_sha","source_path","source_url","policy_sid","label","line_references","rationale"]
    csv_write(OUT / "blind_packets/reviewer_1_labels.csv", ann_cols, annotations)
    csv_write(OUT / "blind_packets/reviewer_2_labels.csv", ann_cols, annotations)
    coord = [{
        "file_id":r["file_id"], "format":r["format"], "repository":r["repository"],
        "commit_sha":r["commit_sha"], "source_path":r["source_path"], "policy_sid":r["policy_sid"],
        "reviewer1_label":"", "reviewer1_rationale":"", "reviewer2_label":"",
        "reviewer2_rationale":"", "adjudicated_label":"", "adjudication_rationale":"",
    } for r in annotations]
    coord_cols = ["file_id","format","repository","commit_sha","source_path","policy_sid","reviewer1_label","reviewer1_rationale","reviewer2_label","reviewer2_rationale","adjudicated_label","adjudication_rationale"]
    csv_write(OUT / "coordinator_adjudication.csv", coord_cols, coord)
    csv_write(OUT / "predictions/legacy_regex_predictions.csv",
              ["file_id","policy_sid","predicted_violation","detector","sha256"], predictions)

    summary = {
        "status":"PINNED_SOURCE_CORPUS_COLLECTED_LABELS_PENDING",
        "file_count":len(records), "files_by_format":{"Terraform":tf_count,"CloudFormation":cfn_count},
        "file_policy_pairs":len(annotations), "files_by_repository":selected_by_repo,
        "unique_sha256_by_format":{k:len(v) for k,v in seen.items()},
        "repository_commits":{x["repo"]:x["commit"] for x in REPOS},
        "accuracy_metrics":{"tp":None,"fp":None,"fn":None,"tn":None,"precision":None,"recall":None,"f1":None},
        "note":"Repository-stratified purposive corpus, not random production sample. Labels are blank by design; predictions are kept outside blind packets."
    }
    (OUT / "corpus_summary.json").write_text(json.dumps(summary, indent=2)+"\n", encoding="utf-8")
    readme = [
        "# CloudGuard expanded public-source corpus",
        "",
        f"Collected exactly {tf_count} Terraform files and {cfn_count} CloudFormation YAML/JSON templates from {len(selected_by_repo)} pinned repositories.",
        "Each file has an immutable commit SHA, raw source URL, declared repository license and SHA-256 digest. Repository license files are copied under licenses/ when present.",
        "This is a deterministic repository-stratified purposive corpus, not a random production sample and not suitable for prevalence claims.",
        "",
        f"Two independent blank reviewer packets and one coordinator adjudication template each contain {len(annotations)} file-policy rows. Labels are intentionally blank. Do not give the predictions directory to reviewers before their sheets are frozen.",
        "Allowed labels: 1=violation; 0=applicable and explicitly safe/absent; U=unresolved; NA=no applicable resource. Record source line references and rationale. Third reviewer adjudicates disagreements and U/NA cases.",
        "",
        "Policies: " + ", ".join(POLICIES),
        "",
        "Files by repository:",
        *[f"- {k}: {v}" for k,v in selected_by_repo.items()],
        "",
        "Predictions in predictions/ are coordinator-only; never share them with reviewers before annotation freeze."
    ]
    (OUT / "README.md").write_text("\n".join(readme)+"\n", encoding="utf-8")

    for item in records:
        if digest((OUT / item["local_path"]).read_bytes()) != item["sha256"]:
            raise RuntimeError(f"Post-write SHA-256 verification failed for {item['file_id']}")
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
