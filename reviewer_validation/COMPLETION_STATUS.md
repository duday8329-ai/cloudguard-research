# Reviewer 1 evidence completion status

## Completed
- Retrieved 15 pinned pilot source files and preserved source hashes/attribution.
- Expanded to 200 public IaC files: 100 Terraform and 100 CloudFormation YAML/YML from eight repositories; all source files have immutable commit pins and SHA-256 hashes.
- Prepared two separate 1,000-row blind human-review sheets plus a coordinator adjudication template.
- Replayed the legacy five predicates: 49 raw matches in 46 files. These are predictions, not independently labelled detections.
- Reviewer-specific detector regression suite: 41/41 tests passed.
- Native validation run 49364057537 (artifact 16797480064), Terraform v1.17.3/v0.12.31, AWS provider 2.70.4, cfn-lint 1.63.0:
  - TF001 full root: fmt/init/validate PASS.
  - TF003 full root: BLOCKED by pre-existing project/provider compatibility errors; unchanged baseline also fails.
  - TF003 edited aws_db_instance resource scope: init/validate PASS in an isolated harness using Terraform v0.12.31/AWS provider 2.70.4. This is not a full-root pass.
  - CFN001: cfn-lint PASS with no warning/error output; private S3 + CloudFront OAC design, public ACL upload removed.
  - CFN002: cfn-lint PASS with no warning/error output; RDS password uses Secrets Manager dynamic reference.
- No terraform apply, AWS deployment or CloudFormation stack creation was run.

## Still pending
- Both independent human annotation sheets and third-reviewer adjudication remain blank. Therefore Cohen's kappa and external TP/FP/FN/TN, precision, recall and F1 cannot be reported.
- TF003 full-root compatibility is unresolved even though its edited RDS resource schema passes independently.
- AWS CloudFormation ValidateTemplate was not run.
- The 200-file corpus is deterministic and purposive, not a random or prevalence-representative sample.

## Provenance
- GitHub Actions run: https://github.com/duday8329-ai/cloudguard-research/actions/runs/49364057537
- Native-validation artifact ID: 16797480064
- Separate 200-file corpus artifact and blind packets are preserved in the companion package.
