# Reviewer 1 evidence completion status

## Completed
- Retrieved all 15 pinned public source files at immutable commit SHAs: 8 Terraform/support files and 7 CloudFormation templates from 8 repositories.
- Computed SHA-256 for all 15 source texts; retained Git blob SHA-1, repository, path, commit, license and source URL in the manifest.
- Archived all 15 source copies, separate repair candidates, two blank 75-row reviewer sheets and a coordinator template in this branch.
- Replayed the five exact legacy predicates: 13 raw pattern hits in 10 files (S3 public 2; RDS public 2; CIDR string 7; IAM literal wildcard 1; RDS encryption disabled 1). These are not accuracy metrics.
- Added reviewer-specific application tests; latest local combined test suite: 41 passed.
- Ran native validation in GitHub Actions workflow 49351566142 using Terraform v1.17.3 and v0.12.31, AWS providers v6.75.0 and v2.70.4, and cfn-lint v1.63.0.

## Native validation results
- TF001 repair candidate: Terraform fmt, init and validate all PASS with v1.17.3.
- TF003 repair candidate: full-root checks do not pass. Terraform v1.17.3 hits pre-existing quoted type constraints in consts.tf; the unchanged baseline also fails. Terraform v0.12.31 passes fmt and init but validation fails under AWS provider v6.75.0. Pinning AWS provider v2.70.4 allows init, but validation still fails on unrelated legacy arguments in aws_iam_instance_profile and aws_rds_cluster resources. No native validation pass is claimed for TF003.
- CFN001 and CFN002 candidates: cfn-lint v1.63.0 with --non-zero-exit-code error PASS_WITH_WARNINGS. CFN001 has W3045 and W3005; CFN002 has W1011.
- AWS CloudFormation ValidateTemplate was not run. No terraform apply or stack deployment was run.
- CFN001's pipeline still contains a separate aws s3 cp --acl public-read command; its repair is semantically incomplete until reviewed.

## Still pending
- Both independent human label sheets and the adjudicated label file remain blank. Agreement script result: 0/75 binary pairs; Cohen's kappa is undefined. External TP/FP/FN/TN, precision, recall and F1 remain unreported.
- The 15-file purposive pilot has not been expanded toward 100 Terraform plus 100 CloudFormation files from unrelated repositories.
- TF003 needs project/provider compatibility resolution; CFN001 needs semantic review; optional AWS ValidateTemplate remains unrun.

This package does not claim that Reviewer #1's request is fully closed. Do not fabricate human labels or accuracy metrics.
