# Point-by-Point Response to Reviewer #1

**Paper ID:** 2290  
**Title:** *CloudGuard: A Pre-Deployment Analyzer for AWS Infrastructure as Code with Policy Violation Detection, Explainable Risk Scoring, and Remediation Guidance*  
**Track:** Track 03: Advanced Computing, Embedded & Cyber-Physical Systems  
**Repository & Commit:** `https://github.com/duday8329-ai/cloudguard-research` (commit `6e1b7f9`)

---

### Reviewer #1 Comment
> *"The five-rule prototype is tested on 50 synthetic manifests mirroring its own rules. Use independently labeled real configurations and native Terraform/CloudFormation validation of repairs."*

### Author Response
We thank Reviewer #1 for this constructive critique. In direct response, we expanded the study with an independently labeled 200-file external evaluation corpus, a three-outcome evaluation (`FINDING`, `NO_FINDING`, `REVIEW`), and native validation of targeted repair candidates, while keeping the original 50-manifest synthetic benchmark strictly separate as an internal sanity check.

#### 1. Independently Labeled 200-File External Corpus (1,000 File-Policy Pairs)
- **Dataset (`Section IV`, `Step_1_Independent_Dataset/`)**: We collected 200 pinned public IaC files—100 Terraform files from five `terraform-aws-modules` repositories (`vpc`, `s3-bucket`, `rds`, `security-group`, `iam`) and 100 CloudFormation templates from three public repositories (`aws-cloudformation-templates`, `widdix/aws-cf-templates`, `stelligent/cloudformation_templates`). Every file is pinned by repository URL, commit SHA, source path, and verified SHA-256 hash (`0/200` mismatches).
- **Blind Multi-Reviewer Annotation (`Section IV`)**: Two reviewers independently labeled all 1,000 `(file_id, policy_sid)` pairs (`1`, `0`, `U`, `NA`). Initial exact agreement was **89.10%** (`891/1,000`, four-category $\kappa = 0.6983$; binary-only $\kappa = 0.9254$ on 134 pairs). All **109 disagreements** were resolved by a third reviewer (`Reviewer3_Human`) with zero blank labels remaining, producing a frozen consensus of `69` violations (`1`), `66` safe (`0`), `49` unresolved (`U`), and `816` non-applicable (`NA`).
- **Scanner Fixes & Three-Outcome Evaluation (`Section III`, `Section V-B`, `Table III`)**: Running the application scanner (`app.scanner.engine.scan_configuration`, v2.2.0) on the 200 files exposed and resolved four defects (multi-document YAML parsing on `CFX046`, intrinsic `FromPort`/`ToPort` handling on `CFX081`/`CFX082`, standalone S3 Block Public Access findings, and `AWS::RDS::DBCluster` scope). Across all 200 files (`0` scan errors), CloudGuard emitted **53 `FINDING`**, **10 `REVIEW`**, and **937 `NO_FINDING`** outcomes:
  - **Binary evaluation (`N = 135`, 100.00% decision coverage)**: `TP=53, FP=0, FN=16, TN=66` — Precision **100.00%**, Recall **76.81%**, F1 **86.89%**, Accuracy **88.15%** (vs. `86.36%` precision and `67.26%` F1 for the legacy five-predicate baseline).
  - **Selective evaluation (`N = 126`, 93.33% decision coverage)**: As a distinct evaluation protocol that excludes the **9 `REVIEW` outcomes** rather than scoring them as non-findings, Precision is **100.00%**, Recall **85.48%**, F1 **92.17%**, Accuracy **92.86%**.

#### 2. Native Terraform and CloudFormation Validation of Repairs (`Section V-C`, `Table IV`)
- **`CFN001` & `CFN002` (`cfn-lint 1.63.0`)**: Both passed `cfn-lint` with exit code `0` (`PASS`). We explicitly qualify `CFN001` as a targeted S3 public-access repair (CloudFront OAC + private bucket) that still retains wildcard IAM actions, not a fully hardened template. `aws cloudformation validate-template` was not run because no live AWS credentials were used.
- **`TF001` (`Terraform v1.17.3`)**: Passed full-root `terraform fmt -check`, `init`, and `validate` (exit code `0`).
- **`TF003` (`Terraform v0.12.31`, AWS provider `2.70.4`)**: Passed isolated RDS resource `init` and `validate` (exit code `0`), while the full legacy TerraGoat root fails on unrelated pre-existing syntax and provider-schema errors.

#### 3. Preserved Limitations (`Section VI`)
We explicitly state that the 200-file corpus is purposive and repository-stratified across eight repositories (not a random production sample), that `865` `U`/`NA` pairs are excluded from binary precision/recall, and that the adjudication CSV records reviewer identity and completion status without independently proving reviewer identity or blindness.
