# Native validation summary - Reviewer 1 repair candidates

Workflow: https://github.com/duday8329-ai/cloudguard-research/actions/runs/49351566142
Artifact: https://github.com/duday8329-ai/cloudguard-research/actions/runs/49351566142/artifacts/16791640942
Runner: Ubuntu 26.04. Terraform CLI: v1.17.3 and v0.12.31. AWS provider: v6.75.0 and v2.70.4. cfn-lint: v1.63.0.

## Results
- TF001: terraform fmt, init -backend=false and validate PASS with Terraform v1.17.3.
- TF003: does not pass full-root validation. With v1.17.3, the candidate and unchanged baseline fail on quoted type constraints in consts.tf; fmt also reports pre-existing formatting differences. With v0.12.31, fmt and init pass, but validate fails against provider v6.75.0. Pinning provider v2.70.4 allows init but validate still fails on unrelated legacy resource arguments (aws_iam_instance_profile.tags and aws_rds_cluster.allocated_storage). No claim that TF003 is natively validated.
- CFN001: cfn-lint v1.63.0 passes at the error threshold; warnings W3045 and W3005. The candidate still contains a separate public-read S3 upload command and is not a complete semantic repair.
- CFN002: cfn-lint v1.63.0 passes at the error threshold; warning W1011.
- AWS CloudFormation ValidateTemplate was not run. No resources were deployed.

A cfn-lint PASS_WITH_WARNINGS result only means no error-severity finding was emitted under the selected threshold. It does not prove that the template is secure or semantically correct.
